import type { Bar, Frames, Timeframe } from "./types";

export type DetectedInputTf =
  | "M1"
  | "M5"
  | "M15"
  | "H1"
  | "H4"
  | "UNKNOWN";

export interface CsvParseReport {
  rawBars: Bar[];
  frames: Frames;
  detectedTf: DetectedInputTf;
  medianStepSec: number;
  validCount: number;
  skippedRows: number;
  duplicateCount: number;
  startTimeSec: number;
  endTimeSec: number;
  startWib: string;
  endWib: string;
  h4Count: number;
  h4Warning: boolean;
  warnings: string[];
}

export function formatWib(unixSec: number): string {
  if (!Number.isFinite(unixSec)) return "—";
  return (
    new Date(unixSec * 1000).toLocaleString("sv-SE", {
      timeZone: "Asia/Jakarta",
    }) + " WIB"
  );
}

function isAscendingUnique(bars: Bar[]): boolean {
  for (let i = 1; i < bars.length; i++) {
    if (bars[i].time <= bars[i - 1].time) return false;
  }
  return true;
}

function dedupeAndSortBars(bars: Bar[]): {
  sorted: Bar[];
  duplicateCount: number;
} {
  if (bars.length === 0) return { sorted: [], duplicateCount: 0 };
  if (isAscendingUnique(bars)) {
    return { sorted: bars, duplicateCount: 0 };
  }
  const ordered = [...bars].sort((a, b) => a.time - b.time);
  const out: Bar[] = [];
  let duplicateCount = 0;
  for (const b of ordered) {
    const prev = out[out.length - 1];
    if (prev && prev.time === b.time) {
      out[out.length - 1] = b;
      duplicateCount++;
    } else {
      out.push(b);
    }
  }
  return { sorted: out, duplicateCount };
}

function resampleBars(bars: Bar[], bucketSec: number): Bar[] {
  if (bars.length === 0) return [];
  const sorted = isAscendingUnique(bars)
    ? bars
    : [...bars].sort((a, b) => a.time - b.time);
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

  return Array.from(buckets.values());
}

export function detectInputTimeframe(sortedBars: Bar[]): {
  detectedTf: DetectedInputTf;
  medianStepSec: number;
} {
  if (sortedBars.length < 2) {
    return { detectedTf: "UNKNOWN", medianStepSec: 0 };
  }
  const limit = Math.min(sortedBars.length, 2000);
  const diffs: number[] = [];
  for (let i = 1; i < limit; i++) {
    const d = sortedBars[i].time - sortedBars[i - 1].time;
    if (d > 0) diffs.push(d);
  }
  if (diffs.length === 0) {
    return { detectedTf: "UNKNOWN", medianStepSec: 0 };
  }
  diffs.sort((a, b) => a - b);
  const medianStepSec = diffs[Math.floor(diffs.length / 2)];

  let detectedTf: DetectedInputTf = "UNKNOWN";
  if (medianStepSec <= 90) detectedTf = "M1";
  else if (medianStepSec <= 450) detectedTf = "M5";
  else if (medianStepSec <= 1800) detectedTf = "M15";
  else if (medianStepSec <= 7200) detectedTf = "H1";
  else if (medianStepSec <= 28800) detectedTf = "H4";

  return { detectedTf, medianStepSec };
}

export function buildFramesFromM5(m5: Bar[]): Frames {
  const { sorted } = dedupeAndSortBars(m5);
  return {
    M5: sorted,
    M15: resampleBars(sorted, 900),
    H1: resampleBars(sorted, 3600),
    H4: resampleBars(sorted, 14400),
  };
}

