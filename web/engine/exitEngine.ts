import type { ExitEvaluation, ExitPersonality } from "./types";

export const POINT_SIZE = 0.01;
export const DEFAULT_SCALP_POINTS = 150;
export const ATTACK_PARTIAL_POINTS = 150;
export const SURVIVAL_BALANCE_MAX = 500.0;

export function pointsToPrice(points: number): number {
  return points * POINT_SIZE;
}

export function priceToPoints(priceDelta: number): number {
  return priceDelta / POINT_SIZE;
}

export function favorablePoints(
  side: "BUY" | "SELL",
  entry: number,
  price: number
): number {
  const dir = side === "BUY" ? 1 : -1;
  return priceToPoints((price - entry) * dir);
}

export function equityPhase(balance: number): "SURVIVAL" | "CUSHION" {
  return balance < SURVIVAL_BALANCE_MAX ? "SURVIVAL" : "CUSHION";
}

export function resolveExitPersonality(
  balance: number,
  character?: string | null,
  aggression?: number | null
): ExitPersonality {
  const phase = equityPhase(balance);
  const aggr = Number(aggression || 1);
  const ch = character || "";
  const attackOk =
    phase === "CUSHION" &&
    aggr >= 4 &&
    (ch === "TRENDING_BULL" || ch === "TRENDING_BEAR");

  if (attackOk) {
    return {
      equityPhase: "ATTACK",
      exitMode: "ATTACK",
      scalpPoints: ATTACK_PARTIAL_POINTS,
      closeFraction: 0.5,
      allowRunnerAfterPartial: true,
      tpPriceDelta: pointsToPrice(ATTACK_PARTIAL_POINTS),
      label: "ATTACK (partial + runner)",
      note: "Cushion + trend kuat — bank 50% @ TP1, sisa runner.",
    };
  }

  return {
    equityPhase: phase,
    exitMode: "SCALP",
    scalpPoints: DEFAULT_SCALP_POINTS,
    closeFraction: 1.0,
    allowRunnerAfterPartial: false,
    tpPriceDelta: pointsToPrice(DEFAULT_SCALP_POINTS),
    label: `${phase} SCALP (pencopet)`,
    note: `TP pencopet ${DEFAULT_SCALP_POINTS} poin (= ${pointsToPrice(DEFAULT_SCALP_POINTS).toFixed(2)} price).`,
  };
}

export function evaluateExit(
  side: "BUY" | "SELL",
  entry: number,
  price: number,
  personality: ExitPersonality,
  partialDone = false
): ExitEvaluation | null {
  const pts = favorablePoints(side, entry, price);
  const need = personality.scalpPoints || DEFAULT_SCALP_POINTS;
  if (pts < need) return null;

  if (
    personality.exitMode === "ATTACK" &&
    personality.allowRunnerAfterPartial
  ) {
    if (!partialDone) {
      return {
        reason: "TP_PARTIAL",
        fraction: 0.5,
        points: pts,
        exitPrice: price,
        message: `ATTACK TP1 hit +${pts.toFixed(0)} poin — close 50%, sisa runner`,
      };
    }
    return null;
  }

  return {
    reason: "TP_SCALP",
    fraction: 1.0,
    points: pts,
    exitPrice: price,
    message: `SCALP TP hit +${pts.toFixed(0)} poin — close 100% (pencopet)`,
  };
}
