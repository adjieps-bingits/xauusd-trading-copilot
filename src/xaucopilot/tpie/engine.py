"""Orchestrate TPIE snapshot from DB bars."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from xaucopilot.db.repo import connect, get_meta, init_db, set_meta
from xaucopilot.memory.trader_memory import memory_context
from xaucopilot.tpie.behavior_warn import evaluate_behavior, load_trader_profile
from xaucopilot.tpie.data import load_market
from xaucopilot.tpie.location_m15 import evaluate_m15
from xaucopilot.tpie.state_machine import decide
from xaucopilot.tpie.thesis_h4 import evaluate_h4
from xaucopilot.tpie.warning_h1 import evaluate_h1


def _meta_float(conn, key: str) -> float | None:
    v = get_meta(conn, key)
    if v is None or v == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def build_snapshot(has_open_position: bool = False) -> dict[str, Any]:
    init_db()
    with connect() as conn:
        symbol, frames = load_market(conn)
        h4 = evaluate_h4(frames["H4"])
        h1 = evaluate_h1(frames["H1"], h4["thesis"])
        m15 = evaluate_m15(frames["M15"], h4["thesis"])
        pnl = _meta_float(conn, "session_pnl_pct")
        big = (get_meta(conn, "big_win_flag") or "0") in ("1", "true", "True", "yes")
        behavior = evaluate_behavior(session_pnl_pct=pnl, big_win_flag=big, profile=load_trader_profile())
        mem = memory_context(session_pnl_pct=pnl, big_win_flag=big)
        if mem.get("force_protect_wait"):
            behavior["force_protect_wait"] = True
        behavior["alerts"] = list(behavior.get("alerts") or []) + list(mem.get("warnings") or [])
        decision = decide(h4, h1, m15, behavior, has_open_position=has_open_position)

        price = None
        for tf in ("M5", "M15", "H1", "H4"):
            df = frames[tf]
            if df is not None and len(df):
                price = float(df["close"].iloc[-1])
                break

        now = datetime.now(timezone.utc).isoformat()
        snap = {
            "ts_utc": now,
            "symbol": symbol,
            "price": price,
            "h4": h4,
            "h1": h1,
            "m15": m15,
            "behavior": behavior,
            "memory": mem,
            "decision": decision,
            "recommendation": decision["action"],
            "state": decision["state"],
        }
        reasons = {
            "h4": h4.get("reason"),
            "h1": h1.get("reason"),
            "m15": m15.get("reason"),
            "behavior": behavior.get("alerts"),
            "decision": decision.get("reasons"),
        }
        conn.execute(
            """
            INSERT INTO snapshots(ts_utc, price, h4_thesis, h1_warning, m15_location, state, reasons_json, compression_flag, ingested_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(ts_utc) DO UPDATE SET
              price=excluded.price,
              h4_thesis=excluded.h4_thesis,
              h1_warning=excluded.h1_warning,
              m15_location=excluded.m15_location,
              state=excluded.state,
              reasons_json=excluded.reasons_json,
              ingested_at=excluded.ingested_at
            """,
            (
                now,
                price,
                h4.get("thesis"),
                h1.get("warning"),
                m15.get("location"),
                decision.get("state"),
                json.dumps(reasons),
                0,
                now,
            ),
        )
        set_meta(conn, "last_snapshot_utc", now)
        set_meta(conn, "last_state", str(decision.get("state")))
        conn.commit()
        snap["reasons"] = reasons
        return snap


def morning_brief(snap: dict[str, Any] | None = None) -> str:
    s = snap or build_snapshot()
    h4 = s["h4"]
    h1 = s["h1"]
    m15 = s["m15"]
    d = s["decision"]
    lines = [
        "XAUUSD MORNING / SESSION BRIEF (TPIE Copilot)",
        f"Time UTC: {s['ts_utc']}",
        f"Price: {s.get('price')}",
        "",
        f"H4 THESIS: {h4.get('thesis')} — {h4.get('reason')}",
        f"H1 WARNING: {h1.get('warning')} — {h1.get('reason')}",
        f"M15 LOCATION: {m15.get('location')} — {m15.get('reason')}",
        "",
        f"STATE: {d.get('state')}",
        f"ACTION: {d.get('action')}",
        "",
        "Scenario A — if pullback into area + H1 still OK: LOOK FOR entry (manual M5).",
        "Scenario B — if H1 fights or chase: WAIT / PROTECT, do not ADD.",
        "",
        "Permission ≠ entry. No auto BUY.",
    ]
    for a in s.get("behavior", {}).get("alerts") or []:
        lines.append(f"BEHAVIOR: {a}")
    return "\n".join(lines)
