import { evaluateH1, evaluateH4, evaluateM15 } from "./tpie";
import type {
  Bar,
  CharacterResult,
  FibResult,
  Frames,
  MarketCharacter,
  MarketMapResult,
  SnrLevel,
  SnrResult,
} from "./types";

function atrPercentile(
  df: Bar[] | undefined,
  n = 14,
  look = 100
): CharacterResult["atr"] {
  if (!df || df.length < n + 5) {
    return { atr: null, pct: 50.0, regime: "UNKNOWN" };
  }
  const tr: number[] = [];
  for (let i = 0; i < df.length; i++) {
    const hl = df[i].high - df[i].low;
    if (i === 0) {
      tr.push(hl);
    } else {
      const prevC = df[i - 1].close;
      tr.push(
        Math.max(hl, Math.abs(df[i].high - prevC), Math.abs(df[i].low - prevC))
      );
    }
  }
  const rollingAtr: number[] = [];
  for (let i = n - 1; i < tr.length; i++) {
    let sum = 0;
    for (let j = i - n + 1; j <= i; j++) sum += tr[j];
    rollingAtr.push(sum / n);
  }
  const atr = rollingAtr[rollingAtr.length - 1];
  const hist = rollingAtr.slice(-look);
  if (hist.length < 10) {
    return { atr, pct: 50.0, regime: "NORMAL" };
  }
  const pct = (hist.filter((x) => x < atr).length / hist.length) * 100;
  const regime = pct >= 75 ? "HIGH" : pct <= 25 ? "LOW" : "NORMAL";
  return { atr, pct: Math.round(pct * 10) / 10, regime };
}

export function evaluateCharacter(frames: Frames): CharacterResult {
  const h4 = evaluateH4(frames.H4);
  const h1 = evaluateH1(frames.H1, h4.thesis);
  const m15 = evaluateM15(frames.M15, h4.thesis);
  const atr = atrPercentile(frames.H1 ?? frames.M15);

  let character: MarketCharacter = "RANGE";
  let preferred: CharacterResult["preferred"] = "SNR_BOTH";
  let aggression = 2;
  const reasons: string[] = [];

  if (h4.thesis === "UNCLEAR") {
    character = "RANGE";
    preferred = "SNR_BOTH";
    aggression = 2;
    reasons.push("H4 tidak jelas → mode range / jangan maksa arah.");
  } else if (h1.fighting && m15.chase) {
    character = "REVERSAL_RISK";
    preferred = "REDUCE";
    aggression = 1;
    reasons.push("H1 fighting + harga chase → kurangi agresi (anti Jan-29).");
  } else if (h1.fighting) {
    character = "REVERSAL_RISK";
    preferred = "REDUCE";
    aggression = 2;
    reasons.push("H1 melawan H4 → early warning, stop ADD.");
  } else if (h4.thesis === "BULL") {
    character = "TRENDING_BULL";
    preferred = "BUY_ONLY";
    aggression = 3;
    reasons.push("H4 bull + H1 tidak fighting → bias BUY.");
    if (
      atr.regime === "HIGH" &&
      (m15.location === "PULLBACK_AREA" || m15.location === "MID_RANGE")
    ) {
      aggression = 4;
      reasons.push(
        "ATR tinggi + lokasi oke → January-like candidate (agresif terukur)."
      );
    }
    if (atr.regime === "HIGH" && m15.chase) {
      aggression = 4;
      reasons.push(
        "Expansion + extended: jangan chase; tunggu pullback kecil."
      );
    }
    if (m15.location === "PULLBACK_AREA") {
      aggression = Math.max(aggression, 4);
      reasons.push("Pullback area di trend bull — fokus BUY.");
    }
  } else if (h4.thesis === "BEAR") {
    character = "TRENDING_BEAR";
    preferred = "SELL_ONLY";
    aggression = 3;
    reasons.push("H4 bear + H1 tidak fighting → bias SELL.");
    if (
      atr.regime === "HIGH" &&
      (m15.location === "PULLBACK_AREA" || m15.location === "MID_RANGE")
    ) {
      aggression = 4;
      reasons.push("ATR tinggi + lokasi oke → momentum day candidate.");
    }
    if (m15.chase) {
      reasons.push("Extended bear: jangan FOMO sell; tunggu pullback.");
    }
  }

  if (atr.regime === "LOW" && character.startsWith("TRENDING")) {
    aggression = Math.min(aggression, 3);
    reasons.push("ATR rendah — jangan overclaim January mode.");
  }

  const planMix: Record<string, number> =
    preferred === "BUY_ONLY"
      ? { BUY: 70, WAIT: 20, COUNTER: 10 }
      : preferred === "SELL_ONLY"
        ? { SELL: 70, WAIT: 20, COUNTER: 10 }
        : preferred === "REDUCE"
          ? { WAIT: 60, SCALP: 30, COUNTER: 10 }
          : { BUY_SUP: 40, SELL_RES: 40, WAIT: 20 };

  const labels: Record<MarketCharacter, string> = {
    TRENDING_BULL: "[TREND DAY BULL]",
    TRENDING_BEAR: "[TREND DAY BEAR]",
    RANGE: "[RANGE DAY]",
    REVERSAL_RISK: "[REVERSAL RISK]",
  };

  const hints: Record<MarketCharacter, string> = {
    TRENDING_BULL: "BUY pullback · avoid counter SELL",
    TRENDING_BEAR: "SELL pullback · avoid counter BUY",
    RANGE: "Buy support · Sell resistance · no mid chase",
    REVERSAL_RISK: "Reduce size · no ADD · protect if in position",
  };

  return {
    character,
    label: labels[character],
    aggression,
    preferred,
    planMix,
    atr,
    reasons,
    modeHint: hints[character],
  };
}

