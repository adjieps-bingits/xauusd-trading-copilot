import express from "express";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { GoogleGenAI } from "@google/genai";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
app.use(express.json({ limit: "2mb" }));

const PORT = Number(process.env.PORT || 3000);

function formatWibIso(date = new Date()) {
  return (
    date.toLocaleString("sv-SE", { timeZone: "Asia/Jakarta" }) + " WIB"
  );
}

export function dedupeSortBars(bars) {
  const ordered = [...bars].sort((a, b) => a.time - b.time);
  const out = [];
  for (const b of ordered) {
    const prev = out[out.length - 1];
    if (prev && prev.time === b.time) {
      out[out.length - 1] = b;
    } else {
      out.push(b);
    }
  }
  return out;
}

export function resampleBarsServer(bars, bucketSec) {
  if (!Array.isArray(bars) || bars.length === 0) return [];
  const sorted = dedupeSortBars(bars);
  const buckets = new Map();
  for (const b of sorted) {
    const key = Math.floor(b.time / bucketSec) * bucketSec;
    const existing = buckets.get(key);
    if (!existing) {
      buckets.set(key, {
        time: key,
        open: b.open,
        high: b.high,
        low: b.low,
        close: b.close,
        volume: b.volume ?? 1,
      });
    } else {
      existing.high = Math.max(existing.high, b.high);
      existing.low = Math.min(existing.low, b.low);
      existing.close = b.close;
      existing.volume = (existing.volume ?? 0) + (b.volume ?? 1);
    }
  }
  return Array.from(buckets.values());
}

export function parseYahooChartResult(json) {
  const result = json?.chart?.result?.[0];
  if (!result || !Array.isArray(result.timestamp)) {
    throw new Error("Format respon Yahoo Finance tidak valid.");
  }
  const timestamps = result.timestamp;
  const quote = result.indicators?.quote?.[0] || {};
  const opens = quote.open || [];
  const highs = quote.high || [];
  const lows = quote.low || [];
  const closes = quote.close || [];
  const vols = quote.volume || [];

  const bars = [];
  for (let i = 0; i < timestamps.length; i++) {
    const t = Number(timestamps[i]);
    const o = Number(opens[i]);
    const h = Number(highs[i]);
    const l = Number(lows[i]);
    const c = Number(closes[i]);
    if (
      !Number.isFinite(t) ||
      !Number.isFinite(o) ||
      !Number.isFinite(h) ||
      !Number.isFinite(l) ||
      !Number.isFinite(c) ||
      opens[i] == null ||
      closes[i] == null
    ) {
      continue;
    }
    bars.push({
      time: Math.floor(t),
      open: Math.round(o * 100) / 100,
      high: Math.round(h * 100) / 100,
      low: Math.round(l * 100) / 100,
      close: Math.round(c * 100) / 100,
      volume: Number.isFinite(Number(vols[i])) && Number(vols[i]) > 0 ? Number(vols[i]) : 1,
    });
  }
  return dedupeSortBars(bars);
}

