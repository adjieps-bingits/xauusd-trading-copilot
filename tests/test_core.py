"""Unit tests for core math — run without market data or Swiss Ephemeris."""

from __future__ import annotations

import numpy as np
import pandas as pd

from tpie.labels.reversal import add_reversal_labels
from tpie.utils import angular_distance, load_config


def test_angular_distance_square():
    assert float(angular_distance(0, 90)) == 90
    assert float(angular_distance(10, 350)) == 20
    assert float(angular_distance(0, 180)) == 180
    assert float(angular_distance(1, 359)) == 2


def test_reversal_label_opposing_move():
    n = 40
    # Climb then dump after bar 20
    close = np.concatenate([np.linspace(100, 110, 20), np.linspace(110, 100, 20)])
    high = close + 0.5
    low = close - 0.5
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2020-01-01", periods=n, freq="15min", tz="UTC"),
            "open": close,
            "high": high,
            "low": low,
            "close": close,
            "volume": 1.0,
            "atr": np.full(n, 1.0),
        }
    )
    cfg = load_config()
    cfg["label"]["horizon_bars"] = 8
    cfg["label"]["approach_bars"] = 4
    cfg["label"]["atr_multiple"] = 0.5
    cfg["label"]["approach_min_atr"] = 0.1
    cfg["label"]["label_flat_approach"] = False
    out = add_reversal_labels(df, cfg)
    # Around the peak, up-approach should get downside reversal labels
    assert out["y_reversal"].iloc[18:22].fillna(0).sum() >= 1
