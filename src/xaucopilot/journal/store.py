"""Phase 3 — journal + decision_history helpers."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from xaucopilot.db.repo import connect, init_db


def migrate_journal(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(journal)").fetchall()}
    alters = [
        ("m15", "TEXT"),
        ("side", "TEXT"),
        ("mode", "TEXT"),
        ("tp", "REAL"),
        ("violate_revenge", "INTEGER DEFAULT 0"),
        ("violate_fomo", "INTEGER DEFAULT 0"),
        ("copilot_state", "TEXT"),
        ("created_at", "TEXT"),
    ]
    for name, typ in alters:
        if name not in cols:
            conn.execute(f"ALTER TABLE journal ADD COLUMN {name} {typ}")


def insert_journal(row: dict[str, Any]) -> int:
    init_db()
    with connect() as conn:
        migrate_journal(conn)
        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            """
            INSERT INTO journal(
              trade_date, balance, h4, h1, m15, setup, side, mode,
              entry, sl, tp, risk_usd, state, copilot_state, result_r,
              violate_sl, violate_add, boredom_entry, violate_revenge, violate_fomo,
              notes, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                row.get("trade_date"),
                row.get("balance"),
                row.get("h4"),
                row.get("h1"),
                row.get("m15"),
                row.get("setup"),
                row.get("side"),
                row.get("mode") or "scalp",
                row.get("entry"),
                row.get("sl"),
                row.get("tp"),
                row.get("risk_usd"),
                row.get("state"),
                row.get("copilot_state"),
                row.get("result_r"),
                int(bool(row.get("violate_sl"))),
                int(bool(row.get("violate_add"))),
                int(bool(row.get("boredom_entry"))),
                int(bool(row.get("violate_revenge"))),
                int(bool(row.get("violate_fomo"))),
                row.get("notes"),
                now,
            ),
        )
        jid = int(cur.lastrowid)
        # decision_history row
        viol = int(
            any(
                [
                    row.get("violate_sl"),
                    row.get("violate_add"),
                    row.get("boredom_entry"),
                    row.get("violate_revenge"),
                    row.get("violate_fomo"),
                ]
            )
        )
        conn.execute(
            """
            INSERT INTO decision_history(
              ts_utc, copilot_state, copilot_action, user_action, result_r, violation, notes
            ) VALUES (?,?,?,?,?,?,?)
            """,
            (
                now,
                row.get("copilot_state"),
                row.get("copilot_action"),
                row.get("user_action") or row.get("side"),
                row.get("result_r"),
                viol,
                f"journal_id={jid}; {row.get('notes') or ''}",
            ),
        )
        conn.commit()
        return jid


def list_journal(limit: int = 50) -> list[dict[str, Any]]:
    init_db()
    with connect() as conn:
        migrate_journal(conn)
        rows = conn.execute(
            "SELECT * FROM journal ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]


def violation_stats() -> dict[str, Any]:
    init_db()
    with connect() as conn:
        migrate_journal(conn)
        n = conn.execute("SELECT COUNT(*) AS n FROM journal").fetchone()["n"]
        if n == 0:
            return {"n": 0}
        def s(col: str) -> int:
            return int(conn.execute(f"SELECT SUM({col}) AS s FROM journal").fetchone()["s"] or 0)

        return {
            "n": int(n),
            "violate_sl": s("violate_sl"),
            "violate_add": s("violate_add"),
            "boredom_entry": s("boredom_entry"),
            "violate_revenge": s("violate_revenge") if "violate_revenge" in {
                r[1] for r in conn.execute("PRAGMA table_info(journal)")
            } else 0,
            "violate_fomo": s("violate_fomo") if "violate_fomo" in {
                r[1] for r in conn.execute("PRAGMA table_info(journal)")
            } else 0,
            "decision_violations": int(
                conn.execute("SELECT SUM(violation) AS s FROM decision_history").fetchone()["s"] or 0
            ),
        }
