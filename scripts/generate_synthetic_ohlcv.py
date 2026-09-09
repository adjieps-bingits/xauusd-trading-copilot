"""Generate synthetic XAUUSD M15 for pipeline smoke tests (NOT for research conclusions)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def make_synthetic_m15(n: int = 20_000, seed: int = 7) -> pd.DataFrame:
    """~200 trading days of M15 by default so local ablation/walk-forward can run."""
    rng = np.random.default_rng(seed)
    dt = pd.date_range("2020-01-01", periods=n, freq="15min", tz="UTC")
    rets = 0.00005 * rng.standard_normal(n) - 0.01 * np.sin(np.arange(n) / 96)
    close = 1800 * np.exp(np.cumsum(rets))
    noise = rng.uniform(0.2, 1.5, size=n)
    high = close + noise
    low = close - noise
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    return pd.DataFrame(
        {
            "datetime": dt,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": rng.integers(100, 1000, size=n),
        }
    )


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "data" / "raw" / "xauusd_m15_synthetic.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df = make_synthetic_m15()
    df.to_csv(out, index=False)
    print(f"Wrote {out} | rows={len(df)} | {df['datetime'].min()} -> {df['datetime'].max()}")
    print("NOTE: synthetic data is for pipeline smoke only, not trading conclusions.")