export function buildFramesForDetectedTf(
  sortedBars: Bar[],
  detectedTf: DetectedInputTf
): { frames: Frames; warnings: string[] } {
  const warnings: string[] = [];
  if (detectedTf === "M1" || detectedTf === "M5" || detectedTf === "UNKNOWN") {
    const m5 = resampleBars(sortedBars, 300);
    if (detectedTf === "UNKNOWN") {
      warnings.push(
        "Timeframe input tidak standar; diperlakukan sebagai resolusi dasar M5 untuk resampling."
      );
    }
    return { frames: buildFramesFromM5(m5), warnings };
  }
  if (detectedTf === "M15") {
    const m15 = resampleBars(sortedBars, 900);
    warnings.push(
      "Input terdeteksi sebagai M15 — otomatis di-resample ke M15/H1/H4. Trigger M5 & Trading Lab M5 membutuhkan bar M1 atau M5."
    );
    return {
      frames: {
        M15: m15,
        H1: resampleBars(m15, 3600),
        H4: resampleBars(m15, 14400),
      },
      warnings,
    };
  }
  if (detectedTf === "H1") {
    const h1 = resampleBars(sortedBars, 3600);
    warnings.push(
      "Input terdeteksi sebagai H1 — hanya H1 & H4 yang tersedia. Decision Engine memerlukan M5 & M15."
    );
    return {
      frames: {
        H1: h1,
        H4: resampleBars(h1, 14400),
      },
      warnings,
    };
  }
  const h4 = resampleBars(sortedBars, 14400);
  warnings.push(
    "Input terdeteksi sebagai H4 — hanya H4 yang tersedia. Decision Engine memerlukan M5, M15, dan H1."
  );
  return {
    frames: { H4: h4 },
    warnings,
  };
}

