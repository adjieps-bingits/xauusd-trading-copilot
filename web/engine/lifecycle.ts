import type { LifecycleState } from "./types";

export const COOLDOWN_NORMAL_MIN = 45;
export const COOLDOWN_STRONG_MIN = 15;
export const COOLDOWN_AFTER_SL_MIN = 15;
export const DAILY_OPEN_CAP = 6;
export const ZONE_RELEASE_BUFFER = 0.5;
export const WIN_STREAK_WARN = 3;

export function wibDayString(date = new Date()): string {
  return date.toLocaleDateString("sv-SE", { timeZone: "Asia/Jakarta" });
}

export function createInitialLifecycle(): LifecycleState {
  return {
    day: wibDayString(),
    opensToday: 0,
    cooldownUntil: null,
    lastCloseReason: null,
    lastClosedOpportunityId: null,
    lastClosedZoneLo: null,
    lastClosedZoneHi: null,
    winStreak: 0,
    lossStreak: 0,
    postState: "FLAT_READY",
  };
}

export function rollLifecycleDay(state: LifecycleState): LifecycleState {
  const today = wibDayString();
  if (state.day !== today) {
    return {
      ...state,
      day: today,
      opensToday: 0,
    };
  }
  return state;
}

function roundHalf(x: number): number {
  return Math.round(x * 2) / 2;
}

export function buildOpportunityId(
  side: "BUY" | "SELL",
  zoneLo: number | null,
  zoneHi: number | null,
  day?: string
): string {
  const d = day || wibDayString();
  if (zoneLo === null || zoneHi === null) return `${d}|${side}|NOZONE`;
  const [lo, hi] = [roundHalf(zoneLo), roundHalf(zoneHi)].sort((a, b) => a - b);
  return `${d}|${side}|${lo.toFixed(1)}-${hi.toFixed(1)}`;
}

export function canOpenTrade(
  rawState: LifecycleState,
  oppId: string,
  price: number | null
): { allowed: boolean; reason: string; cooldownRemainingMin: number } {
  const state = rollLifecycleDay(rawState);
  const now = Date.now();

  if (state.opensToday >= DAILY_OPEN_CAP) {
    return {
      allowed: false,
      reason: `Daily cap tercapai (${state.opensToday}/${DAILY_OPEN_CAP} open hari ini).`,
      cooldownRemainingMin: 0,
    };
  }

  if (state.cooldownUntil) {
    const until = Date.parse(state.cooldownUntil);
    if (!Number.isNaN(until) && until > now) {
      const rem = Math.ceil((until - now) / 60000);
      return {
        allowed: false,
        reason: `Lifecycle cooldown aktif (${rem} menit lagi, reason: ${state.lastCloseReason || "COOLDOWN"}).`,
        cooldownRemainingMin: rem,
      };
    }
  }

  if (
    state.lastClosedOpportunityId &&
    state.lastClosedOpportunityId === oppId &&
    price !== null &&
    state.lastClosedZoneLo !== null &&
    state.lastClosedZoneHi !== null
  ) {
    const inZone =
      price >= state.lastClosedZoneLo - ZONE_RELEASE_BUFFER &&
      price <= state.lastClosedZoneHi + ZONE_RELEASE_BUFFER;
    if (inZone) {
      return {
        allowed: false,
        reason: `Zone lock aktif untuk ${oppId} — harga belum keluar ±$${ZONE_RELEASE_BUFFER.toFixed(2)} dari zona TP terakhir.`,
        cooldownRemainingMin: 0,
      };
    }
  }

  return { allowed: true, reason: "Lifecycle siap.", cooldownRemainingMin: 0 };
}

export function recordTradeOpen(rawState: LifecycleState): LifecycleState {
  const state = rollLifecycleDay(rawState);
  return {
    ...state,
    opensToday: state.opensToday + 1,
    postState: "IN_POSITION",
  };
}

export function recordTradeClose(
  rawState: LifecycleState,
  params: {
    reason: string;
    pnlUsd: number;
    oppId: string;
    zoneLo: number | null;
    zoneHi: number | null;
    strongTrend: boolean;
  }
): LifecycleState {
  const state = rollLifecycleDay(rawState);
  const isWin = params.pnlUsd >= 0;
  const cdMin =
    params.reason === "SL"
      ? COOLDOWN_AFTER_SL_MIN
      : params.strongTrend
        ? COOLDOWN_STRONG_MIN
        : COOLDOWN_NORMAL_MIN;
  const until = new Date(Date.now() + cdMin * 60000).toISOString();

  return {
    ...state,
    cooldownUntil: until,
    lastCloseReason: params.reason,
    lastClosedOpportunityId: params.oppId,
    lastClosedZoneLo: params.zoneLo,
    lastClosedZoneHi: params.zoneHi,
    winStreak: isWin ? state.winStreak + 1 : 0,
    lossStreak: isWin ? 0 : state.lossStreak + 1,
    postState: isWin ? "POST_TP_COOLDOWN" : "POST_SL_COOLDOWN",
  };
}