function swingImpulse(df: Bar[] | undefined, look = 40): FibResult | null {
  if (!df || df.length < 15) return null;
  const win = df.slice(-look);
  let hiI = 0;
  let loI = 0;
  for (let i = 1; i < win.length; i++) {
    if (win[i].high > win[hiI].high) hiI = i;
    if (win[i].low < win[loI].low) loI = i;
  }
  const hi = win[hiI].high;
  const lo = win[loI].low;
  if (hi <= lo) return null;

  const direction = hiI > loI ? "UP" : "DOWN";
  const start = direction === "UP" ? lo : hi;
  const end = direction === "UP" ? hi : lo;
  const span = Math.abs(end - start);

  const levels =
    direction === "UP"
      ? {
          "0.0": end,
          "38.2": end - 0.382 * span,
          "50.0": end - 0.5 * span,
          "61.8": end - 0.618 * span,
          "100.0": start,
        }
      : {
          "0.0": end,
          "38.2": end + 0.382 * span,
          "50.0": end + 0.5 * span,
          "61.8": end + 0.618 * span,
          "100.0": start,
        };

  const roundedLevels: Record<string, number> = {};
  for (const [k, v] of Object.entries(levels)) {
    roundedLevels[k] = Math.round(v * 100) / 100;
  }

  const areaLo = Math.round(Math.min(levels["38.2"], levels["61.8"]) * 100) / 100;
  const areaHi = Math.round(Math.max(levels["38.2"], levels["61.8"]) * 100) / 100;

  return {
    ok: true,
    direction,
    sideBias: direction === "UP" ? "BUY" : "SELL",
    swingLow: lo,
    swingHigh: hi,
    levels: roundedLevels,
    areaLo,
    areaHi,
    note: "Fibonacci = AREA. Bukan jaminan bounce.",
  };
}

export function evaluateFib(frames: Frames, price: number | null): FibResult {
  const impulse =
    swingImpulse(frames.H1, 40) || swingImpulse(frames.M15, 60);
  if (!impulse || impulse.areaLo === undefined || impulse.areaHi === undefined) {
    return { ok: false, reason: "impulse kurang untuk fib" };
  }
  const px =
    price ??
    (frames.M5 && frames.M5.length > 0
      ? frames.M5[frames.M5.length - 1].close
      : null);
  const nearArea =
    px !== null
      ? (px >= impulse.areaLo && px <= impulse.areaHi) ||
        Math.abs(px - (impulse.areaLo + impulse.areaHi) / 2) <=
          Math.max(1.0, impulse.areaHi - impulse.areaLo)
      : false;

  return {
    ...impulse,
    price: px,
    nearArea,
  };
}

function findPivots(
  df: Bar[] | undefined,
  left = 2,
  right = 2
): { highs: number[]; lows: number[] } {
  if (!df || df.length < left + right + 5) return { highs: [], lows: [] };
  const highs: number[] = [];
  const lows: number[] = [];
  for (let i = left; i < df.length - right; i++) {
    let maxH = -Infinity;
    let minL = Infinity;
    for (let j = i - left; j <= i + right; j++) {
      if (df[j].high > maxH) maxH = df[j].high;
      if (df[j].low < minL) minL = df[j].low;
    }
    if (df[i].high === maxH) highs.push(df[i].high);
    if (df[i].low === minL) lows.push(df[i].low);
  }
  return { highs, lows };
}

function clusterLevels(
  levels: number[],
  tol: number
): Array<{ price: number; touches: number }> {
  if (levels.length === 0) return [];
  const sorted = [...levels].sort((a, b) => a - b);
  const clusters: number[][] = [[sorted[0]]];
  for (let i = 1; i < sorted.length; i++) {
    const cur = clusters[clusters.length - 1];
    const mean = cur.reduce((a, b) => a + b, 0) / cur.length;
    if (Math.abs(sorted[i] - mean) <= tol) {
      cur.push(sorted[i]);
    } else {
      clusters.push([sorted[i]]);
    }
  }
  return clusters.map((c) => ({
    price: Math.round((c.reduce((a, b) => a + b, 0) / c.length) * 100) / 100,
    touches: c.length,
  }));
}

