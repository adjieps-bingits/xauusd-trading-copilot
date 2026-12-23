"""Multi-timeframe causal frames for the Franz Framework persona.

Weekly / Daily / M30 are derived from the existing Lab tape (H1 -> W1/D1,
M15 -> M30) using the same closed-right resample convention as
`xaucopilot.lab.tape`. OHLC aggregation stays exact because open=first,
high=max, low=min, close=last are all associative — resampling H1 to D1
gives identical bars to resampling the raw M1 tape directly, at a fraction
of the cost.

Native M5 / M15 / H1 / H4 frames are served by the existing, unmodified
`xaucopilot.lab.replay` causal loader. This module does not duplicate that
logic, it only extends it with two more synthetic timeframes.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import pandas as pd

# Reuse the Lab's own private tape loader/cache — same one xaucopilot.lab.replay
# already uses internally. No new tape files are written; the live Copilot
# database (data/copilot/copilot.db) is never touched.
from xaucopilot.lab.replay import _load, bars_asof

MTF_LIMITS: dict[str, int] = {
    "W1": 104,  # ~2 years of weekly bars
    "D1": 250,  # ~1 year of daily bars
    "H4": 300,
    "H1": 400,
    "M30": 300,
    "M15": 500,
    "M5": 500,
}

_NATIVE_TFS = ("H4", "H1", "M15", "M5")
_SYNTHETIC_RULES = {"D1": ("H1", "1D"), "W1": ("H1", "1W"), "M30": ("M15", "30min")}


def _resample_right(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    x = df.set_index("datetime").sort_index()
    out = x.resample(rule, label="right", closed="right").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    return out.dropna(subset=["open", "high", "low", "close"]).reset_index()


@lru_cache(maxsize=4)
def _synthetic_full(tf: str) -> pd.DataFrame:
    base_tf, rule = _SYNTHETIC_RULES[tf]
    return _resample_right(_load(base_tf), rule)


def _asof_slice(df: pd.DataFrame, cursor: pd.Timestamp, limit: int) -> pd.DataFrame:
    idx = int(df["datetime"].searchsorted(cursor, side="right"))
    start = max(0, idx - limit)
    out = df.iloc[start:idx].reset_index(drop=True)
    if not out.empty and pd.Timestamp(out["datetime"].max()) > cursor:
        raise RuntimeError("leak: synthetic frame includes a bar after the cursor")
    return out


def frames_mtf(cursor: pd.Timestamp) -> dict[str, Any]:
    """W1/D1/H4/H1/M30/M15/M5 causal frames at/before cursor. No future bars."""
    cursor = pd.Timestamp(cursor)
    out = {tf: bars_asof(tf, cursor, MTF_LIMITS[tf]) for tf in _NATIVE_TFS}
    for tf in _SYNTHETIC_RULES:
        out[tf] = _asof_slice(_synthetic_full(tf), cursor, MTF_LIMITS[tf])
    return out
