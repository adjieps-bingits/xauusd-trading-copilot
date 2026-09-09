"""Shared paths + I/O for deployable pipeline stages."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from tpie.features import build_feature_matrix
from tpie.labels import add_reversal_labels
from tpie.utils import load_config

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW = PROJECT_ROOT / "data" / "raw" / "xauusd_m15.csv"
DEFAULT_BRONZE = PROJECT_ROOT / "data" / "bronze" / "xauusd_m15.parquet"
DEFAULT_SILVER = PROJECT_ROOT / "data" / "silver" / "features.parquet"
DEFAULT_GOLD = PROJECT_ROOT / "data" / "gold" / "dataset.parquet"
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "experiment.yaml"


def read_ohlcv(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"OHLCV not found: {path}")
    if path.suffix.lower() in {".parquet", ".pq"}:
        df = pd.read_parquet(path)
    else:
        # MT5 export often uses tab separators
        df = pd.read_csv(path, sep=None, engine="python")
        # If a single merged column slipped through, split on tab
        if len(df.columns) == 1 and "\t" in str(df.columns[0]):
            df = pd.read_csv(path, sep="\t")
    df.columns = [str(c).strip().lower() for c in df.columns]
    required = {"datetime", "open", "high", "low", "close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"OHLCV missing columns: {missing}; got {list(df.columns)}")
    if "volume" not in df.columns:
        df["volume"] = 0.0
    # MT5 format: 2026.09.07 08:30
    dt = (
        pd.to_datetime(df["datetime"], format="%Y.%m.%d %H:%M", utc=True, errors="coerce")
        .fillna(pd.to_datetime(df["datetime"], format="%Y.%m.%d %H:%M:%S", utc=True, errors="coerce"))
        .fillna(pd.to_datetime(df["datetime"], utc=True, errors="coerce"))
    )
    if dt.isna().all():
        raise ValueError("Failed to parse datetime column")
    df["datetime"] = dt
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["datetime", "open", "high", "low", "close"])
    df = df.drop_duplicates(subset=["datetime"], keep="last")
    return df.sort_values("datetime").reset_index(drop=True)


def write_frame(df: pd.DataFrame, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in {".parquet", ".pq"}:
        df.to_parquet(path, index=False)
    elif path.suffix.lower() == ".csv":
        df.to_csv(path, index=False)
    else:
        raise ValueError(f"Unsupported output format: {path.suffix}")
    return path


def build_dataset(
    ohlcv: pd.DataFrame,
    cfg: dict | None = None,
    families: list[str] | None = None,
) -> pd.DataFrame:
    cfg = cfg or load_config(str(DEFAULT_CONFIG))
    families = families or ["technical", "fibonacci", "cycle", "gann", "astrology"]
    feats = build_feature_matrix(ohlcv, cfg, families=families)
    return add_reversal_labels(feats, cfg)


def reality_gates(metrics: dict, cfg: dict) -> dict[str, bool]:
    return {
        "gate_stats_edge": metrics.get("profit_factor", 0) >= cfg["gates"]["min_profit_factor_oos"],
        "gate_drawdown": metrics.get("max_drawdown_pct", 100) <= cfg["gates"]["max_drawdown_pct"],
        "gate_shuffle": metrics.get("beats_shuffle", False)
        if cfg["gates"]["require_shuffle_beat_random"]
        else True,
    }


def parse_families(raw: str | None) -> list[str]:
    if not raw:
        return ["technical", "fibonacci", "cycle", "gann"]
    return [x.strip() for x in raw.split(",") if x.strip()]
