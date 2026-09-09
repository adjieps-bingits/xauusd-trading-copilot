"""MT5 → DataFrame helpers for Copilot (multi-TF). Reuses tpie.mt5_data connection."""

from __future__ import annotations

import pandas as pd

from tpie.mt5_data import _import_mt5, rates_to_df
from xaucopilot.config import LOOKBACK, MT5_TF_NAME


def mt5_tf(name: str):
    mt5 = _import_mt5()
    attr = MT5_TF_NAME[name]
    return getattr(mt5, attr)


def fetch_tf(symbol: str, tf: str, bars: int | None = None) -> pd.DataFrame:
    mt5 = _import_mt5()
    n = int(bars if bars is not None else LOOKBACK.get(tf, 500))
    rates = mt5.copy_rates_from_pos(symbol, mt5_tf(tf), 0, n)
    df = rates_to_df(rates)
    if df.empty:
        return df
    # attach last known symbol spread (points) as constant column for latest health
    info = mt5.symbol_info(symbol)
    if info is not None and hasattr(info, "spread"):
        df["spread"] = float(info.spread)
    return df


def fetch_all_tfs(symbol: str, tfs: list[str] | None = None) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    for tf in tfs or list(LOOKBACK.keys()):
        out[tf] = fetch_tf(symbol, tf)
    return out
