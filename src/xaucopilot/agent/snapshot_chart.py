"""Save simple M5 chart snapshots for trade review (before entry / after exit)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from xaucopilot.config import ensure_data_dir
from xaucopilot.db.repo import connect, init_db


def _snap_dir() -> Path:
    d = ensure_data_dir() / "trade_snapshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_trade_snapshot(
    trade_id: int,
    *,
    kind: str,
    symbol: str,
    entry: float | None = None,
    sl: float | None = None,
    exit_price: float | None = None,
    side: str | None = None,
) -> str | None:
    """
    kind: 'entry' | 'exit'
    Returns relative/absolute path or None if matplotlib/bars unavailable.
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    init_db()
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT ts_utc, open, high, low, close FROM bars
            WHERE symbol=? AND tf='M5'
            ORDER BY ts_utc DESC LIMIT 80
            """,
            (symbol,),
        ).fetchall()
    if not rows:
        return None
    rows = list(reversed(rows))
    closes = [float(r["close"]) for r in rows]
    xs = list(range(len(closes)))

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(xs, closes, color="#1f4e79", linewidth=1.2, label="M5 close")
    if entry is not None:
        ax.axhline(entry, color="#2e7d32", linestyle="--", linewidth=1, label=f"entry {entry}")
    if sl is not None:
        ax.axhline(sl, color="#c62828", linestyle="--", linewidth=1, label=f"SL {sl}")
    if exit_price is not None:
        ax.axhline(exit_price, color="#6a1b9a", linestyle=":", linewidth=1, label=f"exit {exit_price}")
    ax.set_title(f"Trade #{trade_id} {kind} {symbol} {side or ''}".strip())
    ax.legend(loc="best", fontsize=8)
    ax.grid(True, alpha=0.3)
    path = _snap_dir() / f"trade_{trade_id}_{kind}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)
