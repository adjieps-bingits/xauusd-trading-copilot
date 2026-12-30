import { pointsToPrice, priceToPoints } from "./exitEngine";
import { formatWib } from "./dataFeed";
import type {
  Bar,
  ChatMessage,
  CustomStrategyConfig,
  DecisionAction,
  DecisionResult,
  ExitPersonality,
  Frames,
  H1Warning,
  H4Thesis,
  HarmonicPatternResult,
  HarmonicPatternType,
  HarmonicPoint,
  LifecycleState,
  LiveSourceMode,
  MarketMapResult,
  OpenPosition,
  OpenPositionAnalysis,
  PositionRecommendation,
  StrategyEvaluation,
  StrategyId,
} from "./types";

export const DEFAULT_CUSTOM_STRATEGY: CustomStrategyConfig = {
  name: "My Gold Scalp Rules",
  triggerTf: "M15",
  mode: "SCALP",
  tpPoints: 200,
  slPoints: 250,
  requireH4Align: true,
  useHarmonic: false,
  notes: "Entry hanya di area struktur yang bersih dengan konfirmasi rejection candle.",
};

function round2(v: number): number {
  return Math.round(v * 100) / 100;
}

function round3(v: number): number {
  return Math.round(v * 1000) / 1000;
}

interface RawPivot {
  kind: "HIGH" | "LOW";
  index: number;
  time: number;
  price: number;
}

function extractAlternatingPivots(bars: Bar[], lr = 3): RawPivot[] {
  if (bars.length < lr * 2 + 5) return [];
  const raw: RawPivot[] = [];
  for (let i = lr; i < bars.length - lr; i++) {
    let isHigh = true;
    let isLow = true;
    for (let j = i - lr; j <= i + lr; j++) {
      if (j === i) continue;
      if (bars[j].high > bars[i].high) isHigh = false;
      if (bars[j].low < bars[i].low) isLow = false;
    }
    if (isHigh && !isLow) {
      raw.push({ kind: "HIGH", index: i, time: bars[i].time, price: bars[i].high });
    } else if (isLow && !isHigh) {
      raw.push({ kind: "LOW", index: i, time: bars[i].time, price: bars[i].low });
    }
  }

  // Enforce strict alternation HIGH -> LOW -> HIGH by keeping the more extreme pivot
  const alt: RawPivot[] = [];
  for (const p of raw) {
    const prev = alt[alt.length - 1];
    if (!prev) {
      alt.push(p);
    } else if (prev.kind === p.kind) {
      if (
        (p.kind === "HIGH" && p.price >= prev.price) ||
        (p.kind === "LOW" && p.price <= prev.price)
      ) {
        alt[alt.length - 1] = p;
      }
    } else {
      alt.push(p);
    }
  }

  // Append active forming endpoint D from the tail if needed
  const lastAlt = alt[alt.length - 1];
  const lastBarIdx = bars.length - 1;
  if (lastAlt && lastBarIdx - lastAlt.index >= 2) {
    const tail = bars.slice(lastAlt.index + 1);
    if (lastAlt.kind === "HIGH") {
      let minIdx = 0;
      for (let k = 1; k < tail.length; k++) {
        if (tail[k].low < tail[minIdx].low) minIdx = k;
      }
      alt.push({
        kind: "LOW",
        index: lastAlt.index + 1 + minIdx,
        time: tail[minIdx].time,
        price: tail[minIdx].low,
      });
    } else {
      let maxIdx = 0;
      for (let k = 1; k < tail.length; k++) {
        if (tail[k].high > tail[maxIdx].high) maxIdx = k;
      }
      alt.push({
        kind: "HIGH",
        index: lastAlt.index + 1 + maxIdx,
        time: tail[maxIdx].time,
        price: tail[maxIdx].high,
      });
    }
  }

  return alt;
}

function inRange(val: number, min: number, max: number): boolean {
  return val >= min && val <= max;
}

