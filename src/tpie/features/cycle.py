"""Statistical cycle / lag features (start simple)."""

from __future__ import annotations

import pandas as pd


def add_cycle_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    lags = cfg["cycle"]["lags"]
    out = df.copy()
    ret = out["close"].pct_change()
    for lag in lags:
        out[f"ret_lag_{lag}"] = ret.shift(int(lag))
    out["vol_lag_16"] = ret.rolling(16).std().shift(1)
    out["vol_lag_96"] = ret.rolling(96).std().shift(1)
    return out
