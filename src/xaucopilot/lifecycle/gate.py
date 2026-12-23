"""Phase 1 lifecycle — cooldown, opportunity ID, trade memory. No new indicators."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from xaucopilot.config import WIB
from xaucopilot.db.repo import connect, get_meta, init_db, set_meta

# SPV lock 2026-09-14
COOLDOWN_NORMAL_MIN = 45  # 3x M15
COOLDOWN_STRONG_MIN = 15  # 1x M15
COOLDOWN_AFTER_SL_MIN = 15  # anti-revenge, not the post-TP rule
DAILY_OPEN_CAP = 6
ZONE_RELEASE_BUFFER = 0.50  # price must leave zone by this much = new structure
WIN_STREAK_WARN = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _wib_date(now: datetime | None = None) -> str:
    now = now or _now()
    return now.astimezone(ZoneInfo(WIB)).strftime("%Y-%m-%d")


def _round_half(x: float) -> float:
    return round(float(x) * 2.0) / 2.0


def opportunity_id(side: str, zone_lo: float | None, zone_hi: float | None, day: str | None = None) -> str:
    day = day or _wib_date()
    if zone_lo is None or zone_hi is None:
        return f"{day}|{side}|NOZONE"
    lo, hi = sorted((_round_half(zone_lo), _round_half(zone_hi)))
    return f"{day}|{side}|{lo:.1f}-{hi:.1f}"


def is_strong_trend(character: str | None, aggression: int | None, atr_regime: str | None = None) -> bool:
    ch = character or ""
    aggr = int(aggression or 0)
    if ch not in ("TRENDING_BULL", "TRENDING_BEAR"):
        return False
    if aggr < 4:
        return False
    if atr_regime and atr_regime not in ("HIGH", "UNKNOWN", ""):
        return False
    return True


def _load_map_strength() -> tuple[str | None, int | None, str | None]:
    init_db()
    with connect() as conn:
        ch = get_meta(conn, "last_market_character")
        ag = get_meta(conn, "last_aggression")
        raw = get_meta(conn, "last_market_map_json")
    atr = None
    if raw:
        try:
            atr = ((json.loads(raw).get("character") or {}).get("atr") or {}).get("regime")
        except json.JSONDecodeError:
            atr = None
    try:
        ag_i = int(ag) if ag is not None else None
    except ValueError:
        ag_i = None
    return ch, ag_i, atr


def _read() -> dict[str, Any]:
    init_db()
    with connect() as conn:
        raw = get_meta(conn, "lifecycle_json")
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _write(state: dict[str, Any]) -> None:
    init_db()
    with connect() as conn:
        set_meta(conn, "lifecycle_json", json.dumps(state, default=str, ensure_ascii=False))
        set_meta(conn, "lifecycle_post_state", str(state.get("post_state") or "FLAT_READY"))
        conn.commit()


def _roll_day(state: dict[str, Any], now: datetime) -> dict[str, Any]:
    day = _wib_date(now)
    if state.get("day") != day:
        state["day"] = day
        state["opens_today"] = 0
    return state


def snapshot() -> dict[str, Any]:
    now = _now()
    state = _roll_day(_read(), now)
    until = _parse(state.get("cooldown_until"))
    remaining = 0
    if until and until > now:
        remaining = int((until - now).total_seconds() // 60) + 1
    return {
        "post_state": state.get("post_state") or "FLAT_READY",
        "last_side": state.get("last_side"),
        "last_exit_reason": state.get("last_exit_reason"),
        "last_exit_ts": state.get("last_exit_ts"),
        "last_result_r": state.get("last_result_r"),
        "last_mfe_r": state.get("last_mfe_r"),
        "last_mae_r": state.get("last_mae_r"),
        "last_duration_sec": state.get("last_duration_sec"),
        "consecutive_wins": int(state.get("consecutive_wins") or 0),
        "consecutive_losses": int(state.get("consecutive_losses") or 0),
        "opens_today": int(state.get("opens_today") or 0),
        "daily_cap": DAILY_OPEN_CAP,
        "cooldown_until": state.get("cooldown_until"),
        "cooldown_min_left": remaining,
        "cooldown_kind": state.get("cooldown_kind"),
        "consumed": state.get("consumed") or [],
    }


def note_open(*, side: str, zone: dict | None, trade_id: int | None = None) -> None:
    now = _now()
    state = _roll_day(_read(), now)
    state["opens_today"] = int(state.get("opens_today") or 0) + 1
    state["post_state"] = "IN_TRADE"
    state["open_side"] = side
    state["open_trade_id"] = trade_id
    zone = zone or {}
    state["open_opportunity_id"] = opportunity_id(side, zone.get("lo"), zone.get("hi"))
    _write(state)


def note_exit(
    *,
    side: str,
    exit_reason: str,
    result_r: float | None,
    zone: dict | None,
    price: float | None,
    mfe_r: float | None = None,
    mae_r: float | None = None,
    duration_sec: float | None = None,
    decision: dict | None = None,
) -> dict[str, Any]:
    """Record exit memory + consume zone + start cooldown."""
    now = _now()
    state = _roll_day(_read(), now)
    r = float(result_r or 0)
    wins = int(state.get("consecutive_wins") or 0)
    losses = int(state.get("consecutive_losses") or 0)
    profitable = r > 0 or exit_reason in ("TP_SCALP", "TP_PARTIAL")
    if profitable and exit_reason != "TP_PARTIAL":
        wins += 1
        losses = 0
    elif exit_reason == "TP_PARTIAL":
        pass
    elif r < 0 or exit_reason == "SL_HIT":
        losses += 1
        wins = 0

    ch, aggr, atr = _load_map_strength()
    strong = is_strong_trend(ch, aggr, atr)
    if wins >= WIN_STREAK_WARN:
        strong = False  # reduce aggression after win streak

    if exit_reason == "TP_PARTIAL":
        kind = "PARTIAL_HOLD"
        minutes = 0
        post = "IN_TRADE"
        until = None
    elif profitable:
        minutes = COOLDOWN_STRONG_MIN if strong else COOLDOWN_NORMAL_MIN
        kind = "STRONG_15M" if strong else "NORMAL_45M"
        post = "POST_PROFIT_WAIT"
        until = (now + timedelta(minutes=minutes)).isoformat()
    else:
        minutes = COOLDOWN_AFTER_SL_MIN
        kind = "POST_LOSS_15M"
        post = "POST_LOSS_WAIT"
        until = (now + timedelta(minutes=minutes)).isoformat()

    zone = zone or (decision or {}).get("zone") or {}
    zlo, zhi = zone.get("lo"), zone.get("hi")
    consumed = list(state.get("consumed") or [])
    if zlo is not None and zhi is not None and exit_reason != "TP_PARTIAL":
        consumed.append(
            {
                "id": opportunity_id(side, zlo, zhi),
                "side": side,
                "zone_lo": float(zlo),
                "zone_hi": float(zhi),
                "consumed_ts": now.isoformat(),
                "exit_reason": exit_reason,
            }
        )
        consumed = consumed[-30:]

    state.update(
        {
            "last_side": side,
            "last_exit_reason": exit_reason,
            "last_exit_ts": now.isoformat(),
            "last_result_r": r,
            "last_mfe_r": mfe_r,
            "last_mae_r": mae_r,
            "last_duration_sec": duration_sec,
            "consecutive_wins": wins,
            "consecutive_losses": losses,
            "post_state": post,
            "cooldown_until": until,
            "cooldown_kind": kind,
            "consumed": consumed,
            "last_character": ch,
            "last_aggression": aggr,
        }
    )
    _write(state)
    return snapshot()


def _zone_still_active(item: dict, price: float | None, h4_thesis: str | None) -> bool:
    """False = structure already left the old zone (new swing / thesis flip)."""
    side = item.get("side")
    if h4_thesis == "BULL" and side == "SELL":
        return False
    if h4_thesis == "BEAR" and side == "BUY":
        return False
    if h4_thesis == "UNCLEAR":
        return False
    if price is None:
        return True
    lo = float(item["zone_lo"]) - ZONE_RELEASE_BUFFER
    hi = float(item["zone_hi"]) + ZONE_RELEASE_BUFFER
    return lo <= float(price) <= hi


def _zones_overlap(a_lo: float, a_hi: float, b_lo: float, b_hi: float) -> bool:
    return not (a_hi < b_lo - ZONE_RELEASE_BUFFER or b_hi < a_lo - ZONE_RELEASE_BUFFER)


def classify_block(state: dict[str, Any], decision: dict, now: datetime | None = None) -> dict[str, str] | None:
    """
    New-entry block only. Never a close signal.
    Codes: BLOCK_DAILY | BLOCK_COOLDOWN | BLOCK_OPPORTUNITY
    A new pullback zone that does not overlap the consumed zone is a new structure.
    """
    action = decision.get("action")
    if action not in ("BUY_PLAN", "SELL_PLAN"):
        return None
    now = now or _now()
    side = "BUY" if action == "BUY_PLAN" else "SELL"
    price = decision.get("price")
    h4 = (decision.get("h4") or {}).get("thesis")
    zone = decision.get("zone") or {}

    if int(state.get("opens_today") or 0) >= DAILY_OPEN_CAP:
        return {
            "code": "BLOCK_DAILY",
            "message": f"BLOCK_DAILY: batas {DAILY_OPEN_CAP} entry/hari. Hanya NO NEW ENTRY, posisi terbuka tidak ditutup.",
        }

    until = _parse(state.get("cooldown_until"))
    if until and until > now and state.get("post_state") in ("POST_PROFIT_WAIT", "POST_LOSS_WAIT"):
        left = int((until - now).total_seconds() // 60) + 1
        kind = state.get("cooldown_kind") or "WAIT"
        return {
            "code": "BLOCK_COOLDOWN",
            "message": (
                f"BLOCK_COOLDOWN: {kind} ~{left} menit setelah {state.get('last_exit_reason')} "
                f"{state.get('last_side')}. NO NEW ENTRY saja."
            ),
        }

    new_lo, new_hi = zone.get("lo"), zone.get("hi")
    oid = opportunity_id(side, new_lo, new_hi)
    for item in state.get("consumed") or []:
        if not _zone_still_active(item, price, h4):
            continue
        if new_lo is not None and new_hi is not None:
            if not _zones_overlap(float(new_lo), float(new_hi), float(item["zone_lo"]), float(item["zone_hi"])):
                continue  # pullback/zone baru di luar struktur lama
        elif item.get("id") != oid and item.get("side") != side:
            continue
        if item.get("side") != side and item.get("id") != oid:
            continue
        return {
            "code": "BLOCK_OPPORTUNITY",
            "message": (
                f"BLOCK_OPPORTUNITY: zona lama {item.get('id')} sudah dipakai "
                f"(exit {item.get('exit_reason')}). Bukan pullback baru."
            ),
        }
    return None


def block_reason(decision: dict, now: datetime | None = None) -> str | None:
    """Return reason if a new directional entry must be refused. Does not close positions."""
    now = now or _now()
    state = _roll_day(_read(), now)
    hit = classify_block(state, decision, now=now)
    return None if hit is None else hit["message"]


def apply_lifecycle(
    decision: dict,
    now: datetime | None = None,
    has_open_position: bool = False,
) -> dict:
    """
    Downgrade a new BUY/SELL plan to WAIT.
    Never closes an open position — Exit Engine owns SL / TP / thesis flatten.
    """
    dec = dict(decision)
    snap = snapshot()
    mem_lines = [
        f"Memory: last={snap.get('last_side')} exit={snap.get('last_exit_reason')} "
        f"R={snap.get('last_result_r')} MFE_R={snap.get('last_mfe_r')} MAE_R={snap.get('last_mae_r')}",
        f"Streak W/L={snap.get('consecutive_wins')}/{snap.get('consecutive_losses')} "
        f"opens_today={snap.get('opens_today')}/{DAILY_OPEN_CAP} state={snap.get('post_state')}",
    ]
    if int(snap.get("consecutive_wins") or 0) >= WIN_STREAK_WARN:
        mem_lines.append(
            "POST WIN PROTECTION: "
            f"{snap.get('consecutive_wins')} consecutive wins. Reduce aggression."
        )

    reason = None if has_open_position else block_reason(dec, now=now)
    reasons = list(dec.get("reasons_id") or [])
    if reason:
        dec["action"] = "WAIT"
        dec["label_action_id"] = "TUNGGU"
        dec["blocks_add"] = True
        dec["lifecycle_block"] = reason
        reasons = [reason] + [r for r in reasons if r]
        plan = list(dec.get("plan_id") or [])
        dec["plan_id"] = ["Lifecycle: jangan entry ulang. Tunggu cooldown / struktur baru."] + plan
    dec["reasons_id"] = mem_lines + reasons
    dec["lifecycle"] = snap
    return dec
