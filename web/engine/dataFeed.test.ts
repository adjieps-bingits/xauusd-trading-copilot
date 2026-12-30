import test from "node:test";
import assert from "node:assert/strict";
import {
  buildFramesFromM5,
  generateSampleFrames,
  parseAndValidateOhlcv,
  parseOhlcvCsv,
} from "./dataFeed";
import { computeDecision } from "./decisionV3";

function makeMt5Tsv(rows: number, stepMin: number, startIso = "2026-01-01T00:00:00Z"): string {
  const startMs = Date.parse(startIso);
  const lines = ["<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"];
  let price = 2650.0;
  for (let i = 0; i < rows; i++) {
    const d = new Date(startMs + i * stepMin * 60_000);
    const yyyy = d.getUTCFullYear();
    const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
    const dd = String(d.getUTCDate()).padStart(2, "0");
    const hh = String(d.getUTCHours()).padStart(2, "0");
    const mi = String(d.getUTCMinutes()).padStart(2, "0");
    const ss = String(d.getUTCSeconds()).padStart(2, "0");
    const open = price.toFixed(2);
    const high = (price + 1.2).toFixed(2);
    const low = (price - 0.8).toFixed(2);
    const close = (price + 0.3).toFixed(2);
    lines.push(`${yyyy}.${mm}.${dd}\t${hh}:${mi}:${ss}\t${open}\t${high}\t${low}\t${close}\t120\t0\t15`);
    price += 0.25;
  }
  return lines.join("\n");
}

function makeStandardCsv(rows: number, stepMin: number): string {
  const startMs = Date.parse("2026-01-10T00:00:00Z");
  const lines = ["datetime,open,high,low,close,volume"];
  let price = 2700.0;
  for (let i = 0; i < rows; i++) {
    const d = new Date(startMs + i * stepMin * 60_000);
    const iso = d.toISOString().slice(0, 19).replace("T", " ");
    lines.push(`${iso},${price.toFixed(2)},${(price + 1.5).toFixed(2)},${(price - 1.0).toFixed(2)},${(price + 0.4).toFixed(2)},95`);
    price += 0.2;
  }
  return lines.join("\n");
}

test("parses MT5 TSV M5 export, detects M5, and flags H4 < 25 warning", () => {
  // 200 M5 bars = 1000 min (~16.6 hours -> ~5 H4 bars < 25)
  const tsv = makeMt5Tsv(200, 5);
  const report = parseAndValidateOhlcv(tsv);

  assert.equal(report.detectedTf, "M5");
  assert.equal(report.validCount, 200);
  assert.equal(report.frames.M5?.length, 200);
  assert.ok((report.frames.M15?.length ?? 0) > 60);
  assert.ok((report.frames.H1?.length ?? 0) >= 16);
  assert.ok(report.h4Count < 25);
  assert.equal(report.h4Warning, true);
  assert.ok(report.startWib.endsWith("WIB"));
  assert.ok(report.endWib.endsWith("WIB"));
  assert.ok(report.warnings.some((w) => w.includes("25")));
});

test("auto-detects M1 input and resamples to M5/M15/H1/H4 cleanly", () => {
  // 600 M1 bars = 10 hours -> 120 M5 bars, 40 M15 bars, 10 H1 bars
  const csv = makeStandardCsv(600, 1);
  const report = parseAndValidateOhlcv(csv);

  assert.equal(report.detectedTf, "M1");
  assert.equal(report.validCount, 600);
  assert.equal(report.frames.M5?.length, 120);
  assert.equal(report.frames.M15?.length, 40);
  assert.equal(report.frames.H1?.length, 10);
});

test("auto-detects M15 input, resamples to M15/H1/H4, and satisfies H4 >= 25 when sufficient bars", () => {
  // 500 M15 bars = 125 hours (~32 H4 bars >= 25)
  const csv = makeStandardCsv(500, 15);
  const report = parseAndValidateOhlcv(csv);

  assert.equal(report.detectedTf, "M15");
  assert.equal(report.frames.M5, undefined);
  assert.equal(report.frames.M15?.length, 500);
  assert.ok(report.h4Count >= 25);
  assert.equal(report.h4Warning, false);
});

test("deduplicates duplicate timestamps and preserves strict ascending order", () => {
  const base = makeStandardCsv(40, 5).split("\n");
  // Inject a duplicate timestamp row and BOM
  const dup = "\uFEFF" + [base[0], base[1], base[2], base[2], ...base.slice(3)].join("\n");
  const report = parseAndValidateOhlcv(dup);

  assert.equal(report.duplicateCount, 1);
  assert.equal(report.validCount, 40);
  for (let i = 1; i < report.rawBars.length; i++) {
    assert.ok(report.rawBars[i].time > report.rawBars[i - 1].time);
  }
  assert.equal(parseOhlcvCsv(dup).length, 40);
});

test("Single Brain: computeDecision produces identical result on parsed frames vs buildFramesFromM5", () => {
  const tsv = makeMt5Tsv(4000, 5);
  const report = parseAndValidateOhlcv(tsv);
  const directFrames = buildFramesFromM5(parseOhlcvCsv(tsv));

  const d1 = computeDecision(report.frames, {}, false, "scalp");
  const d2 = computeDecision(directFrames, {}, false, "scalp");
  assert.deepEqual(d1, d2);
  assert.equal(d1.h4.thesis, "BULL");

  const sample = generateSampleFrames();
  const dSample = computeDecision(sample, {}, false, "scalp");
  assert.equal(dSample.h4.thesis, "BULL");
  assert.ok(dSample.setupScore >= 0 && dSample.setupScore <= 100);
});
