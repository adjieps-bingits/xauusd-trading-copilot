import type {
  Bar,
  BehaviorResult,
  H1Result,
  H4Result,
  H4Thesis,
  M15Result,
  TpieState,
  TraderProfile,
} from "./types";

export const DEFAULT_TRADER_PROFILE: TraderProfile = {
  style: "momentum_scalper",
  favoriteTf: "M5-M15",
  instrument: "XAUUSD",
  weakness: [
    "overconfidence_after_win",
    "remove_SL",
    "add_without_confirmation",
  ],
  strength: ["catch_big_momentum"],
  notes: "Phase 3 Trader Memory — Jan-29 patch: after big win default PROTECT→WAIT.",
};

function emaSeries(values: number[], span: number): number[] {
  if (values.length === 0) return [];
  const alpha = 2 / (span + 1);
  const out: number[] = [values[0]];
  for (let i = 1; i < values.length; i++) {
    out.push(alpha * values[i] + (1 - alpha) * out[i - 1]);
  }
  return out;
}

export function evaluateH4(h4?: Bar[]): H4Result {
  if (!h4 || h4.length < 25) {
    return {
      thesis: "UNCLEAR",
      reason: "insufficient H4 bars",
      close: null,
      ema20: null,
      permission: false,
      flipHint: false,
    };
  }
  const closes = h4.map((b) => b.close);
  const ema20 = emaSeries(closes, 20);
  const lastC = closes[closes.length - 1];
  const lastE = ema20[ema20.length - 1];
  const prevC = closes[closes.length - 2];
  const prevE = ema20[ema20.length - 2];

  let thesis: H4Thesis = "UNCLEAR";
  let reason = "H4 close ≈ EMA20";
  if (lastC > lastE) {
    thesis = "BULL";
    reason = `H4 close ${lastC.toFixed(2)} > EMA20 ${lastE.toFixed(2)}`;
  } else if (lastC < lastE) {
    thesis = "BEAR";
    reason = `H4 close ${lastC.toFixed(2)} < EMA20 ${lastE.toFixed(2)}`;
  }

  const flipHint = (prevC - prevE) * (lastC - lastE) < 0;
  return {
    thesis,
    reason,
    close: lastC,
    ema20: lastE,
    permission: thesis === "BULL" || thesis === "BEAR",
    flipHint,
  };
}

export function evaluateH1(h1: Bar[] | undefined, h4Thesis: H4Thesis): H1Result {
  if (!h1 || h1.length < 5) {
    return {
      warning: "UNKNOWN",
      agree: false,
      fighting: false,
      reason: "insufficient H1 bars",
      signedSum3: null,
    };
  }

  const slice14 = h1.slice(-14);
  const meanRange =
    slice14.reduce((acc, b) => acc + (b.high - b.low), 0) / slice14.length;
  const atr = meanRange > 0 ? meanRange : 1.0;

  const last3 = h1.slice(-3);
  const s3 = last3.reduce((acc, b) => acc + (b.close - b.open) / atr, 0);
  const lastBar = h1[h1.length - 1];
  const lastBull = lastBar.close > lastBar.open;

  let agree = false;
  let fighting = false;
  if (h4Thesis === "BULL") {
    agree = s3 > 0 || lastBull;
    fighting = s3 < -0.5;
  } else if (h4Thesis === "BEAR") {
    agree = s3 < 0 || !lastBull;
    fighting = s3 > 0.5;
  }

  let warning: H1Result["warning"];
  let reason: string;
  if (fighting) {
    warning = "CAUTION";
    reason = `H1 fighting H4 thesis (signed_sum3=${s3.toFixed(2)})`;
  } else if (agree) {
    warning = "OK";
    reason = `H1 agrees with H4 (signed_sum3=${s3.toFixed(2)})`;
  } else {
    warning = "SOFT";
    reason = `H1 soft / mixed (signed_sum3=${s3.toFixed(2)})`;
  }

  return {
    warning,
    agree,
    fighting,
    reason,
    signedSum3: s3,
  };
}

