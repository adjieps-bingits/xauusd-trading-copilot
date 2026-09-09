"""Decision Engine v3 — Setup Score + ACTION + penjelasan Indonesia."""

from __future__ import annotations

from typing import Any

from xaucopilot.tpie.location_m15 import evaluate_m15
from xaucopilot.tpie.thesis_h4 import evaluate_h4
from xaucopilot.tpie.warning_h1 import evaluate_h1


def _m5_trigger(m5, side: str) -> dict:
    """Minimal rejection / reclaim proxy — bukan candle soup."""
    if m5 is None or len(m5) < 5:
        return {"ok": False, "reason": "data M5 kurang", "near": False}
    o = float(m5["open"].iloc[-1])
    h = float(m5["high"].iloc[-1])
    l = float(m5["low"].iloc[-1])
    c = float(m5["close"].iloc[-1])
    prev_h = float(m5["high"].iloc[-2])
    prev_l = float(m5["low"].iloc[-2])
    body = abs(c - o)
    wick_low = min(o, c) - l
    wick_high = h - max(o, c)
    rng = max(h - l, 1e-9)

    if side == "BUY":
        # bullish close + lower wick or reclaim prev high
        reject = (c > o) and (wick_low >= 0.35 * rng)
        reclaim = c > prev_h and c > o
        ok = reject or reclaim
        return {
            "ok": ok,
            "near": loc_near_low(m5),
            "reason": "M5 rejection/reclaim bullish" if ok else "M5 belum konfirmasi bullish",
        }
    else:
        reject = (c < o) and (wick_high >= 0.35 * rng)
        reclaim = c < prev_l and c < o
        ok = reject or reclaim
        return {
            "ok": ok,
            "near": loc_near_high(m5),
            "reason": "M5 rejection/reclaim bearish" if ok else "M5 belum konfirmasi bearish",
        }


def loc_near_low(m5) -> bool:
    c = float(m5["close"].iloc[-1])
    lo = float(m5["low"].iloc[-20:].min())
    hi = float(m5["high"].iloc[-20:].max())
    span = max(hi - lo, 1e-9)
    return (c - lo) / span <= 0.35


def loc_near_high(m5) -> bool:
    c = float(m5["close"].iloc[-1])
    lo = float(m5["low"].iloc[-20:].min())
    hi = float(m5["high"].iloc[-20:].max())
    span = max(hi - lo, 1e-9)
    return (hi - c) / span <= 0.35


def _zone(m15, side: str) -> dict:
    if m15 is None or len(m15) < 10:
        return {"lo": None, "hi": None, "invalid": None}
    lo = float(m15["low"].iloc[-20:].min())
    hi = float(m15["high"].iloc[-20:].max())
    c = float(m15["close"].iloc[-1])
    span = hi - lo
    if side == "BUY":
        z_lo, z_hi = lo, lo + 0.25 * span
        inv = lo - 0.15 * span
    else:
        z_lo, z_hi = hi - 0.25 * span, hi
        inv = hi + 0.15 * span
    return {"lo": z_lo, "hi": z_hi, "invalid": inv, "price": c}