function matchXabcdPattern(
  X: RawPivot,
  A: RawPivot,
  B: RawPivot,
  C: RawPivot,
  D: RawPivot
): {
  patternType: HarmonicPatternType;
  direction: "BUY" | "SELL";
  bXa: number;
  cAb: number;
  dXa: number;
  dBc: number;
  przLo: number;
  przHi: number;
  sl: number;
  fitError: number;
} | null {
  const isBull =
    X.kind === "LOW" &&
    A.kind === "HIGH" &&
    B.kind === "LOW" &&
    C.kind === "HIGH" &&
    D.kind === "LOW" &&
    A.price > X.price &&
    B.price < A.price &&
    C.price > B.price &&
    C.price < A.price &&
    D.price < C.price;

  const isBear =
    X.kind === "HIGH" &&
    A.kind === "LOW" &&
    B.kind === "HIGH" &&
    C.kind === "LOW" &&
    D.kind === "HIGH" &&
    A.price < X.price &&
    B.price > A.price &&
    C.price < B.price &&
    C.price > A.price &&
    D.price > C.price;

  if (!isBull && !isBear) return null;

  const xa = Math.abs(A.price - X.price);
  const ab = Math.abs(B.price - A.price);
  const bc = Math.abs(C.price - B.price);
  const cd = Math.abs(D.price - C.price);
  const ad = Math.abs(A.price - D.price);

  if (xa < 0.8 || ab < 0.3 || bc < 0.2) return null;

  const bXa = ab / xa;
  const cAb = bc / ab;
  const dXa = ad / xa;
  const dBc = cd / bc;

  if (!inRange(cAb, 0.35, 0.92)) return null;

  const dir: "BUY" | "SELL" = isBull ? "BUY" : "SELL";
  const sign = isBull ? -1 : 1; // D moves opposite from A relative to A, or from X

  const candidates: Array<{
    patternType: HarmonicPatternType;
    idealDXa: number;
    idealBXa: number;
    przIdealXa: number;
    przIdealBc: number;
    slFactorXa: number;
    valid: boolean;
  }> = [
    {
      patternType: "Gartley",
      idealBXa: 0.618,
      idealDXa: 0.786,
      przIdealXa: 0.786,
      przIdealBc: 1.414,
      slFactorXa: 1.05,
      valid:
        inRange(bXa, 0.55, 0.69) &&
        inRange(dXa, 0.73, 0.84) &&
        inRange(dBc, 1.13, 1.72) &&
        (isBull ? D.price > X.price : D.price < X.price),
    },
    {
      patternType: "Bat",
      idealBXa: 0.45,
      idealDXa: 0.886,
      przIdealXa: 0.886,
      przIdealBc: 2.0,
      slFactorXa: 1.05,
      valid:
        inRange(bXa, 0.36, 0.55) &&
        inRange(dXa, 0.84, 0.94) &&
        inRange(dBc, 1.55, 2.7) &&
        (isBull ? D.price > X.price : D.price < X.price),
    },
    {
      patternType: "Butterfly",
      idealBXa: 0.786,
      idealDXa: 1.272,
      przIdealXa: 1.272,
      przIdealBc: 2.0,
      slFactorXa: 1.45,
      valid:
        inRange(bXa, 0.71, 0.85) &&
        inRange(dXa, 1.20, 1.36) &&
        inRange(dBc, 1.55, 2.7) &&
        (isBull ? D.price < X.price : D.price > X.price),
    },
    {
      patternType: "Crab",
      idealBXa: 0.5,
      idealDXa: 1.618,
      przIdealXa: 1.618,
      przIdealBc: 2.618,
      slFactorXa: 1.8,
      valid:
        inRange(bXa, 0.36, 0.65) &&
        inRange(dXa, 1.52, 1.72) &&
        inRange(dBc, 2.15, 3.7) &&
        (isBull ? D.price < X.price : D.price > X.price),
    },
  ];

  let best: (typeof candidates)[number] | null = null;
  let bestErr = Infinity;
  for (const cand of candidates) {
    if (!cand.valid) continue;
    const err = Math.abs(dXa - cand.idealDXa) + Math.abs(bXa - cand.idealBXa);
    if (err < bestErr) {
      bestErr = err;
      best = cand;
    }
  }
  if (!best) return null;

  const dTargetXa = A.price + sign * best.przIdealXa * xa;
  const dTargetBc = C.price + sign * best.przIdealBc * bc;
  const przLo = round2(Math.min(dTargetXa, dTargetBc, D.price) - 0.35);
  const przHi = round2(Math.max(dTargetXa, dTargetBc, D.price) + 0.35);
  const sl = round2(A.price + sign * best.slFactorXa * xa);

  return {
    patternType: best.patternType,
    direction: dir,
    bXa: round3(bXa),
    cAb: round3(cAb),
    dXa: round3(dXa),
    dBc: round3(dBc),
    przLo,
    przHi,
    sl,
    fitError: bestErr,
  };
}

function matchAbcdPattern(
  A: RawPivot,
  B: RawPivot,
  C: RawPivot,
  D: RawPivot
): {
  direction: "BUY" | "SELL";
  cAb: number;
  dBc: number;
  przLo: number;
  przHi: number;
  sl: number;
  fitError: number;
} | null {
  const isBull =
    A.kind === "HIGH" &&
    B.kind === "LOW" &&
    C.kind === "HIGH" &&
    D.kind === "LOW" &&
    A.price > B.price &&
    C.price > B.price &&
    C.price < A.price &&
    D.price < B.price;

  const isBear =
    A.kind === "LOW" &&
    B.kind === "HIGH" &&
    C.kind === "LOW" &&
    D.kind === "HIGH" &&
    A.price < B.price &&
    C.price < B.price &&
    C.price > A.price &&
    D.price > B.price;

  if (!isBull && !isBear) return null;

  const ab = Math.abs(B.price - A.price);
  const bc = Math.abs(C.price - B.price);
  const cd = Math.abs(D.price - C.price);
  if (ab < 0.8 || bc < 0.3) return null;

  const cAb = bc / ab;
  const dBc = cd / bc;
  const cdAb = cd / ab;

  if (!inRange(cAb, 0.55, 0.82) || !inRange(dBc, 1.15, 1.72) || !inRange(cdAb, 0.86, 1.16)) {
    return null;
  }

  const sign = isBull ? -1 : 1;
  const idealD = C.price + sign * ab;
  const przLo = round2(Math.min(idealD, D.price) - 0.35);
  const przHi = round2(Math.max(idealD, D.price) + 0.35);
  const sl = round2(idealD + sign * 0.25 * ab);
  const fitError = Math.abs(cdAb - 1.0) + Math.abs(cAb - 0.618);

  return {
    direction: isBull ? "BUY" : "SELL",
    cAb: round3(cAb),
    dBc: round3(dBc),
    przLo,
    przHi,
    sl,
    fitError,
  };
}

function toHarmonicPoint(
  label: HarmonicPoint["label"],
  p: RawPivot
): HarmonicPoint {
  return {
    label,
    time: p.time,
    price: round2(p.price),
    index: p.index,
  };
}