function median(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 !== 0
    ? sorted[mid]
    : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function evaluateM15(
  m15: Bar[] | undefined,
  h4Thesis: H4Thesis
): M15Result {
  if (!m15 || m15.length < 20) {
    return {
      location: "UNKNOWN",
      reason: "insufficient M15 bars",
      chase: false,
      pullbackArea: false,
      loc01: null,
    };
  }

  const win = m15.slice(-20);
  const hi = Math.max(...win.map((b) => b.high));
  const lo = Math.min(...win.map((b) => b.low));
  const lastBar = win[win.length - 1];
  const span = Math.max(hi - lo, 1e-9);
  const loc = (lastBar.close - lo) / span;

  const lastRange = lastBar.high - lastBar.low;
  const medRange = median(win.map((b) => b.high - b.low));
  const big = medRange > 0 ? lastRange > 1.8 * medRange : false;

  let pullback = false;
  let chase = false;
  const n = win.length;
  if (h4Thesis === "BULL") {
    const recentBear = [2, 3, 4].some(
      (k) => win[n - k].close < win[n - k].open
    );
    pullback = recentBear && loc < 0.65;
    chase = big && loc > 0.85;
  } else if (h4Thesis === "BEAR") {
    const recentBull = [2, 3, 4].some(
      (k) => win[n - k].close > win[n - k].open
    );
    pullback = recentBull && loc > 0.35;
    chase = big && loc < 0.15;
  } else {
    chase = big;
  }

  let location: M15Result["location"];
  let reason: string;
  if (chase) {
    location = "CHASE";
    reason = `Extended impulse near extreme (loc=${loc.toFixed(2)}) — do not FOMO`;
  } else if (pullback) {
    location = "PULLBACK_AREA";
    reason = `Pullback/reclaim zone candidate (loc=${loc.toFixed(2)})`;
  } else if (loc >= 0.35 && loc <= 0.65) {
    location = "MID_RANGE";
    reason = `Price mid-range (loc=${loc.toFixed(2)}) — WAIT for area`;
  } else {
    location = "EXTENDED";
    reason = `Extended in window (loc=${loc.toFixed(2)})`;
  }

  return {
    location,
    reason,
    chase,
    pullbackArea: pullback,
    loc01: loc,
  };
}

export function evaluateBehavior(
  sessionPnlPct: number | null,
  bigWinFlag: boolean,
  profile: TraderProfile = DEFAULT_TRADER_PROFILE
): BehaviorResult {
  const weaknesses = new Set(profile.weakness || []);
  const alerts: string[] = [];
  let forceProtectWait = false;

  if (sessionPnlPct !== null && sessionPnlPct >= 50.0) {
    forceProtectWait = true;
    alerts.push(
      `Large session gain ~${sessionPnlPct.toFixed(0)}% — default PROTECT → WAIT (no ADD).`
    );
  }
  if (bigWinFlag) {
    forceProtectWait = true;
    alerts.push("Big-win flag ON — Jan-29 patch: do not ADD.");
  }
  if (weaknesses.has("overconfidence_after_win") && forceProtectWait) {
    alerts.push("Profile weakness: overconfidence_after_win — enforce WAIT.");
  }
  if (alerts.length === 0) {
    alerts.push("No behavior alert.");
  }

  return {
    forceProtectWait,
    alerts,
    sessionPnlPct,
    bigWinFlag,
  };
}

export function decideState(
  h4: H4Result,
  h1: H1Result,
  m15: M15Result,
  behavior: BehaviorResult,
  hasOpenPosition = false
): { state: TpieState; action: string; reasons: string[]; blocksAdd: boolean } {
  const thesis = h4.thesis;
  const warn = h1.warning;
  const loc = m15.location;
  const reasons: string[] = [];
  let state: TpieState = "WAIT";
  let action = "WAIT — checklist incomplete";

  if (thesis === "UNCLEAR") {
    state = "WAIT";
    action = "NO NEW RISK — H4 thesis unclear";
    reasons.push(h4.reason);
  } else if (h4.flipHint && hasOpenPosition) {
    state = "EXIT";
    action = "H4 flip hint — last confirmation to flatten / manage SL";
    reasons.push("h4_flip_hint");
  } else if (behavior.forceProtectWait) {
    state = hasOpenPosition ? "PROTECT" : "WAIT";
    action = "PROTECT → WAIT (post big win / behavior engine)";
    reasons.push(...behavior.alerts);
  } else if (warn === "CAUTION" || h1.fighting) {
    state = hasOpenPosition ? "PROTECT" : "WAIT";
    action = "STOP ADD — H1 early warning vs H4";
    reasons.push(h1.reason);
  } else if (loc === "CHASE") {
    state = "WAIT";
    action = "WAIT — chase/FOMO zone; do not enter";
    reasons.push(m15.reason);
  } else if (loc === "MID_RANGE") {
    state = hasOpenPosition ? "HOLD" : "WAIT";
    action = hasOpenPosition
      ? "HOLD — no ADD mid-range"
      : "WAIT for cleaner M15 area";
    reasons.push(m15.reason);
  } else if (
    (thesis === "BULL" || thesis === "BEAR") &&
    (warn === "OK" || warn === "SOFT") &&
    loc === "PULLBACK_AREA" &&
    !behavior.forceProtectWait
  ) {
    if (warn === "SOFT") {
      state = hasOpenPosition ? "HOLD" : "WAIT";
      action = "HOLD/WAIT — pullback but H1 soft; no aggressive ADD";
    } else {
      state = "ADD";
      action = "LOOK FOR entry in area (permission only — not auto BUY)";
    }
    reasons.push(h4.reason, h1.reason, m15.reason);
  } else if ((thesis === "BULL" || thesis === "BEAR") && warn === "OK") {
    state = hasOpenPosition ? "HOLD" : "WAIT";
    action = "Thesis OK but wait pullback area — Permission ≠ entry";
    reasons.push("need_pullback_area");
  } else {
    reasons.push("default_wait");
  }

  return {
    state,
    action,
    reasons: reasons.filter(Boolean),
    blocksAdd:
      state === "WAIT" ||
      state === "PROTECT" ||
      state === "EXIT" ||
      warn === "CAUTION",
  };
}
