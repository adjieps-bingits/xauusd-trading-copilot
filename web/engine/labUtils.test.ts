import test from "node:test";
import assert from "node:assert/strict";
import {
  clampCursorIdx,
  computeLabBounds,
  findNearestBarIndexForWib,
  parseWibDateTimeInput,
  sliceLabWindow,
  stepCursorBySeconds,
  toWibDateTimeInput,
} from "./labUtils";
import type { Bar } from "./types";

function makeBars(count: number, startUtcIso = "2026-01-15T00:00:00Z"): Bar[] {
  const startSec = Math.floor(Date.parse(startUtcIso) / 1000);
  const out: Bar[] = [];
  for (let i = 0; i < count; i++) {
    out.push({
      time: startSec + i * 300,
      open: 2700 + i * 0.1,
      high: 2701 + i * 0.1,
      low: 2699 + i * 0.1,
      close: 2700.5 + i * 0.1,
      volume: 100,
    });
  }
  return out;
}

test("computeLabBounds handles large 10,000+ bar datasets and clamps cursor", () => {
  const bounds = computeLabBounds(12000, 24);
  assert.equal(bounds.minIdx, 350);
  assert.equal(bounds.maxIdx, 12000 - 24 - 1);
  assert.equal(clampCursorIdx(50000, bounds.minIdx, bounds.maxIdx), bounds.maxIdx);
  assert.equal(clampCursorIdx(10, bounds.minIdx, bounds.maxIdx), bounds.minIdx);
});

test("WIB datetime conversion and binary search jump locate exact bar", () => {
  const bars = makeBars(1000); // 00:00 UTC = 07:00 WIB
  const { minIdx, maxIdx } = computeLabBounds(bars.length, 24);
  const targetBar = bars[400];
  const wibStr = toWibDateTimeInput(targetBar.time);
  const parsedBack = parseWibDateTimeInput(wibStr);
  assert.equal(parsedBack, targetBar.time);

  const foundIdx = findNearestBarIndexForWib(bars, wibStr, minIdx, maxIdx);
  assert.equal(foundIdx, 400);
});

test("stepCursorBySeconds advances by 1 hour (12 M5 bars) cleanly", () => {
  const bars = makeBars(1000);
  const { minIdx, maxIdx } = computeLabBounds(bars.length, 24);
  const next = stepCursorBySeconds(bars, 300, 3600, minIdx, maxIdx);
  assert.equal(next, 312);
});

test("sliceLabWindow strictly enforces no-peek separation between asOf and future", () => {
  const bars = makeBars(500);
  const { asOfBars, futureBars } = sliceLabWindow(bars, 300, 24);
  assert.equal(asOfBars.length, 301);
  assert.equal(futureBars.length, 24);
  assert.ok(asOfBars[asOfBars.length - 1].time < futureBars[0].time);
});
