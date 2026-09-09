"""Observability helpers — verbose terminal desk + live feed (no decision logic)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from xaucopilot.config import WIB
from xaucopilot.db.repo import connect, get_meta, init_db


def _wib_now() -> str:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(WIB)).strftime("%Y-%m-%d %H:%M:%S WIB")


def _wib_clock() -> str:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(WIB)).strftime("%H:%M:%S")


def format_heartbeat(poll: dict | None, interval: int) -> str:
    clock = _wib_clock()
    lines = [f"[{clock}] COPILOT ALIVE"]
    if poll is None:
        lines.append("MT5 poll: SKIPPED (--no-mt5)")
    else:
        lines.append(f"MT5 connection OK · symbol={poll.get('symbol')}")
        for tf in ("M5", "M15", "H1", "H4"):
            st = (poll.get("tfs") or {}).get(tf) or {}
            lat = st.get("latest") or {}
            lines.append(
                f"  {tf}: last={lat.get('ts_utc')} c={lat.get('close')} "
                f"upserted={st.get('upserted')}"
            )
    lines.append(f"Next check: {interval}s")
    return "\n".join(lines)


def format_desk_terminal(payload: dict[str, Any], interval: int = 60) -> str:
    """Trading-desk style block for CMD — mirrors analyst card, more verbose."""
    dec = payload.get("decision") or {}
    h4 = dec.get("h4") or {}
    h1 = dec.get("h1") or {}
    m15 = dec.get("m15") or {}
    trig = dec.get("trigger") or {}
    score = dec.get("setup_score")
    parts = dec.get("score_parts") or {}

    thesis = h4.get("thesis", "?")
    h4_mark = "✅" if thesis in ("BULL", "BEAR") else "❌"

    lines = [
        "=================================================",
        "COPILOT LIVE UPDATE",
        f"Time: {payload.get('ts_wib') or _wib_now()}",
        "",
        f"{payload.get('symbol') or 'XAUUSD'}",
        f"Price      : {dec.get('price')}",
        f"Bias       : {dec.get('bias')}",
        "",
        "H4:",
        f"{thesis}",
        f"{h4.get('reason', '')} {h4_mark}",
        "",
        "H1:",
        f"{h1.get('warning', '?')}",
        f"{h1.get('reason', '')}",
        "",
        "M15:",
        f"{m15.get('location', '?')}",
        f"{m15.get('reason', '')}",
        "",
        "M5:",
        f"{trig.get('reason', 'Waiting Trigger')}",
        "",
        "ACTION:",
        f"{dec.get('label_action_id')} ({dec.get('action')})",
        "",
        "SCORE:",
        f"{score}/100",
        f"  H4={parts.get('h4')} H1={parts.get('h1')} "
        f"M15={parts.get('m15')} M5={parts.get('m5')} "
        f"struct={parts.get('structure')} penalty={parts.get('penalty')}",
        "",
        "Reason:",
    ]
    for r in dec.get("reasons_id") or []:
        lines.append(f"- {r}")
    lines.append("")
    lines.append("Plan:")
    for p in dec.get("plan_id") or []:
        lines.append(f"- {p}")
    lines += ["", f"Next check:", f"{interval} seconds", "================================================="]
    return "\n".join(lines)


def load_latest_decision() -> dict[str, Any] | None:
    """Read last decision written by live_loop (source of truth for UI)."""
    init_db()
    with connect() as conn:
        card = get_meta(conn, "last_action_card")
        raw = get_meta(conn, "last_decision_json")
        last_poll = get_meta(conn, "last_poll_utc")
        ts_wib = get_meta(conn, "last_decision_ts_wib")
        ts_utc = get_meta(conn, "last_decision_ts_utc")
        action = get_meta(conn, "last_action")
        score = get_meta(conn, "last_setup_score")
        if not raw and not card:
            return None
        dec: dict[str, Any] = {}
        if raw:
            try:
                dec = json.loads(raw)
            except json.JSONDecodeError:
                dec = {}
        return {
            "ts_wib": ts_wib,
            "ts_utc": ts_utc or last_poll,
            "symbol": get_meta(conn, "symbol") or "XAUUSD",
            "decision": dec,
            "card_id": card or "",
            "last_poll_utc": last_poll,
            "last_action": action,
            "last_setup_score": score,
        }


def list_live_feed(limit: int = 40) -> list[dict[str, Any]]:
    """Recent decision snapshots for Live Feed page."""
    init_db()
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT ts_utc, price, h4_thesis, h1_warning, m15_location, state, reasons_json, ingested_at
            FROM snapshots
            ORDER BY ts_utc DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        score = None
        try:
            meta = json.loads(d.get("reasons_json") or "{}")
            score = meta.get("score")
        except json.JSONDecodeError:
            meta = {}
        # display clock WIB from ts_utc
        try:
            ts = datetime.fromisoformat(d["ts_utc"].replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            clock = ts.astimezone(ZoneInfo(WIB)).strftime("%H:%M:%S")
            wib = ts.astimezone(ZoneInfo(WIB)).strftime("%Y-%m-%d %H:%M:%S WIB")
        except Exception:
            clock = d.get("ts_utc") or "?"
            wib = clock
        out.append(
            {
                "clock": clock,
                "ts_wib": wib,
                "price": d.get("price"),
                "action": d.get("state"),
                "h4": d.get("h4_thesis"),
                "h1": d.get("h1_warning"),
                "m15": d.get("m15_location"),
                "score": score,
                "reasons": meta.get("reasons_id") or [],
            }
        )
    return out
