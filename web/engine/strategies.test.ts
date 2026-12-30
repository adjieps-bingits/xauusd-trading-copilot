import test from "node:test";
import assert from "node:assert/strict";
import { buildMarketMap } from "./analyst";
import { generateSampleFrames } from "./dataFeed";
import { computeDecision } from "./decisionV3";
import { resolveExitPersonality } from "./exitEngine";
import { createInitialLifecycle } from "./lifecycle";
import {
  analyzeOpenPosition,
  buildLiveReportMarkdown,
  DEFAULT_CUSTOM_STRATEGY,
  detectHarmonicOnBars,
  evaluateAllStrategies,
  type StrategyContext,
} from "./strategies";
import type { Bar, Frames } from "./types";
import { parseYahooChartResult, resampleBarsServer } from "../../server.js";

/**
 * Generates clean alternating OHLC bars connecting anchor pivot points [idx, price].
 * Guarantees local extrema at the anchor points for deterministic harmonic testing.
 */
function buildHarmonicBars(
  anchors: Array<{ barOffset: number; price: number; kind: "LOW" | "HIGH" }>
): Bar[] {
  const total = anchors[anchors.length - 1].barOffset + 1;
  const startSec = Math.floor(Date.parse("2026-02-01T00:00:00Z") / 1000);
  const bars: Bar[] = [];

  for (let a = 0; a < anchors.length - 1; a++) {
    const p0 = anchors[a];
    const p1 = anchors[a + 1];
    const steps = p1.barOffset - p0.barOffset;
    for (let s = 0; s < steps; s++) {
      const idx = p0.barOffset + s;
      const frac = s / steps;
      const mid = p0.price + (p1.price - p0.price) * frac;
      bars.push({
        time: startSec + idx * 900,
        open: Number((mid - 0.1).toFixed(2)),
        high: Number((mid + 0.15).toFixed(2)),
        low: Number((mid - 0.15).toFixed(2)),
        close: Number(mid.toFixed(2)),
        volume: 100,
      });
    }
  }

  // Final anchor bar
  const last = anchors[anchors.length - 1];
  bars.push({
    time: startSec + last.barOffset * 900,
    open: Number((last.price + (last.kind === "LOW" ? 0.3 : -0.3)).toFixed(2)),
    high: Number((last.price + (last.kind === "HIGH" ? 0.0 : 0.4)).toFixed(2)),
    low: Number((last.price - (last.kind === "LOW" ? 0.0 : 0.4)).toFixed(2)),
    close: Number((last.price + (last.kind === "LOW" ? 0.2 : -0.2)).toFixed(2)),
    volume: 120,
  });

  // Emphasize exact high/low at each interior anchor so window(3,3) detects it cleanly
  for (const anc of anchors) {
    const b = bars[anc.barOffset];
    if (!b) continue;
    if (anc.kind === "HIGH") {
      b.high = anc.price;
      b.low = anc.price - 0.4;
      b.close = anc.price - 0.1;
    } else {
      b.low = anc.price;
      b.high = anc.price + 0.4;
      b.close = anc.price + 0.1;
    }
  }

  assert.equal(bars.length, total);
  return bars;
}

test("detectHarmonicOnBars detects a textbook Bullish Gartley XABCD on M15", () => {
  // X=2600 -> A=2700 (+100), B=2638.2 (0.618), C=2676.4 (0.618 AB), D=2621.4 (0.786 XA)
  const bars = buildHarmonicBars([
    { barOffset: 0, price: 2630, kind: "HIGH" },
    { barOffset: 10, price: 2600, kind: "LOW" },     // X
    { barOffset: 24, price: 2700, kind: "HIGH" },    // A
    { barOffset: 36, price: 2638.2, kind: "LOW" },   // B
    { barOffset: 48, price: 2676.4, kind: "HIGH" },  // C
    { barOffset: 60, price: 2621.4, kind: "LOW" },   // D
    { barOffset: 63, price: 2623.0, kind: "HIGH" },  // slight bounce off D
  ]);

  const res = detectHarmonicOnBars(bars, "M15", "BULL", "OK");
  assert.equal(res.detected, true);
  assert.equal(res.patternType, "Gartley");
  assert.equal(res.direction, "BUY");
  assert.ok(res.przLo !== undefined && res.przHi !== undefined);
  assert.ok(res.tp1 !== undefined && res.tp1 > 2623);
  assert.equal(res.h4Aligned, true);
});

test("detectHarmonicOnBars detects a Bearish Bat XABCD on M15", () => {
  // X=2700 -> A=2600 (-100), B=2645 (0.45 XA), C=2618 (0.60 AB), D=2688.6 (0.886 XA)
  const bars = buildHarmonicBars([
    { barOffset: 0, price: 2670, kind: "LOW" },
    { barOffset: 10, price: 2700, kind: "HIGH" },    // X
    { barOffset: 24, price: 2600, kind: "LOW" },     // A
    { barOffset: 36, price: 2645, kind: "HIGH" },    // B
    { barOffset: 48, price: 2618, kind: "LOW" },     // C
    { barOffset: 60, price: 2688.6, kind: "HIGH" },  // D
    { barOffset: 63, price: 2686.5, kind: "LOW" },
  ]);

  const res = detectHarmonicOnBars(bars, "M15", "BEAR", "OK");
  assert.equal(res.detected, true);
  assert.equal(res.patternType, "Bat");
  assert.equal(res.direction, "SELL");
  assert.equal(res.h4Aligned, true);
});

