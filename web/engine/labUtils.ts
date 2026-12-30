import type { Bar } from "./types";

export const DEFAULT_REVEAL_BARS = 24;

export function computeLabBounds(
  totalBars: number,
  revealBars = DEFAULT_REVEAL_BARS
): { minIdx: number; maxIdx: number } {
  if (totalBars <= 0) return { minIdx: 0, maxIdx: 0 };
  const maxIdx = Math.max(0, totalBars - revealBars - 1);
  const candidateMin = Math.min(350, Math.max(30, Math.floor(totalBars * 0.25)));
  const minIdx = Math.min(maxIdx, candidateMin);
  return { minIdx, maxIdx };
}

export function clampCursorIdx(
  idx: number,
  minIdx: number,
  maxIdx: number
): number {
  if (!Number.isFinite(idx)) return minIdx;
  return Math.max(minIdx, Math.min(maxIdx, Math.round(idx)));
}

/**
 * Formats UTC unix seconds as "YYYY-MM-DDTHH:mm" in Asia/Jakarta (WIB, UTC+7)
 * suitable for <input type="datetime-local">.
 */
export function toWibDateTimeInput(unixSec: number): string {
  if (!Number.isFinite(unixSec)) return "";
  const wibMs = (unixSec + 7 * 3600) * 1000;
  const d = new Date(wibMs);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}

/**
 * Parses a "YYYY-MM-DDTHH:mm" string interpreted in WIB (UTC+7)
 * into UTC unix seconds. Returns null if invalid.
 */
export function parseWibDateTimeInput(value: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value.trim());
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]) - 1;
  const day = Number(m[3]);
  const hour = Number(m[4]);
  const min = Number(m[5]);
  const wibMs = Date.UTC(year, month, day, hour, min, 0);
  if (!Number.isFinite(wibMs)) return null;
  return Math.floor(wibMs / 1000) - 7 * 3600;
}

/**
 * O(log N) binary search to find the nearest bar index inside [minIdx, maxIdx]
 * matching the requested WIB datetime string.
 */
export function findNearestBarIndexForWib(
  bars: Bar[],
  wibDateTimeLocal: string,
  minIdx: number,
  maxIdx: number
): number | null {
  if (bars.length === 0) return null;
  const targetUtcSec = parseWibDateTimeInput(wibDateTimeLocal);
  if (targetUtcSec === null) return null;

  const loBound = clampCursorIdx(minIdx, 0, bars.length - 1);
  const hiBound = clampCursorIdx(maxIdx, loBound, bars.length - 1);

  let lo = loBound;
  let hi = hiBound;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (bars[mid].time < targetUtcSec) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }

  if (lo > loBound) {
    const prevDiff = Math.abs(bars[lo - 1].time - targetUtcSec);
    const curDiff = Math.abs(bars[lo].time - targetUtcSec);
    if (prevDiff < curDiff) return lo - 1;
  }
  return lo;
}

/**
 * Steps cursor index by a target delta in seconds (e.g. +3600 for +1 hour),
 * clamped within [minIdx, maxIdx].
 */
export function stepCursorBySeconds(
  bars: Bar[],
  currentIdx: number,
  deltaSec: number,
  minIdx: number,
  maxIdx: number
): number {
  if (bars.length === 0) return 0;
  const safeCur = clampCursorIdx(currentIdx, minIdx, maxIdx);
  const targetTime = bars[safeCur].time + deltaSec;

  let lo = minIdx;
  let hi = maxIdx;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (bars[mid].time < targetTime) lo = mid + 1;
    else hi = mid;
  }
  if (lo > minIdx) {
    const prevDiff = Math.abs(bars[lo - 1].time - targetTime);
    const curDiff = Math.abs(bars[lo].time - targetTime);
    if (prevDiff < curDiff) return lo - 1;
  }
  return lo;
}

/**
 * Strict No-Peek slice helper: future bars never overlap asOfBars.
 */
export function sliceLabWindow(
  bars: Bar[],
  cursorIdx: number,
  revealBars = DEFAULT_REVEAL_BARS
): { asOfBars: Bar[]; futureBars: Bar[] } {
  if (bars.length === 0) return { asOfBars: [], futureBars: [] };
  const safeIdx = clampCursorIdx(cursorIdx, 0, bars.length - 1);
  return {
    asOfBars: bars.slice(0, safeIdx + 1),
    futureBars: bars.slice(safeIdx + 1, safeIdx + 1 + revealBars),
  };
}
