"""Build full live decision package from DB (+ optional MT5 refresh)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from xaucopilot.config import WIB
from xaucopilot.db.repo import connect, get_meta, init_db, set_meta
from xaucopilot.decision.engine_v3 import compute_decision, format_action_card_id
from xaucopilot.lifecycle.gate import apply_lifecycle
from xaucopilot.memory.trader_memory import memory_context
from xaucopilot.tpie.data import load_market


def build_live_decision(has_open_position: bool = False, mode: str = "scalp") -> dict[str, Any]:
    init_db()
    with connect() as conn:
        symbol, frames = load_market(conn)
        pnl_s = get_meta(conn, "session_pnl_pct")
        pnl = float(pnl_s) if pnl_s not in (None, "") else None
        big = (get_meta(conn, "big_win_flag") or "0") in ("1", "true", "True", "yes")
        mem = memory_context(pnl, big)
        dec = compute_decision(frames, memory=mem, has_open_position=has_open_position, mode=mode)
        now = datetime.now(timezone.utc)
        dec = apply_lifecycle(dec, now=now, has_open_position=has_open_position)
        wib = now.astimezone(ZoneInfo(WIB)).strftime("%Y-%m-%d %H:%M:%S WIB")
        card = format_action_card_id(dec, wib)
        payload = {
            "ts_utc": now.isoformat(),
            "ts_wib": wib,
            "symbol": symbol,
            "decision": dec,
            "memory": mem,
            "card_id": card,
        }
        # store latest card in meta for UI / other processes
        set_meta(conn, "last_action", str(dec.get("action")))
        set_meta(conn, "last_setup_score", str(dec.get("setup_score")))
        set_meta(conn, "last_action_card", card)
        set_meta(conn, "last_decision_json", json.dumps(dec, default=str))
        set_meta(conn, "last_decision_ts_wib", wib)
        set_meta(conn, "last_decision_ts_utc", now.isoformat())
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
                now.isoformat(),
                dec.get("price"),
                dec.get("h4", {}).get("thesis"),
                dec.get("h1", {}).get("warning"),
                dec.get("m15", {}).get("location"),
                dec.get("action"),
                json.dumps({"reasons_id": dec.get("reasons_id"), "plan_id": dec.get("plan_id"), "score": dec.get("setup_score")}),
                0,
                now.isoformat(),
            ),
        )
        conn.commit()
        return payload