def compute_decision(
    frames: dict,
    memory: dict | None = None,
    has_open_position: bool = False,
    mode: str = "scalp",
) -> dict[str, Any]:
    h4 = evaluate_h4(frames.get("H4"))
    h1 = evaluate_h1(frames.get("H1"), h4["thesis"])
    m15 = evaluate_m15(frames.get("M15"), h4["thesis"])
    m5 = frames.get("M5")
    mem = memory or {}
    force_wait = bool(mem.get("force_protect_wait"))

    score = 0
    parts: dict[str, int] = {}

    # H4
    if h4["thesis"] in ("BULL", "BEAR"):
        parts["h4"] = 25
    else:
        parts["h4"] = 0
    score += parts["h4"]

    # H1
    if h1.get("warning") == "OK":
        parts["h1"] = 20
    elif h1.get("warning") == "SOFT":
        parts["h1"] = 10
    elif h1.get("warning") == "CAUTION":
        parts["h1"] = 0
    else:
        parts["h1"] = 5
    score += parts["h1"]

    # M15
    if m15.get("location") == "PULLBACK_AREA":
        parts["m15"] = 20
    elif m15.get("location") == "MID_RANGE":
        parts["m15"] = 8
    elif m15.get("location") == "CHASE":
        parts["m15"] = 0
    else:
        parts["m15"] = 5
    score += parts["m15"]

    side = "BUY" if h4["thesis"] == "BULL" else ("SELL" if h4["thesis"] == "BEAR" else None)
    trig = _m5_trigger(m5, side) if side else {"ok": False, "near": False, "reason": "tidak ada bias H4"}
    if trig.get("ok"):
        parts["m5"] = 20
    elif trig.get("near"):
        parts["m5"] = 10
    else:
        parts["m5"] = 0
    score += parts["m5"]

    # structure clarity
    parts["structure"] = 10 if m15.get("location") in ("PULLBACK_AREA", "EXTENDED") else 5
    score += parts["structure"]

    penalty = 0
    if m15.get("chase"):
        penalty += 10
    if h1.get("fighting"):
        penalty += 8
    score = max(0, min(100, score - penalty))
    parts["penalty"] = -penalty

    zone = _zone(frames.get("M15"), side) if side else {"lo": None, "hi": None, "invalid": None}
    price = zone.get("price")
    if price is None and m5 is not None and len(m5):
        price = float(m5["close"].iloc[-1])

    # ACTION
    reasons_id: list[str] = []
    if h4["thesis"] == "UNCLEAR":
        action = "NO_TRADE"
        bias = "NETRAL"
        reasons_id.append("H4 tidak jelas — jangan cari arah paksa.")
    elif force_wait:
        action = "HOLD" if has_open_position else "WAIT"
        bias = "BULLISH" if h4["thesis"] == "BULL" else "BEARISH"
        reasons_id.append("Peringatan Memory / profit besar — jangan ADD. Mode bertahan.")
    elif h1.get("fighting") or m15.get("chase"):
        action = "HOLD" if has_open_position else "WAIT"
        bias = "BULLISH" if h4["thesis"] == "BULL" else "BEARISH"
        if h1.get("fighting"):
            reasons_id.append("H1 melawan H4 — stop tambah risiko (early warning).")
        if m15.get("chase"):
            reasons_id.append("Harga sudah ngejar ekstrem — jangan FOMO.")
    elif side and m15.get("location") == "PULLBACK_AREA" and trig.get("ok") and score >= 70 and not force_wait:
        action = "BUY_PLAN" if side == "BUY" else "SELL_PLAN"
        bias = "BULLISH" if side == "BUY" else "BEARISH"
        reasons_id.append(f"H4 {h4['thesis']} mendukung arah.")
        reasons_id.append(h1.get("reason") or "H1 oke")
        reasons_id.append(m15.get("reason") or "Area M15 oke")
        reasons_id.append(trig.get("reason") or "Trigger M5")
    elif side and (m15.get("location") == "PULLBACK_AREA" or trig.get("near")):
        action = "WAIT"
        bias = "BULLISH" if side == "BUY" else "BEARISH"
        reasons_id.append(f"Bias {bias} dari H4 — tapi syarat entry belum lengkap.")
        reasons_id.append(m15.get("reason") or "")
        reasons_id.append(trig.get("reason") or "Tunggu konfirmasi M5.")
    elif has_open_position and h4["thesis"] in ("BULL", "BEAR"):
        action = "HOLD"
        bias = "BULLISH" if h4["thesis"] == "BULL" else "BEARISH"
        reasons_id.append("Posisi terbuka + thesis H4 masih hidup — biarkan runner, jangan panik.")
    else:
        action = "WAIT"
        bias = "BULLISH" if h4["thesis"] == "BULL" else ("BEARISH" if h4["thesis"] == "BEAR" else "NETRAL")
        reasons_id.append("Checklist belum lengkap — tunggu area + konfirmasi.")

    reasons_id = [r for r in reasons_id if r]
    for w in mem.get("warnings") or []:
        if w and "no active" not in w.lower() and "tidak ada" not in w.lower():
            reasons_id.append(w)

    plan_lines: list[str] = []
    if side == "BUY" and zone.get("lo") is not None:
        plan_lines.append(f"BUY jika harga di zona {zone['lo']:.2f}–{zone['hi']:.2f}")
        plan_lines.append("Konfirmasi: M5 close bullish / rejection")
        plan_lines.append(f"Invalidasi: break di bawah ~{zone['invalid']:.2f}")
    elif side == "SELL" and zone.get("lo") is not None:
        plan_lines.append(f"SELL jika harga di zona {zone['lo']:.2f}–{zone['hi']:.2f}")
        plan_lines.append("Konfirmasi: M5 close bearish / rejection")
        plan_lines.append(f"Invalidasi: break di atas ~{zone['invalid']:.2f}")
    else:
        plan_lines.append("Tidak ada rencana arah sampai H4 jelas.")

    if action in ("BUY_PLAN", "SELL_PLAN"):
        plan_lines.insert(0, "Rencana SIAP — eksekusi tetap manual (bukan robot).")
    elif action == "WAIT":
        plan_lines.insert(0, "Sekarang: NO entry dulu — tunggu syarat di atas.")
    elif action == "NO_TRADE":
        plan_lines = ["Jangan trade. Tunggu thesis H4 terbentuk."]
    elif action == "HOLD":
        plan_lines.insert(0, "Kelola posisi yang ada. Jangan ADD tanpa izin checklist.")

    return {
        "mode": mode,
        "action": action,
        "setup_score": score,
        "score_parts": parts,
        "bias": bias,
        "price": price,
        "h4": h4,
        "h1": h1,
        "m15": m15,
        "trigger": trig,
        "zone": zone,
        "reasons_id": reasons_id,
        "plan_id": plan_lines,
        "blocks_add": action in ("WAIT", "NO_TRADE") or force_wait or h1.get("fighting"),
        "label_action_id": {
            "BUY_PLAN": "RENCANA BUY",
            "SELL_PLAN": "RENCANA SELL",
            "WAIT": "TUNGGU",
            "NO_TRADE": "TIDAK TRADE",
            "HOLD": "TAHAN POSISI",
        }.get(action, action),
    }


def format_action_card_id(dec: dict, when_wib: str) -> str:
    lines = [
        "================================================",
        f"XAUUSD COPILOT · {when_wib}",
        "================================================",
        f"ACTION:      {dec.get('label_action_id')} ({dec.get('action')})",
        f"SKOR SETUP:  {dec.get('setup_score')}/100  (bukan % menang)",
        f"BIAS:        {dec.get('bias')}",
        f"HARGA:       {dec.get('price')}",
        "",
        "KENAPA:",
    ]
    for i, r in enumerate(dec.get("reasons_id") or [], 1):
        lines.append(f"  {i}. {r}")
    lines.append("")
    lines.append("RENCANA / SYARAT:")
    for p in dec.get("plan_id") or []:
        lines.append(f"  - {p}")
    if dec.get("blocks_add"):
        lines.append("")
        lines.append("⚠ JANGAN ADD risiko baru sekarang.")
    lines.append("================================================")
    return "\n".join(lines)