export function detectHarmonicOnBars(
  bars: Bar[] | undefined,
  timeframe: "M5" | "M15",
  h4Thesis: H4Thesis = "UNCLEAR",
  h1Warning: H1Warning = "UNKNOWN"
): HarmonicPatternResult {
  if (!bars || bars.length < 30) {
    return {
      detected: false,
      timeframe,
      reason: `Data ${timeframe} kurang (< 30 bar) untuk scan pola harmonik.`,
    };
  }

  const windowBars = bars.slice(-180);
  const currentPrice = windowBars[windowBars.length - 1].close;

  let pivots = extractAlternatingPivots(windowBars, 3);
  if (pivots.length < 5) {
    pivots = extractAlternatingPivots(windowBars, 2);
  }
  if (pivots.length < 4) {
    return {
      detected: false,
      timeframe,
      reason: `Belum cukup swing pivot pada ${timeframe}.`,
    };
  }

  let bestResult: HarmonicPatternResult | null = null;
  let bestScore = -1;

  // Scan recent XABCD windows ending within the last 14 bars
  for (let i = Math.max(0, pivots.length - 7); i <= pivots.length - 5; i++) {
    const [X, A, B, C, D] = [
      pivots[i],
      pivots[i + 1],
      pivots[i + 2],
      pivots[i + 3],
      pivots[i + 4],
    ];
    if (windowBars.length - 1 - D.index > 14) continue;

    const match = matchXabcdPattern(X, A, B, C, D);
    if (!match) continue;

    const adSpan = Math.abs(A.price - D.price);
    const entry = round2(currentPrice);
    const tp1Raw =
      match.direction === "BUY"
        ? D.price + Math.max(1.5, 0.382 * adSpan)
        : D.price - Math.max(1.5, 0.382 * adSpan);
    const tp2Raw =
      match.direction === "BUY"
        ? D.price + Math.max(2.5, 0.618 * adSpan)
        : D.price - Math.max(2.5, 0.618 * adSpan);

    const inPrz =
      currentPrice >= match.przLo - 1.5 && currentPrice <= match.przHi + 1.5;
    const h4Aligned =
      (match.direction === "BUY" && h4Thesis === "BULL") ||
      (match.direction === "SELL" && h4Thesis === "BEAR");
    const h1Aligned = h1Warning === "OK" || h1Warning === "SOFT";

    const score = Math.max(
      0,
      Math.min(
        100,
        Math.round(
          68 -
            match.fitError * 35 +
            (inPrz ? 15 : -8) +
            (h4Aligned ? 14 : -10) +
            (h1Aligned ? 5 : -8) +
            (timeframe === "M15" ? 4 : 0)
        )
      )
    );

    if (score > bestScore) {
      bestScore = score;
      const prefix = match.direction === "BUY" ? "Bullish" : "Bearish";
      bestResult = {
        detected: true,
        timeframe,
        patternType: match.patternType,
        patternName: `${prefix} ${match.patternType}`,
        direction: match.direction,
        points: {
          X: toHarmonicPoint("X", X),
          A: toHarmonicPoint("A", A),
          B: toHarmonicPoint("B", B),
          C: toHarmonicPoint("C", C),
          D: toHarmonicPoint("D", D),
        },
        ratios: {
          bXa: match.bXa,
          cAb: match.cAb,
          dXa: match.dXa,
          dBc: match.dBc,
        },
        przLo: match.przLo,
        przHi: match.przHi,
        entry,
        sl: match.sl,
        tp1: round2(tp1Raw),
        tp2: round2(tp2Raw),
        h4Aligned,
        h1Aligned,
        confluenceScore: score,
        reason: `${prefix} ${match.patternType} (${timeframe}) | B/XA=${match.bXa}, D/XA=${match.dXa} | PRZ ${match.przLo.toFixed(2)}–${match.przHi.toFixed(2)}`,
      };
    }
  }

  // Fallback scan for AB=CD if no 5-point XABCD found or if AB=CD scores higher
  for (let i = Math.max(0, pivots.length - 6); i <= pivots.length - 4; i++) {
    const [A, B, C, D] = [
      pivots[i],
      pivots[i + 1],
      pivots[i + 2],
      pivots[i + 3],
    ];
    if (windowBars.length - 1 - D.index > 12) continue;

    const match = matchAbcdPattern(A, B, C, D);
    if (!match) continue;

    const adSpan = Math.abs(A.price - D.price);
    const entry = round2(currentPrice);
    const tp1Raw =
      match.direction === "BUY"
        ? D.price + Math.max(1.5, 0.382 * adSpan)
        : D.price - Math.max(1.5, 0.382 * adSpan);
    const tp2Raw =
      match.direction === "BUY"
        ? D.price + Math.max(2.5, 0.618 * adSpan)
        : D.price - Math.max(2.5, 0.618 * adSpan);

    const inPrz =
      currentPrice >= match.przLo - 1.5 && currentPrice <= match.przHi + 1.5;
    const h4Aligned =
      (match.direction === "BUY" && h4Thesis === "BULL") ||
      (match.direction === "SELL" && h4Thesis === "BEAR");
    const h1Aligned = h1Warning === "OK" || h1Warning === "SOFT";

    const score = Math.max(
      0,
      Math.min(
        100,
        Math.round(
          58 -
            match.fitError * 30 +
            (inPrz ? 12 : -8) +
            (h4Aligned ? 14 : -10) +
            (h1Aligned ? 5 : -8)
        )
      )
    );

    if (score > bestScore) {
      bestScore = score;
      const prefix = match.direction === "BUY" ? "Bullish" : "Bearish";
      bestResult = {
        detected: true,
        timeframe,
        patternType: "AB=CD",
        patternName: `${prefix} AB=CD`,
        direction: match.direction,
        points: {
          A: toHarmonicPoint("A", A),
          B: toHarmonicPoint("B", B),
          C: toHarmonicPoint("C", C),
          D: toHarmonicPoint("D", D),
        },
        ratios: {
          bXa: null,
          cAb: match.cAb,
          dXa: null,
          dBc: match.dBc,
        },
        przLo: match.przLo,
        przHi: match.przHi,
        entry,
        sl: match.sl,
        tp1: round2(tp1Raw),
        tp2: round2(tp2Raw),
        h4Aligned,
        h1Aligned,
        confluenceScore: score,
        reason: `${prefix} AB=CD (${timeframe}) | C/AB=${match.cAb}, D/BC=${match.dBc} | PRZ ${match.przLo.toFixed(2)}–${match.przHi.toFixed(2)}`,
      };
    }
  }

  return (
    bestResult ?? {
      detected: false,
      timeframe,
      reason: `Tidak ada pola XABCD / AB=CD aktif di PRZ pada ${timeframe}.`,
    }
  );
}

