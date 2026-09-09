"""Experimental Gann-inspired features — subject to ablation trash-bin.

These are NOT claims that Square of 9 predicts gold.
They are hypotheses encoded as numbers for statistical testing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_gann_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    g = cfg["gann"]
    step = float(g["square_step"])
    out = df.copy()
    price = out["close"]

    # Position within a fixed price modulus (proxy for "angle" buckets)
    out["price_mod_45"] = np.mod(price, step)
    nearest = step * np.round(price / step)
    out["dist_gann_level_atr"] = (price - nearest).abs() / out["atr"]

    # Bars since cycle boundaries (fixed bar periods — pure time rhythm)
    idx = np.arange(len(out))
    for bars in g["time_cycle_bars"]:
        b = int(bars)
        out[f"bars_from_cycle_{b}"] = idx % b
    return out
