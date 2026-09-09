"""Tiny smoke: Option A first-hit label semantics (no research evidence)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.labels.reversal import add_reversal_labels  # noqa: E402


def _cfg(**overrides):
    base = {
        "label": {
            "semantics_version": "first_hit_v1",
            "horizon_bars": 4,
            "atr_multiple": 1.0,
            "approach_bars": 1,
            "approach_min_atr": 0.0,
            "label_flat_approach": False,
            "mode": "first_touch",
            "neither_hit": "exclude",
            "dual_hit_same_bar": "exclude",
        }
    }
    base["label"].update(overrides)
    return base


def main() -> None:
    # 8 bars: t=2 has up-approach (close rose). ATR=1 everywhere.
    n = 10
    close = np.array([100.0, 100.0, 101.0, 101.0, 101.0, 101.0, 101.0, 101.0, 101.0, 101.0])
    high = close.copy()
    low = close.copy()
    # From t=2 (close=101): DOWN hits 1.0 ATR first at bar 3, then UP later
    high[3] = 101.2
    low[3] = 100.0  # down 1.0 from 101 → thr hit DOWN first
    high[4] = 103.0
    low[4] = 100.5
    # t=5: neither within remaining usable path — build separate case below
    atr = np.ones(n)
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC"),
            "open": close,
            "high": high,
            "low": low,
            "close": close,
            "atr": atr,
        }
    )
    out = add_reversal_labels(df, _cfg())
    # t=2: approach up, DOWN first → reversal 1
    assert out.loc[2, "y_reversal"] == 1.0, out.loc[2, ["y_reversal", "first_hit_dir"]]
    assert out.loc[2, "first_hit_dir"] == -1

    # Same-bar both: high and low both breach on bar k
    close2 = np.full(n, 100.0)
    close2[2] = 101.0  # up approach
    high2 = close2.copy()
    low2 = close2.copy()
    high2[3] = 102.0  # +1 ATR
    low2[3] = 100.0  # -1 ATR same bar
    df2 = pd.DataFrame(
        {
            "datetime": df["datetime"],
            "open": close2,
            "high": high2,
            "low": low2,
            "close": close2,
            "atr": atr,
        }
    )
    out2 = add_reversal_labels(df2, _cfg())
    assert bool(out2.loc[2, "label_ambiguous"]) is True
    assert np.isnan(out2.loc[2, "y_reversal"]), "same-bar dual hit must exclude"

    # Neither hit → NaN (price stays near 101; excursions < 1 ATR)
    close3 = np.full(n, 101.0)
    close3[0] = 100.0
    close3[1] = 100.0  # approach into 101 at t=2
    high3 = close3 + 0.2
    low3 = close3 - 0.2
    df3 = pd.DataFrame(
        {
            "datetime": df["datetime"],
            "open": close3,
            "high": high3,
            "low": low3,
            "close": close3,
            "atr": atr,
        }
    )
    out3 = add_reversal_labels(df3, _cfg())
    assert out3.loc[2, "first_hit_dir"] == 0
    assert np.isnan(out3.loc[2, "y_reversal"]), "neither must exclude"

    # Continuation: UP hits first after up-approach → y_reversal=0
    close4 = np.full(n, 100.0)
    close4[2] = 101.0
    high4 = close4.copy()
    low4 = close4.copy()
    high4[3] = 102.5  # UP first (+1.5 ATR)
    low4[3] = 100.6  # down only 0.4 ATR same bar — not a hit
    low4[5] = 99.0  # DOWN later
    df4 = pd.DataFrame(
        {
            "datetime": df["datetime"],
            "open": close4,
            "high": high4,
            "low": low4,
            "close": close4,
            "atr": atr,
        }
    )
    out4 = add_reversal_labels(df4, _cfg())
    assert out4.loc[2, "first_hit_dir"] == 1
    assert out4.loc[2, "y_reversal"] == 0.0

    print("first_hit smoke PASS")


if __name__ == "__main__":
    main()