async function fetchYahooInterval(symbol, interval, range) {
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(
    symbol
  )}?interval=${encodeURIComponent(interval)}&range=${encodeURIComponent(range)}`;
  const res = await fetch(url, {
    headers: { "User-Agent": "Mozilla/5.0 (XAUUSD-Copilot)" },
    signal: AbortSignal.timeout(10000),
  });
  if (!res.ok) {
    throw new Error(`Yahoo ${symbol} ${interval} HTTP ${res.status}`);
  }
  const json = await res.json();
  if (json?.chart?.error) {
    throw new Error(json.chart.error.description || `Yahoo error (${symbol})`);
  }
  const bars = parseYahooChartResult(json);
  if (bars.length === 0) {
    throw new Error(`Yahoo ${symbol} ${interval} tidak mengembalikan bar.`);
  }
  return bars;
}

async function fetchTwelveDataInterval(apiKey, symbol, interval, outputsize) {
  const url = `https://api.twelvedata.com/time_series?symbol=${encodeURIComponent(
    symbol
  )}&interval=${encodeURIComponent(interval)}&outputsize=${outputsize}&apikey=${encodeURIComponent(
    apiKey
  )}`;
  const res = await fetch(url, { signal: AbortSignal.timeout(10000) });
  const data = await res.json();
  if (!res.ok || data.status === "error" || !Array.isArray(data.values)) {
    throw new Error(data.message || `TwelveData error (${interval})`);
  }
  const bars = data.values
    .map((v) => ({
      time: Math.floor(Date.parse(String(v.datetime).replace(" ", "T") + "Z") / 1000),
      open: Number(v.open),
      high: Number(v.high),
      low: Number(v.low),
      close: Number(v.close),
      volume: Number(v.volume || 1),
    }))
    .filter((b) => Number.isFinite(b.time) && Number.isFinite(b.close));
  return dedupeSortBars(bars);
}

app.get("/api/health", (_req, res) => {
  res.json({
    ok: true,
    hasServerGeminiKey: Boolean(process.env.GEMINI_API_KEY),
    hasServerTwelveDataKey: Boolean(process.env.TWELVEDATA_API_KEY),
    service: "xauusd-trading-copilot",
  });
});

app.get("/api/live-xauusd", async (req, res) => {
  const requestedTfs = String(req.query?.tf || "M5,M15,H1,H4")
    .split(",")
    .map((s) => s.trim().toUpperCase())
    .filter((s) => ["M5", "M15", "H1", "H4"].includes(s));
  const tfList = requestedTfs.length > 0 ? requestedTfs : ["M5", "M15", "H1", "H4"];
  const tdKey = String(
    process.env.TWELVEDATA_API_KEY ||
      req.headers["x-twelvedata-key"] ||
      req.query?.apiKey ||
      ""
  ).trim();
  const tdSymbol = String(req.query?.symbol || "XAU/USD").trim();

  const warnings = [];

  // Priority 1: TwelveData API if key is available
  if (tdKey) {
    try {
      const [m5, m15, h1, h4] = await Promise.all([
        tfList.includes("M5") ? fetchTwelveDataInterval(tdKey, tdSymbol, "5min", 240) : Promise.resolve([]),
        tfList.includes("M15") ? fetchTwelveDataInterval(tdKey, tdSymbol, "15min", 180) : Promise.resolve([]),
        tfList.includes("H1") ? fetchTwelveDataInterval(tdKey, tdSymbol, "1h", 160) : Promise.resolve([]),
        tfList.includes("H4") ? fetchTwelveDataInterval(tdKey, tdSymbol, "4h", 90) : Promise.resolve([]),
      ]);
      const frames = {};
      if (tfList.includes("M5")) frames.M5 = m5;
      if (tfList.includes("M15")) frames.M15 = m15;
      if (tfList.includes("H1")) frames.H1 = h1;
      if (tfList.includes("H4")) frames.H4 = h4;
      const latestBar = m5[m5.length - 1] || m15[m15.length - 1] || h1[h1.length - 1] || h4[h4.length - 1];
      return res.json({
        ok: true,
        provider: "twelvedata",
        symbol: tdSymbol,
        fetchedAtIso: new Date().toISOString(),
        fetchedAtWib: formatWibIso(),
        price: latestBar?.close ?? null,
        frames,
        warnings,
      });
    } catch (err) {
      warnings.push(
        `TwelveData gagal (${err instanceof Error ? err.message : String(err)}), beralih ke Yahoo Finance fallback.`
      );
    }
  }

  // Priority 2: Yahoo Finance fallback (XAUUSD=X -> GC=F)
  const yahooCandidates = ["XAUUSD=X", "GC=F"];
  for (const sym of yahooCandidates) {
    try {
      const needM5 = tfList.includes("M5");
      const needM15 = tfList.includes("M15");
      const needH1 = tfList.includes("H1") || tfList.includes("H4");

      const [m5Raw, m15Raw, h1Raw] = await Promise.all([
        needM5 ? fetchYahooInterval(sym, "5m", "5d") : Promise.resolve([]),
        needM15 ? fetchYahooInterval(sym, "15m", "1mo") : Promise.resolve([]),
        needH1 ? fetchYahooInterval(sym, "1h", "3mo") : Promise.resolve([]),
      ]);

      const frames = {};
      if (tfList.includes("M5")) frames.M5 = m5Raw.slice(-300);
      if (tfList.includes("M15")) frames.M15 = m15Raw.slice(-240);
      if (tfList.includes("H1")) frames.H1 = h1Raw.slice(-200);
      if (tfList.includes("H4")) {
        frames.H4 = resampleBarsServer(h1Raw, 14400).slice(-120);
      }

      const latestBar =
        frames.M5?.[frames.M5.length - 1] ||
        frames.M15?.[frames.M15.length - 1] ||
        frames.H1?.[frames.H1.length - 1] ||
        frames.H4?.[frames.H4.length - 1];

      if (sym === "GC=F") {
        // Clear noisy 404 probe note from XAUUSD=X since GC=F succeeded cleanly
        warnings.length = 0;
      }

      return res.json({
        ok: true,
        provider: sym === "XAUUSD=X" ? "yahoo_xauusd" : "yahoo_gcf",
        symbol: sym,
        fetchedAtIso: new Date().toISOString(),
        fetchedAtWib: formatWibIso(),
        price: latestBar?.close ?? null,
        frames,
        warnings,
      });
    } catch (err) {
      warnings.push(
        `Yahoo ${sym}: ${err instanceof Error ? err.message : String(err)}`
      );
    }
  }

  return res.status(502).json({
    ok: false,
    error: "Gagal mengambil data live XAUUSD dari TwelveData maupun Yahoo Finance.",
    warnings,
  });
});

app.post("/api/gemini", async (req, res) => {
  const apiKey = String(process.env.GEMINI_API_KEY || "").trim();
  if (!apiKey) {
    return res.status(500).json({
      error: "GEMINI_API_KEY belum dikonfigurasi di environment server.",
    });
  }

  const rawMessages = Array.isArray(req.body?.messages) ? req.body.messages : null;
  const prompt = String(req.body?.prompt || "").trim();
  const systemInstruction = String(req.body?.systemInstruction || "").trim();
  const model = String(req.body?.model || "gemini-2.5-flash");

  if ((!rawMessages || rawMessages.length === 0) && !prompt) {
    return res.status(400).json({ error: "Prompt atau messages kosong." });
  }

  const contents =
    rawMessages && rawMessages.length > 0
      ? rawMessages
          .filter((m) => m && String(m.text || "").trim().length > 0)
          .map((m) => ({
            role: m.role === "assistant" || m.role === "model" ? "model" : "user",
            parts: [{ text: String(m.text || "").trim() }],
          }))
      : prompt;

  try {
    const ai = new GoogleGenAI({
      apiKey,
      httpOptions: { headers: { "User-Agent": "aistudio-build" } },
    });
    const response = await ai.models.generateContent({
      model,
      contents,
      config: systemInstruction ? { systemInstruction } : undefined,
    });
    res.json({ text: response.text || "" });
  } catch (err) {
    const rawMsg = err instanceof Error ? err.message : String(err);
    const friendly = rawMsg.includes("API_KEY_INVALID") || rawMsg.includes("API key not valid")
      ? "Gemini API Key di server tidak valid. Periksa GEMINI_API_KEY pada Settings > Secrets."
      : rawMsg;
    res.status(500).json({ error: friendly });
  }
});

async function startServer() {
  const isProd = process.env.NODE_ENV === "production";
  let viteMounted = false;

  if (!isProd) {
    try {
      const { createServer: createViteServer } = await import("vite");
      const vite = await createViteServer({
        server: {
          middlewareMode: true,
          allowedHosts: true,
        },
        appType: "spa",
      });
      app.use(vite.middlewares);
      viteMounted = true;
    } catch {
      // Fallback to static dist serving if vite is unavailable
    }
  }

  if (!viteMounted) {
    const distDir = path.join(__dirname, "dist");
    app.use(express.static(distDir));
    app.get("*", (_req, res) => {
      res.sendFile(path.join(distDir, "index.html"));
    });
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`XAUUSD Copilot server listening on port ${PORT}`);
  });
}

const isMain =
  process.argv[1] && path.resolve(process.argv[1]) === path.resolve(__filename);
if (isMain) {
  startServer();
}