export function generateSampleFrames(): Frames {
  // Generate 2,400 M5 bars (~8.3 days = ~50 H4 bars, ~200 H1 bars, ~800 M15 bars)
  // Structured with an uptrend + healthy pullback + M5 reclaim at the end so all engines work live.
  const count = 2400;
  const endSec = Math.floor(Date.now() / 1000 / 300) * 300;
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

const DT_RE =
  /^(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})(?:[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$/;

function parseTimestampSec(raw: string): number {
  const trimmed = raw.trim();
  if (/^\d{10}$/.test(trimmed)) return Number(trimmed);
  if (/^\d{13}$/.test(trimmed)) return Math.floor(Number(trimmed) / 1000);

  const m = DT_RE.exec(trimmed);
  if (m) {
    const year = Number(m[1]);
    const month = Number(m[2]) - 1;
    const day = Number(m[3]);
    const hour = m[4] ? Number(m[4]) : 0;
    const min = m[5] ? Number(m[5]) : 0;
    const sec = m[6] ? Number(m[6]) : 0;
    return Math.floor(Date.UTC(year, month, day, hour, min, sec) / 1000);
  }

  const normalized = trimmed.replace(/\./g, "-");
  const parsedMs = Date.parse(
    normalized.includes("T") || normalized.endsWith("Z")
      ? normalized
      : normalized + " UTC"
  );
  return Number.isNaN(parsedMs) ? Number.NaN : Math.floor(parsedMs / 1000);
}

export function parseAndValidateOhlcv(text: string): CsvParseReport {
  const cleanText = text.replace(/^\uFEFF/, "");
  const lines = cleanText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length < 2) {
    throw new Error("File kosong atau kurang dari 2 baris.");
  }

  const firstLine = lines[0];
  const sep = firstLine.includes("\t")
    ? "\t"
    : firstLine.includes(";") && !firstLine.includes(",")
      ? ";"
      : ",";

  const headers = firstLine
    .split(sep)
    .map((h) => h.replace(/[<>"']/g, "").trim().toLowerCase());

  const idxDate = headers.findIndex((h) =>
    ["datetime", "date", "timestamp", "time", "gmt time"].includes(h)
  );
  const idxTimeOnly = headers.findIndex((h) => h === "time");
  const idxOpen = headers.findIndex((h) => h === "open");
  const idxHigh = headers.findIndex((h) => h === "high");
  const idxLow = headers.findIndex((h) => h === "low");
  const idxClose = headers.findIndex((h) => h === "close");
  const idxTickVol = headers.findIndex((h) => h === "tickvol");
  const idxVol = headers.findIndex((h) => ["volume", "vol"].includes(h));

  if (idxOpen < 0 || idxHigh < 0 || idxLow < 0 || idxClose < 0) {
    throw new Error(
      "Kolom wajib tidak ditemukan. Pastikan ada header: datetime,open,high,low,close atau format MT5 (<DATE> <TIME> <OPEN> <HIGH> <LOW> <CLOSE>)."
    );
  }

  const bars: Bar[] = [];
  let skippedRows = 0;

  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(sep);
    if (cols.length < 5) {
      skippedRows++;
      continue;
    }

    let dtRaw = idxDate >= 0 ? (cols[idxDate] ?? "").trim() : cols[0].trim();
    if (
      idxDate >= 0 &&
      idxTimeOnly >= 0 &&
      idxTimeOnly !== idxDate &&
      cols[idxTimeOnly]
    ) {
      dtRaw = `${dtRaw} ${cols[idxTimeOnly].trim()}`;
    }

    const timeSec = parseTimestampSec(dtRaw);
    if (!Number.isFinite(timeSec)) {
      skippedRows++;
      continue;
    }

    const open = Number(cols[idxOpen]);
    const high = Number(cols[idxHigh]);
    const low = Number(cols[idxLow]);
    const close = Number(cols[idxClose]);
    if (
      !Number.isFinite(open) ||
      !Number.isFinite(high) ||
      !Number.isFinite(low) ||
      !Number.isFinite(close)
    ) {
      skippedRows++;
      continue;
    }

    let volume = 1;
    if (idxTickVol >= 0) {
      const tv = Number(cols[idxTickVol]);
      if (Number.isFinite(tv) && tv > 0) volume = tv;
    }
    if (volume === 1 && idxVol >= 0) {
      const v = Number(cols[idxVol]);
      if (Number.isFinite(v) && v > 0) volume = v;
    }

    bars.push({
      time: timeSec,
      open,
      high,
      low,
      close,
      volume,
    });
  }

  if (bars.length < 30) {
    throw new Error(
      `Hanya terbaca ${bars.length} bar valid. Minimal 30 bar diperlukan.`
    );
  }

  const { sorted: rawBars, duplicateCount } = dedupeAndSortBars(bars);
  const { detectedTf, medianStepSec } = detectInputTimeframe(rawBars);
  const { frames, warnings } = buildFramesForDetectedTf(rawBars, detectedTf);

  const h4Count = frames.H4?.length ?? 0;
  const h4Warning = h4Count < 25;
  if (h4Warning) {
    warnings.push(
      `Jumlah bar H4 hanya ${h4Count} (< 25). evaluateH4 membutuhkan minimal 25 bar H4 agar thesis BULL/BEAR aktif (saat ini H4 akan bernilai UNCLEAR).`
    );
  }
  if (duplicateCount > 0) {
    warnings.push(
      `${duplicateCount} baris dengan timestamp duplikat digabungkan otomatis.`
    );
  }
  if (skippedRows > 0) {
    warnings.push(`${skippedRows} baris tidak valid/kosong dilewati.`);
  }

  const startTimeSec = rawBars[0].time;
  const endTimeSec = rawBars[rawBars.length - 1].time;

  return {
    rawBars,
    frames,
    detectedTf,
    medianStepSec,
    validCount: rawBars.length,
    skippedRows,
    duplicateCount,
    startTimeSec,
    endTimeSec,
    startWib: formatWib(startTimeSec),
    endWib: formatWib(endTimeSec),
    h4Count,
    h4Warning,
    warnings,
  };
}

export function parseOhlcvCsv(text: string): Bar[] {
  return parseAndValidateOhlcv(text).rawBars;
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

export interface LiveProxyResponse {
  ok: boolean;
  provider: string;
  symbol: string;
  fetchedAtIso: string;
  fetchedAtWib: string;
  price: number | null;
  frames: Frames;
  warnings: string[];
  error?: string;
}

export async function fetchLiveXauusdFromProxy(
  twelveDataKey?: string,
  symbol = "XAU/USD"
): Promise<LiveProxyResponse> {
  const params = new URLSearchParams({ tf: "M5,M15,H1,H4", symbol });
  const headers: Record<string, string> = {};
  if (twelveDataKey?.trim()) {
    headers["x-twelvedata-key"] = twelveDataKey.trim();
  }
  const res = await fetch(`/api/live-xauusd?${params.toString()}`, {
    headers,
  });
  const data = (await res.json()) as LiveProxyResponse;
  if (!res.ok || !data.ok) {
    throw new Error(data.error || "Gagal mengambil data live dari /api/live-xauusd.");
  }
  return data;
}

