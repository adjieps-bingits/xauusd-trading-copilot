"""Tiny smoke: label-horizon purge uses bar timestamps, not wall-clock only."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.models.ablation import apply_label_horizon_purge  # noqa: E402


def main() -> None:
    # Fri 16:00, Fri 16:15, ..., then jump to Mon 00:00 (gap)
    times = pd.to_datetime(
        [
            "2024-01-05 16:00",
            "2024-01-05 16:15",
            "2024-01-05 16:30",
            "2024-01-05 16:45",
            "2024-01-08 00:00",  # Monday after weekend
            "2024-01-08 00:15",
        ],
        utc=True,
    )
    df = pd.DataFrame({"datetime": times, "x": range(len(times))})
    train_end = pd.Timestamp("2024-01-05 23:59", tz="UTC")
    era = pd.to_datetime(df["datetime"], utc=True) <= train_end
    # horizon=2 bars: row0 ends at Fri 16:30 (in train); row2 ends at Mon 00:00 (> train_end) → drop
    purged = apply_label_horizon_purge(df, era.to_numpy(), train_end, horizon_bars=2)
    kept = set(purged["datetime"].astype(str))
    assert "2024-01-05 16:00:00+00:00" in kept
    assert "2024-01-05 16:30:00+00:00" not in kept  # +2 bars lands Monday
    print("purge smoke PASS", purged[["datetime"]].to_string(index=False))


if __name__ == "__main__":
    main()