export function evaluateSnr(frames: Frames, price: number | null): SnrResult {
  const h1 = frames.H1;
  let atr: number | null = null;
  if (h1 && h1.length >= 20) {
    const last14 = h1.slice(-14);
    atr = last14.reduce((a, b) => a + (b.high - b.low), 0) / 14;
  }
  const tol = Math.max(0.5, (atr ?? 5.0) * 0.25);

  const p15 = findPivots(frames.M15, 2, 2);
  const p1 = findPivots(h1, 3, 3);
  const resRaw = clusterLevels([...p15.highs, ...p1.highs], tol);
  const supRaw = clusterLevels([...p15.lows, ...p1.lows], tol);

  const calcStrength = (row: { price: number; touches: number }): number => {
    let s = Math.min(10, 3 + row.touches * 2);
    if (price !== null && atr && Math.abs(row.price - price) <= atr) {
      s = Math.min(10, s + 2);
    }
    return s;
  };

  const resistances: SnrLevel[] = resRaw
    .map((r) => ({ ...r, strength: calcStrength(r) }))
    .sort((a, b) => b.strength - a.strength)
    .slice(0, 5);

  const supports: SnrLevel[] = supRaw
    .map((s) => ({ ...s, strength: calcStrength(s) }))
    .sort((a, b) => b.strength - a.strength)
    .slice(0, 5);

  let nearestSupport: SnrLevel | null = null;
  let nearestResistance: SnrLevel | null = null;

  if (price !== null) {
    const below = supports.filter((s) => s.price <= price);
    const above = resistances.filter((r) => r.price >= price);
    nearestSupport =
      below.length > 0
        ? below.reduce((a, b) => (b.price > a.price ? b : a))
        : supports[0] || null;
    nearestResistance =
      above.length > 0
        ? above.reduce((a, b) => (b.price < a.price ? b : a))
        : resistances[0] || null;
  }

  return {
    supports,
    resistances,
    nearestSupport,
    nearestResistance,
    tol: Math.round(tol * 100) / 100,
    note: "SNR = peta level. Strength bukan winrate.",
  };
}

export function buildMarketMap(
  frames: Frames,
  symbol = "XAUUSD"
): MarketMapResult {
  const m5 = frames.M5;
  const m15 = frames.M15;
  const price =
    m5 && m5.length > 0
      ? m5[m5.length - 1].close
      : m15 && m15.length > 0
        ? m15[m15.length - 1].close
        : null;

  const character = evaluateCharacter(frames);
  const fibonacci = evaluateFib(frames, price);
  const snr = evaluateSnr(frames, price);

  const plans: string[] = [];
  if (character.character === "TRENDING_BULL") {
    plans.push("MODE TREND: fokus BUY pullback — avoid counter SELL.");
    if (fibonacci.ok && fibonacci.sideBias === "BUY") {
      plans.push(
        `Fib BUY AREA ${fibonacci.areaLo}–${fibonacci.areaHi} (38.2/50/61.8) — tunggu M5 rejection.`
      );
    }
    if (snr.nearestSupport) {
      plans.push(
        `SNR support ~${snr.nearestSupport.price} (str ${snr.nearestSupport.strength}/10) sebagai area hold/add-plan human.`
      );
    }
  } else if (character.character === "TRENDING_BEAR") {
    plans.push("MODE TREND: fokus SELL pullback — avoid counter BUY.");
    if (fibonacci.ok && fibonacci.sideBias === "SELL") {
      plans.push(
        `Fib SELL AREA ${fibonacci.areaLo}–${fibonacci.areaHi} — tunggu M5 rejection.`
      );
    }
    if (snr.nearestResistance) {
      plans.push(
        `SNR resistance ~${snr.nearestResistance.price} (str ${snr.nearestResistance.strength}/10).`
      );
    }
  } else if (character.character === "RANGE") {
    plans.push("MODE RANGE: scalp SNR — jangan mid-chase.");
    if (snr.nearestSupport) {
      plans.push(
        `BUY plan near support ${snr.nearestSupport.price} (str ${snr.nearestSupport.strength}/10).`
      );
    }
    if (snr.nearestResistance) {
      plans.push(
        `SELL plan near resistance ${snr.nearestResistance.price} (str ${snr.nearestResistance.strength}/10).`
      );
    }
  } else {
    plans.push("MODE REVERSAL RISK: kurangi agresi, no ADD, hormati SL.");
  }

  plans.push(
    "Auto-gate tetap pakai V1 checklist (BUY_PLAN/SELL_PLAN) — map ini untuk human + review."
  );

  const now = new Date();
  const tsWib = now.toLocaleString("sv-SE", { timeZone: "Asia/Jakarta" }) + " WIB";

  return {
    tsIso: now.toISOString(),
    tsWib,
    symbol,
    price,
    character,
    fibonacci,
    snr,
    plans,
    v1Note:
      "Execution Agent hanya eksekusi bila Decision v3 = BUY_PLAN/SELL_PLAN.",
  };
}
