"""Lab journal. Separate from live copilot.db. Rows are insert-only."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from xaucopilot.lab.tape import LAB_DIR

DB_PATH = LAB_DIR / "lab.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_replay_sessions (
  id INTEGER PRIMARY KEY,
  symbol TEXT NOT NULL,
  grain TEXT NOT NULL,
  mode TEXT NOT NULL,
  cursor_ts TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS human_predictions (
  id INTEGER PRIMARY KEY,
  session_id INTEGER NOT NULL,
  asof_ts TEXT NOT NULL,
  direction TEXT NOT NULL,
  character TEXT,
  entry REAL,
  sl REAL,
  tp REAL,
  reason TEXT,
  confidence_1_5 INTEGER,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS copilot_predictions (
  id INTEGER PRIMARY KEY,
  session_id INTEGER NOT NULL,
  asof_ts TEXT NOT NULL,
  action TEXT NOT NULL,
  setup_score INTEGER,
  bias TEXT,
  reasons_json TEXT,
  suggested_entry REAL,
  suggested_sl REAL,
  suggested_tp REAL,
  character TEXT,
  decision_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_results (
  id INTEGER PRIMARY KEY,
  session_id INTEGER NOT NULL,
  actor TEXT NOT NULL,
  result TEXT NOT NULL,
  status TEXT NOT NULL,
  detail_json TEXT NOT NULL,
  lesson TEXT,
  created_at TEXT NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    return float(v)


def open_case(cursor_ts: str, human: dict, copilot: dict, mode: str = "adjie_vs_copilot") -> int:
    now = _now()
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO market_replay_sessions(symbol, grain, mode, cursor_ts, status, created_at)
            VALUES ('XAUUSDm', 'M5', ?, ?, 'LOCKED', ?)
            """,
            (mode, cursor_ts, now),
        )
        sid = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO human_predictions(
              session_id, asof_ts, direction, character, entry, sl, tp, reason, confidence_1_5, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                sid,
                cursor_ts,
                human["direction"],
                human.get("character"),
                _num(human.get("entry")),
                _num(human.get("sl")),
                _num(human.get("tp")),
                human.get("reason") or "",
                int(human.get("confidence") or 3),
                now,
            ),
        )
        sug = copilot.get("suggested") or {}
        conn.execute(
            """
            INSERT INTO copilot_predictions(
              session_id, asof_ts, action, setup_score, bias, reasons_json,
              suggested_entry, suggested_sl, suggested_tp, character, decision_json, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                sid,
                cursor_ts,
                copilot.get("action"),
                copilot.get("setup_score"),
                copilot.get("bias"),
                json.dumps(copilot.get("reasons_id") or [], ensure_ascii=False),
                _num(sug.get("entry")),
                _num(sug.get("sl")),
                _num(sug.get("tp")),
                copilot.get("lab_character"),
                json.dumps(copilot, default=str, ensure_ascii=False),
                now,
            ),
        )
        conn.commit()
    return sid


def save_results(session_id: int, human_result: dict, copilot_result: dict, lesson: str) -> None:
    now = _now()
    with connect() as conn:
        for actor, detail in (("human", human_result), ("copilot", copilot_result)):
            conn.execute(
                """
                INSERT INTO case_results(session_id, actor, result, status, detail_json, lesson, created_at)
                VALUES (?,?,?,?,?,?,?)
                """,
                (
                    session_id,
                    actor,
                    detail.get("result") or "NONE",
                    detail.get("status") or "",
                    json.dumps(detail, default=str, ensure_ascii=False),
                    lesson if actor == "human" else "",
                    now,
                ),
            )
        conn.execute(
            "UPDATE market_replay_sessions SET status='REVEALED' WHERE id=?",
            (session_id,),
        )
        conn.commit()
