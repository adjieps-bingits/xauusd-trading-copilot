"""Historical replay tape. Not the live database. No orders."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from xaucopilot import PROJECT_ROOT

RAW_M1 = PROJECT_ROOT / "data" / "raw" / "XAUUSDm_M1_2015_2026.csv"
LAB_DIR = PROJECT_ROOT / "data" / "lab"
# Broker history before this is daily or sparse, not M1.
M1_USABLE_FROM = pd.Timestamp("2017-05-01 00:00:00")
RULES = {
    "M5": "5min",
    "M15": "15min",
    "H1": "1h",
    "H4": "4h",
}


def load_usable_m1(path: Path | None = None) -> pd.DataFrame:
    """Load Exness XAUUSDm M1. Newest-first CSV is sorted oldest-first. Pre-M1 years dropped."""
    path = path or RAW_M1
    df = pd.read_csv(path)
    df["datetime"] = pd.to_datetime(df["datetime"], format="%Y.%m.%d %H:%M")
    df = df.sort_values("datetime").drop_duplicates("datetime")
    df = df[df["datetime"] >= M1_USABLE_FROM].reset_index(drop=True)
    df["symbol"] = "XAUUSDm"
    df["source_tz"] = "UTC"
    return df


def resample_closed(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    """
    Right-labeled, closed-right buckets.
    A bar timestamp is its close time. Drop the unfinished tail bucket.
    Empty weekend bins are dropped.
    """
    x = m1.set_index("datetime").sort_index()
    last = x.index.max()
    out = x.resample(rule, label="right", closed="right").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "tick_volume": "sum",
            "spread": "median",
        }
    )
    out = out.dropna(subset=["open", "high", "low", "close"])
    out = out[out.index <= last]
    out = out.reset_index()
    return out


def write_tape(m1: pd.DataFrame | None = None, out_dir: Path | None = None) -> dict:
    m1 = load_usable_m1() if m1 is None else m1
    out_dir = out_dir or LAB_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    m1_path = out_dir / "xauusdm_m1.parquet"
    m1.to_parquet(m1_path, index=False)
    frames = {"M1": m1_path}
    counts = {"M1": int(len(m1))}
    for name, rule in RULES.items():
        bars = resample_closed(m1, rule)
        dest = out_dir / f"xauusdm_{name.lower()}.parquet"
        bars.to_parquet(dest, index=False)
        frames[name] = dest
        counts[name] = int(len(bars))
    meta = {
        "symbol": "XAUUSDm",
        "broker": "exness",
        "clock": "UTC assumed from export vs session clock; confirm before session studies",
        "usable_from": str(M1_USABLE_FROM),
        "start": str(m1["datetime"].min()),
        "end": str(m1["datetime"].max()),
        "counts": counts,
        "resample": "label=right closed=right; timestamp is bar close; incomplete tail dropped",
        "spread": "MT5 points as exported. Do not convert to USD until point size is confirmed on the symbol.",
        "real_volume": "always 0 in this export; use tick_volume",
        "dropped": "2015-01-01 through 2017-04-30 are daily or sparse, not a scalp tape",
        "live_db": "not written; lab tape is separate from copilot.db",
    }
    (out_dir / "tape_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta
