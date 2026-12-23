import type { Bar, Frames, Timeframe } from "./types";

function resampleBars(bars: Bar[], bucketSec: number): Bar[] {
  if (bars.length === 0) return [];
  const sorted = [...bars].sort((a, b) => a.time - b.time);
  const buckets = new Map<number, Bar>();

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

  return Array.from(buckets.values()).sort((a, b) => a.time - b.time);
}

export function buildFramesFromM5(m5: Bar[]): Frames {
  const sorted = [...m5].sort((a, b) => a.time - b.time);
  return {
    M5: sorted,
    M15: resampleBars(sorted, 900),
    H1: resampleBars(sorted, 3600),
    H4: resampleBars(sorted, 14400),
  };
}

export function generateSampleFrames(): Frames {
  // Generate 2,400 M5 bars (~8.3 days = ~50 H4 bars, ~200 H1 bars, ~800 M15 bars)
  // Structured with an uptrend + healthy pullback + M5 reclaim at the end so all engines work live.
  const count = 2400;
  const endSec = Math.floor(Date.now() / 300) * 300;
  const startSec = endSec - (count - 1) * 300;
  const m5: Bar[] = [];
  let price = 2642.0;

  for (let i = 0; i < count; i++) {
    const t = startSec + i * 300;
    const phase = i / count;
    let drift = 0.045;
    if (phase > 0.72 && phase < 0.88) drift = -0.05; // pullback
    if (phase >= 0.88 && phase < 0.985) drift = -0.025; // M15 pullback zone
    if (phase >= 0.985) drift = 0.14; // M5 bullish reclaim

    const wave =
      Math.sin(i * 0.11) * 0.55 +
      Math.cos(i * 0.037) * 0.85 +
      Math.sin(i * 0.43) * 0.28;
    const open = price;
    const close = Math.max(2500, open + drift + wave * 0.22);
    const wickUp = 0.35 + Math.abs(Math.sin(i * 0.7)) * 0.65;
    const wickDn = 0.35 + Math.abs(Math.cos(i * 0.5)) * 0.65;
    const high = Math.max(open, close) + wickUp;
    const low = Math.min(open, close) - wickDn;

    // Make last bar a clean bullish rejection/reclaim for demo readiness
    if (i === count - 1) {
      const prevHigh = m5[m5.length - 1].high;
      const finalOpen = Math.min(open, prevHigh - 0.3);
      const finalClose = prevHigh + 0.45;
      m5.push({
        time: t,
        open: round2(finalOpen),
        high: round2(finalClose + 0.25),
        low: round2(finalOpen - 0.95),
        close: round2(finalClose),
        volume: 145,
      });
    } else {
      m5.push({
        time: t,
        open: round2(open),
        high: round2(high),
        low: round2(low),
        close: round2(close),
        volume: 80 + (i % 60),
      });
    }
    price = m5[m5.length - 1].close;
  }

  return buildFramesFromM5(m5);
}

function round2(v: number): number {
  return Math.round(v * 100) / 100;
}

export function parseOhlcvCsv(text: string): Bar[] {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length < 2) {
    throw new Error("CSV kosong atau kurang dari 2 baris.");
  }

  const sep = lines[0].includes("\t") ? "\t" : ",";
  const headers = lines[0]
    .split(sep)
    .map((h) => h.replace(/[<>"']/g, "").trim().toLowerCase());

  const idxDate = headers.findIndex((h) =>
    ["datetime", "date", "time", "timestamp"].includes(h)
  );
  const idxTimeOnly = headers.findIndex((h) => h === "time");
  const idxOpen = headers.findIndex((h) => h === "open");
  const idxHigh = headers.findIndex((h) => h === "high");
  const idxLow = headers.findIndex((h) => h === "low");
  const idxClose = headers.findIndex((h) => h === "close");
  const idxVol = headers.findIndex((h) =>
    ["volume", "tickvol", "vol"].includes(h)
  );

  if (idxOpen < 0 || idxHigh < 0 || idxLow < 0 || idxClose < 0) {
    throw new Error(
      "Kolom wajib tidak ditemukan. Pastikan ada: datetime,open,high,low,close"
    );
  }

  const bars: Bar[] = [];
  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(sep).map((c) => c.trim());
    if (cols.length < 5) continue;

    let dtRaw = idxDate >= 0 ? cols[idxDate] : cols[0];
    if (
      headers[0] === "date" &&
      idxTimeOnly >= 0 &&
      idxTimeOnly !== idxDate &&
      cols[idxTimeOnly]
    ) {
      dtRaw = `${cols[0]} ${cols[idxTimeOnly]}`;
    }
    const normalized = dtRaw.replace(/\./g, "-");
    const parsedMs = /^\d{10,13}$/.test(normalized)
      ? normalized.length === 10
        ? Number(normalized) * 1000
        : Number(normalized)
      : Date.parse(normalized.includes("T") ? normalized : normalized + " UTC");

    if (Number.isNaN(parsedMs)) continue;
    const open = Number(cols[idxOpen]);
    const high = Number(cols[idxHigh]);
    const low = Number(cols[idxLow]);
    const close = Number(cols[idxClose]);
    if ([open, high, low, close].some((n) => Number.isNaN(n))) continue;

    bars.push({
      time: Math.floor(parsedMs / 1000),
      open,
      high,
      low,
      close,
      volume: idxVol >= 0 ? Number(cols[idxVol]) || 1 : 1,
    });
  }

  if (bars.length < 30) {
    throw new Error(
      `Hanya terbaca ${bars.length} bar valid. Minimal 30 bar diperlukan.`
    );
  }

  return bars.sort((a, b) => a.time - b.time);
}

async function fetchTwelveTf(
  apiKey: string,
  symbol: string,
  interval: string,
  outputsize: number
): Promise<Bar[]> {
  const url = `https://api.twelvedata.com/time_series?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}&outputsize=${outputsize}&apikey=${encodeURIComponent(apiKey)}`;
  const res = await fetch(url);
  const data = await res.json();
  if (data.status === "error" || !Array.isArray(data.values)) {
    throw new Error(data.message || `TwelveData error (${interval})`);
  }
  const bars: Bar[] = data.values
    .map((v: Record<string, string>) => ({
      time: Math.floor(Date.parse(v.datetime.replace(" ", "T") + "Z") / 1000),
      open: Number(v.open),
      high: Number(v.high),
      low: Number(v.low),
      close: Number(v.close),
      volume: Number(v.volume || 1),
    }))
    .filter((b: Bar) => !Number.isNaN(b.time) && !Number.isNaN(b.close));

  return bars.sort((a, b) => a.time - b.time);
}

export async function fetchTwelveDataFrames(
  apiKey: string,
  symbol = "XAU/USD"
): Promise<Frames> {
  const [m5, m15, h1, h4] = await Promise.all([
    fetchTwelveTf(apiKey, symbol, "5min", 240),
    fetchTwelveTf(apiKey, symbol, "15min", 160),
    fetchTwelveTf(apiKey, symbol, "1h", 150),
    fetchTwelveTf(apiKey, symbol, "4h", 80),
  ]);
  return { M5: m5, M15: m15, H1: h1, H4: h4 } satisfies Record<Timeframe, Bar[]>;
}
