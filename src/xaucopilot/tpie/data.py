"""Load OHLCV frames from Copilot SQLite bars."""

from __future__ import annotations

import sqlite3

import pandas as pd

from xaucopilot.db.repo import connect, get_meta


def load_tf(conn: sqlite3.Connection, symbol: str, tf: str, limit: int = 500) -> pd.DataFrame:
    rows = conn.execute(
        """
        SELECT ts_utc, open, high, low, close, tick_vol AS volume
        FROM bars
        WHERE symbol=? AND tf=?
        ORDER BY ts_utc DESC
        LIMIT ?
        """,
        (symbol, tf, int(limit)),
    ).fetchall()
    if not rows:
        return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])
    df = pd.DataFrame([dict(r) for r in rows])
    df["datetime"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df.drop(columns=["ts_utc"]).sort_values("datetime").reset_index(drop=True)
    return df


def resolve_symbol(conn: sqlite3.Connection) -> str:
    return get_meta(conn, "symbol") or "XAUUSD"


def load_market(conn: sqlite3.Connection | None = None) -> tuple[str, dict[str, pd.DataFrame]]:
    own = conn is None
    c = connect() if own else conn
    try:
        symbol = resolve_symbol(c)
        frames = {
            "H4": load_tf(c, symbol, "H4", 300),
            "H1": load_tf(c, symbol, "H1", 400),
            "M15": load_tf(c, symbol, "M15", 500),
            "M5": load_tf(c, symbol, "M5", 500),
        }
        return symbol, frames
    finally:
        if own:
            c.close()
