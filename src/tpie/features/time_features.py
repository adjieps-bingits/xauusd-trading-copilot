"""Calendar + session time features."""

from __future__ import annotations

import pandas as pd


def add_time_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    sessions = cfg["time_features"]["sessions"]
    out = df.copy()
    dt = pd.to_datetime(out["datetime"], utc=True)
    out["hour"] = dt.dt.hour
    out["day_of_week"] = dt.dt.dayofweek
    out["day_of_month"] = dt.dt.day
    out["day_of_year"] = dt.dt.dayofyear
    out["month"] = dt.dt.month

    hour = out["hour"]
    for name, (start, end) in sessions.items():
        col = "session_overlap" if name == "overlap_london_ny" else f"session_{name}"
        out[col] = ((hour >= start) & (hour < end)).astype(int)
    return out
