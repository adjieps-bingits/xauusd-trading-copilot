"""Tests for split resolution and simple analysis."""

from __future__ import annotations

import pandas as pd

from tpie.analyze import analyze_ablation
from tpie.models.ablation import chronological_split
from tpie.splits import resolve_split_bounds
from tpie.utils import load_config


def test_resolve_today_test_end():
    cfg = load_config()
    bounds = resolve_split_bounds(cfg)
    assert bounds["train_end"].year == 2023
    assert bounds["valid_end"].year == 2025
    assert bounds["test_end"] >= bounds["valid_end"]


def test_calendar_split_real_range():
    cfg = load_config()
    cfg = {**cfg, "splits": {**cfg["splits"], "allow_ratio_fallback": False}}
    dt = pd.date_range("2016-01-01", "2026-09-01", freq="D", tz="UTC")
    df = pd.DataFrame({"datetime": dt, "close": range(len(dt))})
    splits = chronological_split(df, cfg)
    assert len(splits["train"]) > 0
    assert len(splits["valid"]) > 0
    assert len(splits["test"]) > 0
    assert splits["test"]["datetime"].min() > pd.Timestamp("2025-12-31", tz="UTC")


def test_analyze_ablation_delta():
    df = pd.DataFrame(
        [
            {"model": "A", "split": "test", "auc": 0.55, "accuracy": 0.54, "precision": 0.5, "n_features": 10},
            {"model": "C", "split": "test", "auc": 0.58, "accuracy": 0.56, "precision": 0.52, "n_features": 20},
            {"model": "A", "split": "valid", "auc": 0.56, "accuracy": 0.55, "precision": 0.5, "n_features": 10},
            {"model": "C", "split": "valid", "auc": 0.59, "accuracy": 0.57, "precision": 0.53, "n_features": 20},
        ]
    )
    out = analyze_ablation(df)
    assert out["ok"]
    assert out["best_model"] == "C"
