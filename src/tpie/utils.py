"""Shared math helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd


def angular_distance(a: np.ndarray | float, b: np.ndarray | float) -> np.ndarray | float:
    """Shortest arc distance on a circle [0, 180]."""
    diff = np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)) % 360.0
    return np.minimum(diff, 360.0 - diff)


def distance_to_aspect(angle: np.ndarray | float, aspect_deg: float) -> np.ndarray | float:
    """How far an angle is from a classic aspect (0/60/90/120/180)."""
    return np.abs(np.asarray(angle, dtype=float) - float(aspect_deg))


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    ranges = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    return true_range(high, low, close).rolling(period, min_periods=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def load_config(path: str | None = None) -> dict:
    from pathlib import Path
    import yaml

    if path is None:
        path = str(Path(__file__).resolve().parents[2] / "config" / "experiment.yaml")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