export function scanHarmonicPatterns(
  frames: Frames,
  h4Thesis: H4Thesis,
  h1Warning: H1Warning
): { best: HarmonicPatternResult; byTf: { M5: HarmonicPatternResult; M15: HarmonicPatternResult } } {
  const m15 = detectHarmonicOnBars(frames.M15, "M15", h4Thesis, h1Warning);
  const m5 = detectHarmonicOnBars(frames.M5, "M5", h4Thesis, h1Warning);

  const scoreM15 = m15.detected ? m15.confluenceScore ?? 0 : -1;
  const scoreM5 = m5.detected ? m5.confluenceScore ?? 0 : -1;
  const best = scoreM15 >= scoreM5 && m15.detected ? m15 : m5.detected ? m5 : m15;

  return { best, byTf: { M5: m5, M15: m15 } };
}

function actionLabel(action: DecisionAction): string {
  const labels: Record<DecisionAction, string> = {
    BUY_PLAN: "RENCANA BUY",
    SELL_PLAN: "RENCANA SELL",
    WAIT: "TUNGGU",
    NO_TRADE: "TIDAK TRADE",
    HOLD: "TAHAN POSISI",
  };
  return labels[action];
}

export interface StrategyContext {
  frames: Frames;
  decisionV3: DecisionResult;
  marketMap: MarketMapResult;
  personality: ExitPersonality;
  customConfig: CustomStrategyConfig;
}

export function evaluateV3Scalp(ctx: StrategyContext): StrategyEvaluation {
  const { decisionV3, personality } = ctx;
  const px = decisionV3.price;
  const side: "BUY" | "SELL" | null =
    decisionV3.action === "BUY_PLAN" || decisionV3.bias === "BULLISH"
      ? "BUY"
      : decisionV3.action === "SELL_PLAN" || decisionV3.bias === "BEARISH"
        ? "SELL"
        : null;

  const tp =
    px !== null && side
      ? round2(
          side === "BUY"
            ? px + pointsToPrice(personality.scalpPoints)
            : px - pointsToPrice(personality.scalpPoints)
        )
      : null;

  return {
    strategyId: "V3_SCALP",
    strategyLabel: "V3 Core Scalp (TPIE Pencopet)",
    mode: "SCALP",
    action: decisionV3.action,
    labelActionId: decisionV3.labelActionId,
    bias: decisionV3.bias,
    confidenceScore: decisionV3.setupScore,
    entryZone: { lo: decisionV3.zone.lo, hi: decisionV3.zone.hi },
    entryPrice: px,
    sl: decisionV3.zone.invalid !== null ? round2(decisionV3.zone.invalid) : null,
    tp,
    reasonsId: decisionV3.reasonsId,
    planId: decisionV3.planId,
    details: {
      h4Thesis: decisionV3.h4.thesis,
      h1Warning: decisionV3.h1.warning,
      m15Location: decisionV3.m15.location,
      m5Trigger: decisionV3.trigger.ok,
      tpPoints: personality.scalpPoints,
    },
  };
}

export function evaluateHarmonicScalp(
  ctx: StrategyContext,
  harmonicScan?: ReturnType<typeof scanHarmonicPatterns>
): StrategyEvaluation {
  const { frames, decisionV3 } = ctx;
  const scan =
    harmonicScan ??
    scanHarmonicPatterns(frames, decisionV3.h4.thesis, decisionV3.h1.warning);
  const h = scan.best;
  const px = decisionV3.price;

  if (!h.detected || !h.direction || h.przLo === undefined || h.przHi === undefined) {
    return {
      strategyId: "HARMONIC_SCALP",
      strategyLabel: "Harmonic Scalp (XABCD / AB=CD)",
      mode: "SCALP",
      action: "WAIT",
      labelActionId: "TUNGGU",
      bias: decisionV3.bias,
      confidenceScore: 35,
      entryZone: { lo: null, hi: null },
      entryPrice: px,
      sl: null,
      tp: null,
      harmonic: h,
      reasonsId: [
        scan.byTf.M15.reason,
        scan.byTf.M5.reason,
        "Menunggu struktur XABCD / AB=CD menyentuh PRZ.",
      ],
      planId: ["Scan otomatis M5 & M15 aktif — jangan paksa entry sebelum pola D terbentuk."],
      details: {
        m15Status: scan.byTf.M15.patternName || "NONE",
        m5Status: scan.byTf.M5.patternName || "NONE",
      },
    };
  }

  const nearPrz =
    px !== null && px >= h.przLo - 1.5 && px <= h.przHi + 1.5;
  const score = h.confluenceScore ?? 50;
  const bias: StrategyEvaluation["bias"] =
    h.direction === "BUY" ? "BULLISH" : "BEARISH";

  let action: DecisionAction = "WAIT";
  if (nearPrz && score >= 70 && (h.h4Aligned || decisionV3.h4.thesis === "UNCLEAR")) {
    action = h.direction === "BUY" ? "BUY_PLAN" : "SELL_PLAN";
  }

  const reasonsId = [
    h.reason,
    h.h4Aligned
      ? `Searah H4 thesis (${decisionV3.h4.thesis}).`
      : `Perhatian: arah pola (${h.direction}) berlawanan / belum terkonfirmasi H4 (${decisionV3.h4.thesis}).`,
    nearPrz
      ? "Harga berada di dekat PRZ — pantau reaksi candle di D."
      : "Harga di luar PRZ — tunggu pullback kembali ke PRZ.",
  ];

  const planId = [
    `${h.patternName} (${h.timeframe}) — PRZ ${h.przLo.toFixed(2)}–${h.przHi.toFixed(2)}`,
    h.sl !== undefined ? `SL proteksi di ${h.sl.toFixed(2)}` : "Atur SL di luar titik X",
    h.tp1 !== undefined && h.tp2 !== undefined
      ? `TP1 (0.382 AD): ${h.tp1.toFixed(2)} · TP2 (0.618 AD): ${h.tp2.toFixed(2)}`
      : "Target Fibonacci AD",
  ];

  return {
    strategyId: "HARMONIC_SCALP",
    strategyLabel: "Harmonic Scalp (XABCD / AB=CD)",
    mode: "SCALP",
    action,
    labelActionId: actionLabel(action),
    bias,
    confidenceScore: score,
    entryZone: { lo: h.przLo, hi: h.przHi },
    entryPrice: h.entry ?? px,
    sl: h.sl ?? null,
    tp: h.tp1 ?? null,
    tp2: h.tp2 ?? null,
    prz: { lo: h.przLo, hi: h.przHi },
    harmonic: h,
    reasonsId,
    planId,
    details: {
      pattern: h.patternName ?? null,
      timeframe: h.timeframe,
      bXa: h.ratios?.bXa ?? null,
      cAb: h.ratios?.cAb ?? null,
      dXa: h.ratios?.dXa ?? null,
      dBc: h.ratios?.dBc ?? null,
      h4Aligned: Boolean(h.h4Aligned),
    },
  };
}

