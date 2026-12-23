import {
  decideState,
  DEFAULT_TRADER_PROFILE,
  evaluateBehavior,
  evaluateH1,
  evaluateH4,
  evaluateM15,
} from "./tpie";
import type {
  Bar,
  DecisionAction,
  DecisionResult,
  Frames,
  MemoryContext,
  TriggerResult,
  ZoneInfo,
} from "./types";

function locNearLow(m5: Bar[]): boolean {
  const win = m5.slice(-20);
  const c = win[win.length - 1].close;
  const lo = Math.min(...win.map((b) => b.low));
  const hi = Math.max(...win.map((b) => b.high));
  const span = Math.max(hi - lo, 1e-9);
  return (c - lo) / span <= 0.35;
}

function locNearHigh(m5: Bar[]): boolean {
  const win = m5.slice(-20);
  const c = win[win.length - 1].close;
  const lo = Math.min(...win.map((b) => b.low));
  const hi = Math.max(...win.map((b) => b.high));
  const span = Math.max(hi - lo, 1e-9);
  return (hi - c) / span <= 0.35;
}

function m5Trigger(m5: Bar[] | undefined, side: "BUY" | "SELL"): TriggerResult {
  if (!m5 || m5.length < 5) {
    return { ok: false, reason: "data M5 kurang", near: false };
  }
  const cur = m5[m5.length - 1];
  const prev = m5[m5.length - 2];
  const wickLow = Math.min(cur.open, cur.close) - cur.low;
  const wickHigh = cur.high - Math.max(cur.open, cur.close);
  const rng = Math.max(cur.high - cur.low, 1e-9);

  if (side === "BUY") {
    const reject = cur.close > cur.open && wickLow >= 0.35 * rng;
    const reclaim = cur.close > prev.high && cur.close > cur.open;
    const ok = reject || reclaim;
    return {
      ok,
      near: locNearLow(m5),
      reason: ok
        ? "M5 rejection/reclaim bullish"
        : "M5 belum konfirmasi bullish",
    };
  }

  const reject = cur.close < cur.open && wickHigh >= 0.35 * rng;
  const reclaim = cur.close < prev.low && cur.close < cur.open;
  const ok = reject || reclaim;
  return {
    ok,
    near: locNearHigh(m5),
    reason: ok
      ? "M5 rejection/reclaim bearish"
      : "M5 belum konfirmasi bearish",
  };
}

function computeZone(m15: Bar[] | undefined, side: "BUY" | "SELL"): ZoneInfo {
  if (!m15 || m15.length < 10) {
    return { lo: null, hi: null, invalid: null, price: null };
  }
  const win = m15.slice(-20);
  const lo = Math.min(...win.map((b) => b.low));
  const hi = Math.max(...win.map((b) => b.high));
  const c = win[win.length - 1].close;
  const span = hi - lo;

  if (side === "BUY") {
    return {
      lo,
      hi: lo + 0.25 * span,
      invalid: lo - 0.15 * span,
      price: c,
    };
  }
  return {
    lo: hi - 0.25 * span,
    hi,
    invalid: hi + 0.15 * span,
    price: c,
  };
}

