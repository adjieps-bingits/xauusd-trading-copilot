"""SQLite helpers for Copilot."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from xaucopilot.config import db_path, ensure_data_dir, schema_path


def connect(path: Path | None = None) -> sqlite3.Connection:
    ensure_data_dir()
    p = path or db_path()
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: Path | None = None) -> Path:
    p = path or db_path()
    ensure_data_dir()
    sql = schema_path().read_text(encoding="utf-8")
    with connect(p) as conn:
        conn.executescript(sql)
        conn.commit()
    return p


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO meta(key, value, updated_at) VALUES(?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, value, now),
    )


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return None if row is None else str(row["value"])


def upsert_bars(
    conn: sqlite3.Connection,
    symbol: str,
    tf: str,
    df: pd.DataFrame,
) -> int:
    """df columns: datetime (UTC), open, high, low, close, volume; optional spread."""
    if df.empty:
        return 0
    now = datetime.now(timezone.utc).isoformat()
    rows: list[tuple[Any, ...]] = []
    has_spread = "spread" in df.columns
    for _, r in df.iterrows():
        ts = pd.Timestamp(r["datetime"])
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
        spread = float(r["spread"]) if has_spread and pd.notna(r.get("spread")) else None
        rows.append(
            (
                symbol,
                tf,
                ts.isoformat(),
                float(r["open"]),
                float(r["high"]),
                float(r["low"]),
                float(r["close"]),
                float(r["volume"]) if pd.notna(r.get("volume")) else None,
                spread,
                now,
            )
        )
    conn.executemany(
        """
        INSERT INTO bars(symbol, tf, ts_utc, open, high, low, close, tick_vol, spread_pts, ingested_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(symbol, tf, ts_utc) DO UPDATE SET
          open=excluded.open,
          high=excluded.high,
          low=excluded.low,
          close=excluded.close,
          tick_vol=excluded.tick_vol,
          spread_pts=COALESCE(excluded.spread_pts, bars.spread_pts),
          ingested_at=excluded.ingested_at
        """,
        rows,
    )
    return len(rows)


def bar_count(conn: sqlite3.Connection, symbol: str, tf: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM bars WHERE symbol=? AND tf=?",
        (symbol, tf),
    ).fetchone()
    return int(row["n"])


def latest_bar(conn: sqlite3.Connection, symbol: str, tf: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM bars WHERE symbol=? AND tf=? ORDER BY ts_utc DESC LIMIT 1",
        (symbol, tf),
    ).fetchone()
    return dict(row) if row else None