export function evaluateIntradaySwing(ctx: StrategyContext): StrategyEvaluation {
  const { decisionV3, marketMap, frames } = ctx;
  const px = decisionV3.price;
  const { h4, h1, m15 } = decisionV3;
  const { fibonacci, snr } = marketMap;

  if (h4.thesis === "UNCLEAR" || px === null) {
    return {
      strategyId: "INTRADAY_SWING",
      strategyLabel: "Intraday Swing (H4 + Fib + SNR)",
      mode: "INTRADAY",
      action: "NO_TRADE",
      labelActionId: "TIDAK TRADE",
      bias: "NETRAL",
      confidenceScore: 25,
      entryZone: { lo: null, hi: null },
      entryPrice: px,
      sl: null,
      tp: null,
      reasonsId: ["H4 thesis UNCLEAR — Intraday Swing hanya ikut tren H4 yang jelas."],
      planId: ["Tunggu penutupan H4 yang jelas di atas/bawah EMA20."],
      details: { h4Thesis: h4.thesis },
    };
  }

  const side: "BUY" | "SELL" = h4.thesis === "BULL" ? "BUY" : "SELL";
  const bias: StrategyEvaluation["bias"] =
    side === "BUY" ? "BULLISH" : "BEARISH";

  const fibOk =
    fibonacci.ok &&
    fibonacci.sideBias === side &&
    fibonacci.areaLo !== undefined &&
    fibonacci.areaHi !== undefined;
  const inFib = Boolean(fibOk && fibonacci.nearArea);
  const nearSnr =
    side === "BUY"
      ? Boolean(snr.nearestSupport && Math.abs(px - snr.nearestSupport.price) <= 3.0)
      : Boolean(snr.nearestResistance && Math.abs(px - snr.nearestResistance.price) <= 3.0);

  let score = 35;
  if (!h1.fighting) score += h1.agree ? 20 : 10;
  if (inFib) score += 20;
  if (nearSnr) score += 15;
  if (m15.location === "PULLBACK_AREA") score += 10;
  if (m15.chase) score -= 20;
  score = Math.max(0, Math.min(100, score));

  const action: DecisionAction =
    !h1.fighting && !m15.chase && (inFib || nearSnr || m15.location === "PULLBACK_AREA") && score >= 70
      ? side === "BUY"
        ? "BUY_PLAN"
        : "SELL_PLAN"
      : "WAIT";

  // Swing SL from H1/Fib structure
  const h1Slice = (frames.H1 ?? []).slice(-16);
  const swingLow =
    h1Slice.length > 0 ? Math.min(...h1Slice.map((b) => b.low)) : px - 4.0;
  const swingHigh =
    h1Slice.length > 0 ? Math.max(...h1Slice.map((b) => b.high)) : px + 4.0;

  const sl = round2(
    side === "BUY"
      ? Math.min(fibonacci.swingLow ?? swingLow, px - 2.5) - 0.5
      : Math.max(fibonacci.swingHigh ?? swingHigh, px + 2.5) + 0.5
  );

  // Intraday wider TP (300 - 600 points = $3.00 - $6.00)
  let tpPts = 450;
  if (side === "BUY" && snr.nearestResistance && snr.nearestResistance.price > px + 2.5) {
    tpPts = Math.min(600, Math.max(300, Math.round(priceToPoints(snr.nearestResistance.price - px))));
  } else if (side === "SELL" && snr.nearestSupport && snr.nearestSupport.price < px - 2.5) {
    tpPts = Math.min(600, Math.max(300, Math.round(priceToPoints(px - snr.nearestSupport.price))));
  }
  const tp = round2(
    side === "BUY" ? px + pointsToPrice(tpPts) : px - pointsToPrice(tpPts)
  );

  const entryZone =
    fibOk && fibonacci.areaLo !== undefined && fibonacci.areaHi !== undefined
      ? { lo: fibonacci.areaLo, hi: fibonacci.areaHi }
      : { lo: decisionV3.zone.lo, hi: decisionV3.zone.hi };

  const reasonsId = [
    `H4 thesis ${h4.thesis} · H1 ${h1.warning}.`,
    fibOk
      ? `Area Fib ${side} 38.2–61.8: ${fibonacci.areaLo}–${fibonacci.areaHi} (${inFib ? "DEKAT AREA" : "belum di area"}).`
      : "Fibonacci swing H1 belum terbentuk jelas.",
    side === "BUY" && snr.nearestSupport
      ? `Support terdekat ${snr.nearestSupport.price.toFixed(2)} (str ${snr.nearestSupport.strength}/10).`
      : side === "SELL" && snr.nearestResistance
        ? `Resistance terdekat ${snr.nearestResistance.price.toFixed(2)} (str ${snr.nearestResistance.strength}/10).`
        : "Pantau cluster SNR terdekat.",
  ];

  return {
    strategyId: "INTRADAY_SWING",
    strategyLabel: "Intraday Swing (H4 + Fib + SNR)",
    mode: "INTRADAY",
    action,
    labelActionId: actionLabel(action),
    bias,
    confidenceScore: score,
    entryZone,
    entryPrice: px,
    sl,
    tp,
    reasonsId,
    planId: [
      `Target swing intraday +${tpPts} poin (${tp.toFixed(2)})`,
      `SL struktur swing di ${sl.toFixed(2)}`,
      action === "WAIT"
        ? "Tunggu pullback ke Fib 38.2–61.8 atau SNR kuat tanpa chase."
        : "Setup intraday selaras — kelola risiko sesuai struktur swing.",
    ],
    details: {
      tpPoints: tpPts,
      inFibArea: inFib,
      nearSnr,
      atrRegime: marketMap.character.atr.regime,
    },
  };
}

