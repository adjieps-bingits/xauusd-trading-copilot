"""Smoke: barrier_v1 TP/SL first-hit."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.labels.barrier import add_barrier_labels  # noqa: E402


def main() -> None:
    n = 20
    close = np.full(n, 100.0)
    high = close.copy()
    low = close.copy()
    # t=2: down-approach (close rose from flat... need approach_dir column set)
    atr = np.ones(n)
    # long fade setup: approach_dir=-1 at t=2, TP at +1.5, SL at -1.0
    high[3] = 101.6  # TP for long
    low[3] = 99.8
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC"),
            "open": close,
            "high": high,
            "low": low,
            "close": close,
            "atr": atr,
            "approach_dir": np.zeros(n),
        }
    )
    df.loc[2, "approach_dir"] = -1  # down approach → long fade
    cfg = {
        "barrier": {
            "enabled": True,
            "sl_atr": 1.0,
            "tp_atr": 1.5,
            "max_hold_bars": 8,
            "side_mode": "fade",
            "same_bar": "sl_first",
            "neither": "exclude",
        }
    }
    out = add_barrier_labels(df, cfg)
    assert out.loc[2, "y_barrier_win"] == 1.0, out.loc[2]

    # SL first for short (approach up)
    df2 = df.copy()
    df2["approach_dir"] = 0
    df2.loc[2, "approach_dir"] = 1
    df2.loc[3, "high"] = 101.2  # SL for short
    df2.loc[3, "low"] = 99.0
    out2 = add_barrier_labels(df2, cfg)
    assert out2.loc[2, "y_barrier_win"] == 0.0

    print("barrier smoke PASS")


if __name__ == "__main__":
    main()