test("evaluateAllStrategies evaluates V3_SCALP, HARMONIC_SCALP, INTRADAY_SWING, and CUSTOM consistently", () => {
  const frames: Frames = generateSampleFrames();
  const decisionV3 = computeDecision(frames, {}, false, "scalp");
  const marketMap = buildMarketMap(frames, "XAUUSD");
  const personality = resolveExitPersonality(
    300,
    marketMap.character.character,
    marketMap.character.aggression
  );

  const ctx: StrategyContext = {
    frames,
    decisionV3,
    marketMap,
    personality,
    customConfig: {
      ...DEFAULT_CUSTOM_STRATEGY,
      name: "Custom Test 300p",
      tpPoints: 300,
      slPoints: 200,
    },
  };

  const { evaluations, harmonicScan } = evaluateAllStrategies(ctx);
  assert.equal(evaluations.V3_SCALP.action, decisionV3.action);
  assert.equal(evaluations.V3_SCALP.confidenceScore, decisionV3.setupScore);
  assert.equal(evaluations.INTRADAY_SWING.mode, "INTRADAY");
  assert.equal(evaluations.CUSTOM.strategyLabel, "Custom: Custom Test 300p");
  assert.ok(harmonicScan.byTf.M15.timeframe === "M15");

  const report = buildLiveReportMarkdown({
    sourceMode: "LIVE",
    sourceLabel: "Yahoo GC=F",
    lastUpdatedWib: "2026-12-23 16:00:00 WIB",
    price: decisionV3.price,
    activeStrategyId: "V3_SCALP",
    evaluations,
    harmonicBest: harmonicScan.best,
    marketMap,
    lifecycle: createInitialLifecycle(),
    openPosition: null,
    openPositionAnalysis: null,
    chatMessages: [],
  });
  assert.ok(report.includes("# XAUUSD Live Report (for Bro AG)"));
  assert.ok(report.includes("V3_SCALP"));
  assert.ok(report.includes("HARMONIC_SCALP"));
  assert.ok(report.includes("INTRADAY_SWING"));
  assert.ok(report.includes("CUSTOM"));
});

test("analyzeOpenPosition returns TAKE PARTIAL at +150p, BEP at +80p, and WASPADA REVERSAL on fighting H1", () => {
  const frames = generateSampleFrames();
  const decisionV3 = computeDecision(frames, {}, true, "scalp");
  const marketMap = buildMarketMap(frames, "XAUUSD");

  const pos = {
    id: "p1",
    side: "BUY" as const,
    entryPrice: 2700,
    slPrice: 2697.5,
    tpPrice: 2702.0,
    lots: 0.02,
    source: "MANUAL" as const,
    openedAtIso: new Date().toISOString(),
  };

  // +160 pts -> TAKE PARTIAL
  const at160 = analyzeOpenPosition(pos, 2701.6, decisionV3, marketMap, null);
  assert.equal(at160.floatingPoints, 160);
  assert.equal(at160.floatingUsd, 3.2);
  assert.equal(at160.recommendation, "TAKE PARTIAL");

  // +95 pts -> AMANKAN SL KE BEP
  const at95 = analyzeOpenPosition(pos, 2700.95, decisionV3, marketMap, null);
  assert.equal(at95.floatingPoints, 95);
  assert.equal(at95.recommendation, "AMANKAN SL KE BEP");

  // Opposing H4 -> WASPADA REVERSAL
  const bearDecision = { ...decisionV3, h4: { ...decisionV3.h4, thesis: "BEAR" as const } };
  const rev = analyzeOpenPosition(pos, 2700.2, bearDecision, marketMap, null);
  assert.equal(rev.recommendation, "WASPADA REVERSAL");
});

test("server.js Yahoo parser & H1->H4 resampler handle nulls and 4h aggregation", () => {
  const baseT = Math.floor(Date.parse("2026-02-01T00:00:00Z") / 1000);
  const fakeYahoo = {
    chart: {
      result: [
        {
          timestamp: [baseT, baseT + 3600, baseT + 7200, baseT + 10800, baseT + 14400],
          indicators: {
            quote: [
              {
                open: [2700, 2702, null, 2705, 2710],
                high: [2703, 2706, null, 2709, 2712],
                low: [2699, 2701, null, 2704, 2708],
                close: [2702, 2705, null, 2708, 2711],
                volume: [10, 20, null, 30, 40],
              },
            ],
          },
        },
      ],
    },
  };

  const h1 = parseYahooChartResult(fakeYahoo);
  assert.equal(h1.length, 4);
  const h4 = resampleBarsServer(h1, 14400);
  assert.equal(h4.length, 2);
  assert.equal(h4[0].open, 2700);
  assert.equal(h4[0].high, 2709);
  assert.equal(h4[0].low, 2699);
  assert.equal(h4[0].close, 2708);
});