export function evaluateCustomStrategy(
  ctx: StrategyContext,
  harmonicScan?: ReturnType<typeof scanHarmonicPatterns>
): StrategyEvaluation {
  const { frames, decisionV3, customConfig } = ctx;
  const tfBars = frames[customConfig.triggerTf] ?? frames.M15 ?? frames.M5 ?? [];
  const px =
    tfBars.length > 0 ? tfBars[tfBars.length - 1].close : decisionV3.price;
  const scan =
    harmonicScan ??
    scanHarmonicPatterns(frames, decisionV3.h4.thesis, decisionV3.h1.warning);

  if (tfBars.length < 5 || px === null) {
    return {
      strategyId: "CUSTOM",
      strategyLabel: `Custom: ${customConfig.name}`,
      mode: customConfig.mode,
      action: "NO_TRADE",
      labelActionId: "TIDAK TRADE",
      bias: "NETRAL",
      confidenceScore: 0,
      entryZone: { lo: null, hi: null },
      entryPrice: px,
      sl: null,
      tp: null,
      reasonsId: [`Bar ${customConfig.triggerTf} belum cukup untuk evaluasi Custom Strategy.`],
      planId: ["Pastikan sumber data memiliki bar pada timeframe trigger yang dipilih."],
      details: { triggerTf: customConfig.triggerTf },
    };
  }

  const cur = tfBars[tfBars.length - 1];
  const prev = tfBars[tfBars.length - 2];
  const rng = Math.max(cur.high - cur.low, 1e-9);
  const wickLow = Math.min(cur.open, cur.close) - cur.low;
  const wickHigh = cur.high - Math.max(cur.open, cur.close);

  const bullTrig =
    (cur.close > cur.open && wickLow >= 0.3 * rng) ||
    (cur.close > prev.high && cur.close > cur.open);
  const bearTrig =
    (cur.close < cur.open && wickHigh >= 0.3 * rng) ||
    (cur.close < prev.low && cur.close < cur.open);

  let desiredSide: "BUY" | "SELL" | null = null;
  if (customConfig.requireH4Align) {
    if (decisionV3.h4.thesis === "BULL") desiredSide = "BUY";
    else if (decisionV3.h4.thesis === "BEAR") desiredSide = "SELL";
  } else {
    if (bullTrig && !bearTrig) desiredSide = "BUY";
    else if (bearTrig && !bullTrig) desiredSide = "SELL";
    else if (decisionV3.h4.thesis === "BULL") desiredSide = "BUY";
    else if (decisionV3.h4.thesis === "BEAR") desiredSide = "SELL";
  }

  const trigOk =
    desiredSide === "BUY" ? bullTrig : desiredSide === "SELL" ? bearTrig : false;
  const harmonicOk =
    !customConfig.useHarmonic ||
    (scan.best.detected && scan.best.direction === desiredSide);

  let score = 30;
  if (desiredSide) score += 20;
  if (trigOk) score += 25;
  if (!decisionV3.h1.fighting) score += 10;
  if (!decisionV3.m15.chase) score += 10;
  if (customConfig.useHarmonic) score += harmonicOk ? 15 : -20;
  score = Math.max(0, Math.min(100, score));

  let action: DecisionAction = "WAIT";
  if (
    desiredSide &&
    trigOk &&
    harmonicOk &&
    !decisionV3.m15.chase &&
    score >= 70
  ) {
    action = desiredSide === "BUY" ? "BUY_PLAN" : "SELL_PLAN";
  } else if (customConfig.requireH4Align && decisionV3.h4.thesis === "UNCLEAR") {
    action = "NO_TRADE";
  }

  const safeTp = Math.max(50, Math.min(2000, Number(customConfig.tpPoints) || 150));
  const safeSl = Math.max(50, Math.min(2000, Number(customConfig.slPoints) || 250));
  const sl =
    desiredSide !== null
      ? round2(
          desiredSide === "BUY"
            ? px - pointsToPrice(safeSl)
            : px + pointsToPrice(safeSl)
        )
      : null;
  const tp =
    desiredSide !== null
      ? round2(
          desiredSide === "BUY"
            ? px + pointsToPrice(safeTp)
            : px - pointsToPrice(safeTp)
        )
      : null;

  const bias: StrategyEvaluation["bias"] =
    desiredSide === "BUY"
      ? "BULLISH"
      : desiredSide === "SELL"
        ? "BEARISH"
        : "NETRAL";

  const reasonsId = [
    `Trigger TF ${customConfig.triggerTf}: ${trigOk ? "Konfirmasi candle OK" : "Belum ada rejection/reclaim"}.`,
    customConfig.requireH4Align
      ? `Filter H4 wajib aktif (H4=${decisionV3.h4.thesis}).`
      : "Filter H4 opsional (bebas ikut momentum trigger TF).",
    customConfig.useHarmonic
      ? harmonicOk
        ? `Filter Harmonic OK (${scan.best.patternName}).`
        : "Filter Harmonic ON — belum ada pola harmonik searah."
      : "Filter Harmonic OFF.",
  ];
  if (customConfig.notes.trim()) {
    reasonsId.push(`Aturan pribadi: ${customConfig.notes.trim()}`);
  }

  return {
    strategyId: "CUSTOM",
    strategyLabel: `Custom: ${customConfig.name}`,
    mode: customConfig.mode,
    action,
    labelActionId: actionLabel(action),
    bias,
    confidenceScore: score,
    entryZone: { lo: round2(px - 0.5), hi: round2(px + 0.5) },
    entryPrice: px,
    sl,
    tp,
    harmonic: customConfig.useHarmonic ? scan.best : null,
    reasonsId,
    planId: [
      `Mode ${customConfig.mode} · TP +${safeTp}p (${tp?.toFixed(2) ?? "-"}) · SL -${safeSl}p (${sl?.toFixed(2) ?? "-"})`,
      customConfig.notes.trim() || "Jalankan sesuai checklist pribadi.",
    ],
    details: {
      triggerTf: customConfig.triggerTf,
      tpPoints: safeTp,
      slPoints: safeSl,
      requireH4Align: customConfig.requireH4Align,
      useHarmonic: customConfig.useHarmonic,
    },
  };
}

