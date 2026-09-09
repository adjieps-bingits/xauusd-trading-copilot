"""Smoke-test skyfield planet backend."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.features.astro import compute_planet_frame  # noqa: E402


def main() -> None:
    idx = pd.RangeIndex(3)
    dt = pd.Series(
        pd.to_datetime(["2020-01-01", "2020-01-02", "2020-06-01"], utc=True),
        index=idx,
    )
    df = compute_planet_frame(dt, ["sun", "moon", "mercury"])
    print(df.round(2))
    print("ok")


if __name__ == "__main__":
    main()
