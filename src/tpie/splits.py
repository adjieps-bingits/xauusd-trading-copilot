"""Resolve experiment split dates (supports test_end: today)."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd


def resolve_split_bounds(cfg: dict) -> dict[str, pd.Timestamp]:
    splits = cfg["splits"]
    train_end = pd.Timestamp(splits["train_end"], tz="UTC")
    valid_end = pd.Timestamp(splits["valid_end"], tz="UTC")
    raw_test = str(splits.get("test_end", "today")).strip().lower()
    if raw_test in {"today", "now"}:
        test_end = pd.Timestamp(datetime.now(timezone.utc).date(), tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    else:
        # include the full calendar day of test_end
        test_end = pd.Timestamp(splits["test_end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
    return {"train_end": train_end, "valid_end": valid_end, "test_end": test_end}