export function evaluateAllStrategies(
  ctx: StrategyContext
): {
  evaluations: Record<StrategyId, StrategyEvaluation>;
  harmonicScan: ReturnType<typeof scanHarmonicPatterns>;
} {
  const harmonicScan = scanHarmonicPatterns(
    ctx.frames,
    ctx.decisionV3.h4.thesis,
    ctx.decisionV3.h1.warning
  );
  return {
    harmonicScan,
    evaluations: {
      V3_SCALP: evaluateV3Scalp(ctx),
      HARMONIC_SCALP: evaluateHarmonicScalp(ctx, harmonicScan),
      INTRADAY_SWING: evaluateIntradaySwing(ctx),
      CUSTOM: evaluateCustomStrategy(ctx, harmonicScan),
    },
  };
}

export function evaluateStrategy(
  strategyId: StrategyId,
  ctx: StrategyContext
): StrategyEvaluation {
  const all = evaluateAllStrategies(ctx);
  return all.evaluations[strategyId];
}

export function analyzeOpenPosition(
  position: OpenPosition,
  currentPrice: number | null,
  decisionV3: DecisionResult,
  marketMap: MarketMapResult,
  harmonic?: HarmonicPatternResult | null
): OpenPositionAnalysis {
  if (currentPrice === null || !Number.isFinite(currentPrice)) {
    return {
      currentPrice: null,
      floatingPoints: 0,
      floatingUsd: 0,
      distanceToSlPoints: null,
      distanceToTpPoints: null,
      recommendation: "HOLD",
      reasons: ["Menunggu harga live untuk analisis posisi."],
    };
  }

  const dir = position.side === "BUY" ? 1 : -1;
  const floatingPoints = Math.round(
    priceToPoints((currentPrice - position.entryPrice) * dir)
  );
  // 1 point ($0.01 move on XAUUSD) = $1 on 1.0 lot = $0.01 on 0.01 lot -> lots * points
  const floatingUsd = round2(floatingPoints * position.lots);

  const distanceToSlPoints =
    position.slPrice !== null
      ? Math.round(priceToPoints((currentPrice - position.slPrice) * dir))
      : null;

  const distanceToTpPoints =
    position.tpPrice !== null
      ? Math.round(priceToPoints((position.tpPrice - currentPrice) * dir))
      : null;

  const reasons: string[] = [];
  let recommendation: PositionRecommendation = "HOLD";

  const opposesH4 =
    (position.side === "BUY" && decisionV3.h4.thesis === "BEAR") ||
    (position.side === "SELL" && decisionV3.h4.thesis === "BULL");
  const harmonicOpposes = Boolean(
    harmonic?.detected && harmonic.direction && harmonic.direction !== position.side
  );
  const reversalDanger =
    decisionV3.h1.fighting ||
    marketMap.character.character === "REVERSAL_RISK" ||
    opposesH4 ||
    harmonicOpposes;

  if (floatingPoints >= 150) {
    recommendation = "TAKE PARTIAL";
    reasons.push(
      `Floating +${floatingPoints} poin sudah melewati target TP Pencopet (+150p) — amankan profit / partial.`
    );
  } else if (reversalDanger) {
    recommendation = "WASPADA REVERSAL";
    if (decisionV3.h1.fighting) reasons.push("H1 early warning melawan thesis H4.");
    if (opposesH4) reasons.push(`Posisi ${position.side} berlawanan dengan H4 (${decisionV3.h4.thesis}).`);
    if (harmonicOpposes && harmonic?.patternName) {
      reasons.push(`Terdeteksi ${harmonic.patternName} berlawanan arah.`);
    }
    if (marketMap.character.character === "REVERSAL_RISK") {
      reasons.push("Market Character sedang REVERSAL_RISK.");
    }
  } else if (floatingPoints >= 80) {
    const slNotAtBep =
      position.slPrice === null ||
      (position.side === "BUY"
        ? position.slPrice < position.entryPrice
        : position.slPrice > position.entryPrice);
    if (slNotAtBep) {
      recommendation = "AMANKAN SL KE BEP";
      reasons.push(
        `Floating +${floatingPoints} poin — geser SL minimal ke entry (${position.entryPrice.toFixed(2)}) untuk bebas risiko.`
      );
    } else {
      recommendation = "HOLD";
      reasons.push(`SL sudah aman & floating +${floatingPoints} poin.`);
    }
  } else {
    recommendation = "HOLD";
    reasons.push(
      `Thesis H4 (${decisionV3.h4.thesis}) & H1 (${decisionV3.h1.warning}) masih mendukung plan — jangan panik.`
    );
  }

  return {
    currentPrice,
    floatingPoints,
    floatingUsd,
    distanceToSlPoints,
    distanceToTpPoints,
    recommendation,
    reasons,
  };
}

