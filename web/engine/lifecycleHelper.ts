import type { MarketMapResult } from "./types";

export function isStrongTrendHelper(map: MarketMapResult): boolean {
  const ch = map.character.character;
  const aggr = map.character.aggression;
  const regime = map.character.atr.regime;
  if (ch !== "TRENDING_BULL" && ch !== "TRENDING_BEAR") return false;
  if (aggr < 4) return false;
  if (regime !== "HIGH" && regime !== "UNKNOWN") return false;
  return true;
}
