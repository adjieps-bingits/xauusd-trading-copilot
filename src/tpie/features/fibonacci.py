"""Fibonacci distance features (continuous, ATR-normalized)."""

from __future__ import annotations

import pandas as pd


_LEVEL_NAME = {
    0.236: "236",
    0.382: "382",
    0.5: "500",
    0.618: "618",
    0.786: "786",
}


def add_fibonacci_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    fcfg = cfg["fibonacci"]
    n = int(fcfg["swing_lookback"])
    out = df.copy()
    swing_high = out["high"].rolling(n).max()
    swing_low = out["low"].rolling(n).min()
    rng = (swing_high - swing_low).replace(0, pd.NA)
    out["swing_high"] = swing_high
    out["swing_low"] = swing_low

    for lvl in fcfg["levels"]:
        price = swing_high - float(lvl) * rng  # retracement from high
        key = _LEVEL_NAME[float(lvl)]
        out[f"fib_{key}"] = price
        out[f"dist_fib_{key}_atr"] = (out["close"] - price).abs() / out["atr"]
    return out