export function computeDecision(
  frames: Frames,
  memory?: Partial<MemoryContext> & {
    sessionPnlPct?: number | null;
    bigWinFlag?: boolean;
  },
  hasOpenPosition = false,
  mode = "scalp"
): DecisionResult {
  const h4 = evaluateH4(frames.H4);
  const h1 = evaluateH1(frames.H1, h4.thesis);
  const m15 = evaluateM15(frames.M15, h4.thesis);
  const m5 = frames.M5;

  const behavior = evaluateBehavior(
    memory?.sessionPnlPct ?? null,
    Boolean(memory?.bigWinFlag),
    memory?.profile || DEFAULT_TRADER_PROFILE
  );
  const forceWait = Boolean(
    memory?.forceProtectWait || behavior.forceProtectWait
  );
  const stateMachine = decideState(h4, h1, m15, behavior, hasOpenPosition);

  const parts = {
    h4: h4.thesis === "BULL" || h4.thesis === "BEAR" ? 25 : 0,
    h1:
      h1.warning === "OK"
        ? 20
        : h1.warning === "SOFT"
          ? 10
          : h1.warning === "CAUTION"
            ? 0
            : 5,
    m15:
      m15.location === "PULLBACK_AREA"
        ? 20
        : m15.location === "MID_RANGE"
          ? 8
          : m15.location === "CHASE"
            ? 0
            : 5,
    m5: 0,
    structure:
      m15.location === "PULLBACK_AREA" || m15.location === "EXTENDED" ? 10 : 5,
    penalty: 0,
  };

  const side: "BUY" | "SELL" | null =
    h4.thesis === "BULL" ? "BUY" : h4.thesis === "BEAR" ? "SELL" : null;
  const trig: TriggerResult = side
    ? m5Trigger(m5, side)
    : { ok: false, near: false, reason: "tidak ada bias H4" };

  parts.m5 = trig.ok ? 20 : trig.near ? 10 : 0;

  let penalty = 0;
  if (m15.chase) penalty += 10;
  if (h1.fighting) penalty += 8;
  parts.penalty = -penalty;

  const rawScore =
    parts.h4 + parts.h1 + parts.m15 + parts.m5 + parts.structure - penalty;
  const score = Math.max(0, Math.min(100, rawScore));

  const zone: ZoneInfo = side
    ? computeZone(frames.M15, side)
    : { lo: null, hi: null, invalid: null, price: null };
  let price = zone.price;
  if (price === null && m5 && m5.length > 0) {
    price = m5[m5.length - 1].close;
  }

  let action: DecisionAction = "WAIT";
  let bias: DecisionResult["bias"] = "NETRAL";
  const reasonsId: string[] = [];

  if (h4.thesis === "UNCLEAR") {
    action = "NO_TRADE";
    bias = "NETRAL";
    reasonsId.push("H4 tidak jelas — jangan cari arah paksa.");
  } else if (forceWait) {
    action = hasOpenPosition ? "HOLD" : "WAIT";
    bias = h4.thesis === "BULL" ? "BULLISH" : "BEARISH";
    reasonsId.push(
      "Peringatan Memory / profit besar — jangan ADD. Mode bertahan."
    );
  } else if (h1.fighting || m15.chase) {
    action = hasOpenPosition ? "HOLD" : "WAIT";
    bias = h4.thesis === "BULL" ? "BULLISH" : "BEARISH";
    if (h1.fighting) {
      reasonsId.push("H1 melawan H4 — stop tambah risiko (early warning).");
    }
    if (m15.chase) {
      reasonsId.push("Harga sudah ngejar ekstrem — jangan FOMO.");
    }
  } else if (
    side &&
    m15.location === "PULLBACK_AREA" &&
    trig.ok &&
    score >= 70 &&
    !forceWait
  ) {
    action = side === "BUY" ? "BUY_PLAN" : "SELL_PLAN";
    bias = side === "BUY" ? "BULLISH" : "BEARISH";
    reasonsId.push(`H4 ${h4.thesis} mendukung arah.`);
    reasonsId.push(h1.reason);
    reasonsId.push(m15.reason);
    reasonsId.push(trig.reason);
  } else if (side && (m15.location === "PULLBACK_AREA" || trig.near)) {
    action = "WAIT";
    bias = side === "BUY" ? "BULLISH" : "BEARISH";
    reasonsId.push(`Bias ${bias} dari H4 — tapi syarat entry belum lengkap.`);
    reasonsId.push(m15.reason);
    reasonsId.push(trig.reason || "Tunggu konfirmasi M5.");
  } else if (
    hasOpenPosition &&
    (h4.thesis === "BULL" || h4.thesis === "BEAR")
  ) {
    action = "HOLD";
    bias = h4.thesis === "BULL" ? "BULLISH" : "BEARISH";
    reasonsId.push(
      "Posisi terbuka + thesis H4 masih hidup — biarkan runner, jangan panik."
    );
  } else {
    action = "WAIT";
    bias =
      h4.thesis === "BULL"
        ? "BULLISH"
        : h4.thesis === "BEAR"
          ? "BEARISH"
          : "NETRAL";
    reasonsId.push("Checklist belum lengkap — tunggu area + konfirmasi.");
  }

  for (const w of memory?.warnings || []) {
    if (
      w &&
      !w.toLowerCase().includes("no active") &&
      !w.toLowerCase().includes("tidak ada")
    ) {
      reasonsId.push(w);
    }
  }

  let planId: string[] = [];
  if (side === "BUY" && zone.lo !== null && zone.hi !== null && zone.invalid !== null) {
    planId.push(`BUY jika harga di zona ${zone.lo.toFixed(2)}–${zone.hi.toFixed(2)}`);
    planId.push("Konfirmasi: M5 close bullish / rejection");
    planId.push(`Invalidasi: break di bawah ~${zone.invalid.toFixed(2)}`);
  } else if (side === "SELL" && zone.lo !== null && zone.hi !== null && zone.invalid !== null) {
    planId.push(`SELL jika harga di zona ${zone.lo.toFixed(2)}–${zone.hi.toFixed(2)}`);
    planId.push("Konfirmasi: M5 close bearish / rejection");
    planId.push(`Invalidasi: break di atas ~${zone.invalid.toFixed(2)}`);
  } else {
    planId.push("Tidak ada rencana arah sampai H4 jelas.");
  }

  if (action === "BUY_PLAN" || action === "SELL_PLAN") {
    planId.unshift("Rencana SIAP — eksekusi tetap manual / paper simulator.");
  } else if (action === "WAIT") {
    planId.unshift("Sekarang: NO entry dulu — tunggu syarat di atas.");
  } else if (action === "NO_TRADE") {
    planId = ["Jangan trade. Tunggu thesis H4 terbentuk."];
  } else if (action === "HOLD") {
    planId.unshift("Kelola posisi yang ada. Jangan ADD tanpa izin checklist.");
  }

  const labels: Record<DecisionAction, string> = {
    BUY_PLAN: "RENCANA BUY",
    SELL_PLAN: "RENCANA SELL",
    WAIT: "TUNGGU",
    NO_TRADE: "TIDAK TRADE",
    HOLD: "TAHAN POSISI",
  };

  return {
    mode,
    action,
    labelActionId: labels[action],
    setupScore: score,
    scoreParts: parts,
    bias,
    price,
    h4,
    h1,
    m15,
    trigger: trig,
    zone,
    reasonsId: reasonsId.filter(Boolean),
    planId,
    blocksAdd:
      action === "WAIT" || action === "NO_TRADE" || forceWait || h1.fighting,
    stateMachine,
  };
}
