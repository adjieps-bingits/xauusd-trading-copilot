"""Franz Framework persona — structural + no-leak smoke tests."""

from __future__ import annotations

import pandas as pd
import pytest

from strategies.personas import PERSONAS, get_persona
from strategies.personas.mtf_data import frames_mtf
from xaucopilot.lab.replay import tape_bounds

VALID_ACTIONS = {"EXECUTE", "WATCHLIST", "WAIT"}


def _mid_cursor() -> pd.Timestamp:
    start, end = tape_bounds()
    return pd.Timestamp(start) + (pd.Timestamp(end) - pd.Timestamp(start)) / 2


def test_registry_has_both_personas():
    assert "franz_framework" in PERSONAS
    assert "adjie_copilot" in PERSONAS


def test_unknown_persona_raises():
    with pytest.raises(ValueError):
        get_persona("does_not_exist")


def test_franz_decision_contract():
    cursor = _mid_cursor()
    dec = get_persona("franz_framework").decide(cursor)
    for key in (
        "strategy",
        "market_regime",
        "weapon",
        "bias",
        "action",
        "entry_zone",
        "stop_zone",
        "target_zone",
        "confidence_score",
        "reasoning",
        "invalid_condition",
    ):
        assert key in dec
    assert dec["action"] in VALID_ACTIONS
    assert 0 <= dec["confidence_score"] <= 100


def test_adjie_baseline_decision_contract():
    cursor = _mid_cursor()
    dec = get_persona("adjie_copilot").decide(cursor)
    assert dec["action"] in VALID_ACTIONS
    assert dec["strategy"] == "Adjie Copilot Baseline"


def test_mtf_frames_never_leak_future():
    cursor = _mid_cursor()
    frames = frames_mtf(cursor)
    assert set(frames.keys()) == {"W1", "D1", "H4", "H1", "M30", "M15", "M5"}
    for tf, df in frames.items():
        if df is not None and len(df):
            assert pd.Timestamp(df["datetime"].max()) <= cursor, f"leak on {tf}"