export function buildLiveReportMarkdown(params: {
  sourceMode: LiveSourceMode;
  sourceLabel: string;
  lastUpdatedWib: string;
  price: number | null;
  activeStrategyId: StrategyId;
  evaluations: Record<StrategyId, StrategyEvaluation>;
  harmonicBest: HarmonicPatternResult;
  marketMap: MarketMapResult;
  lifecycle: LifecycleState;
  openPosition: OpenPosition | null;
  openPositionAnalysis: OpenPositionAnalysis | null;
  chatMessages: ChatMessage[];
}): string {
  const lastAssistant = [...params.chatMessages]
    .reverse()
    .find((m) => m.role === "assistant");

  const stratLines = (Object.values(params.evaluations) as StrategyEvaluation[]).map(
    (s) =>
      `- **${s.strategyId}** (${s.strategyLabel}): \`${s.action}\` (${s.labelActionId}) | Bias: ${s.bias} | Score: ${s.confidenceScore}/100 | Entry: ${s.entryPrice?.toFixed(2) ?? "-"} | SL: ${s.sl?.toFixed(2) ?? "-"} | TP: ${s.tp?.toFixed(2) ?? "-"}`
  );

  const posBlock = params.openPosition
    ? [
        `- Side: **${params.openPosition.side}** (${params.openPosition.lots} lot) @ ${params.openPosition.entryPrice.toFixed(2)}`,
        `- SL: ${params.openPosition.slPrice?.toFixed(2) ?? "-"} | TP: ${params.openPosition.tpPrice?.toFixed(2) ?? "-"}`,
        `- Floating: **${(params.openPositionAnalysis?.floatingPoints ?? 0) >= 0 ? "+" : ""}${params.openPositionAnalysis?.floatingPoints ?? 0} poin** ($${params.openPositionAnalysis?.floatingUsd.toFixed(2) ?? "0.00"})`,
        `- Rekomendasi: **${params.openPositionAnalysis?.recommendation ?? "HOLD"}**`,
      ].join("\n")
    : "- Tidak ada open position.";

  return [
    `# XAUUSD Live Report (for Bro AG)`,
    `- **Timestamp WIB**: ${params.lastUpdatedWib || formatWib(Math.floor(Date.now() / 1000))}`,
    `- **Data Source**: [${params.sourceMode}] ${params.sourceLabel}`,
    `- **Harga Live**: ${params.price !== null ? `$${params.price.toFixed(2)}` : "-"}`,
    `- **Strategi Aktif**: \`${params.activeStrategyId}\``,
    "",
    `## 1. Evaluasi Multi-Strategi`,
    ...stratLines,
    "",
    `## 2. Harmonic Scanner`,
    params.harmonicBest.detected
      ? `- **${params.harmonicBest.patternName}** (${params.harmonicBest.timeframe}) | PRZ: ${params.harmonicBest.przLo?.toFixed(2)}–${params.harmonicBest.przHi?.toFixed(2)} | Score: ${params.harmonicBest.confluenceScore ?? 0}/100 | H4 Aligned: ${params.harmonicBest.h4Aligned ? "YA" : "TIDAK"}`
      : `- ${params.harmonicBest.reason}`,
    "",
    `## 3. Market Map & Lifecycle`,
    `- Character: ${params.marketMap.character.label} (Aggr ${params.marketMap.character.aggression}/5, ATR ${params.marketMap.character.atr.regime})`,
    `- Fib 38.2–61.8: ${params.marketMap.fibonacci.ok ? `${params.marketMap.fibonacci.areaLo}–${params.marketMap.fibonacci.areaHi}` : "N/A"}`,
    `- Nearest S/R: S=${params.marketMap.snr.nearestSupport?.price.toFixed(2) ?? "-"} | R=${params.marketMap.snr.nearestResistance?.price.toFixed(2) ?? "-"}`,
    `- Lifecycle: ${params.lifecycle.opensToday}/6 opens · ${params.lifecycle.postState}`,
    "",
    `## 4. Open Position`,
    posBlock,
    "",
    `## 5. Kesimpulan Terakhir Bro GS (In-App AI)`,
    lastAssistant ? lastAssistant.text : "_Belum ada diskusi Bro GS pada sesi ini._",
  ].join("\n");
}
