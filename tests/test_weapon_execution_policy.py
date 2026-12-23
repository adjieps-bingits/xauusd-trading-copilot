"""Weapon-Based Execution Policy & Trade Intent Verification Tests.

Test Case 1: Franz HANDGUN bounce scenario
- Intent: reaction_capture
- Execution Policy: NEXT_BAR_MARKET
- Expected: signal at bar i -> trigger valid -> fills immediately on bar i+1 open -> fast scalp exit.

Test Case 2: Franz SNIPER pullback scenario
- Intent: trend_capture
- Execution Policy: PATIENT_LIMIT
- Expected: signal at bar i -> pending limit placed -> patient fill or cancel/expire.
"""

from __future__ import annotations

import pandas as pd
import pytest

from strategies.personas import get_persona
from strategies.personas.franz_config import FranzConfig, HandgunConfig, SniperConfig
from strategies.personas.franz_persona import FranzPersona
from strategies.personas.runner import run_replay
from xaucopilot.lab.replay import tape_bounds


def test_handgun_intent_and_policy_metadata():
    """Verify Franz HANDGUN produces reaction_capture intent and NEXT_BAR_MARKET policy."""
    persona = FranzPersona()
    assert persona.config.handgun.intent == "reaction_capture"
    assert persona.config.handgun.execution_policy == "NEXT_BAR_MARKET"
    assert persona.config.handgun.exit_model == "SCALP"


def test_sniper_intent_and_policy_metadata():
    """Verify Franz SNIPER produces trend_capture intent and PATIENT_LIMIT policy."""
    persona = FranzPersona()
    assert persona.config.sniper.intent == "trend_capture"
    assert persona.config.sniper.execution_policy == "PATIENT_LIMIT"
    assert persona.config.sniper.exit_model == "RUNNER"


def test_handgun_next_bar_fill_behavior():
    """Verify HANDGUN trades fill immediately on next bar open without waiting in pending queue."""
    start, end = tape_bounds()
    test_end = pd.Timestamp(end) - pd.Timedelta(days=2)
    test_start = test_end - pd.Timedelta(days=14)

    res = run_replay("franz_framework", start_date=test_start, end_date=test_end, horizon_bars=48)
    trades = res["trades"]
    if not trades.empty:
        handgun_trades = trades.loc[trades["weapon"] == "HANDGUN"]
        if not handgun_trades.empty:
            for _, row in handgun_trades.iterrows():
                assert row["execution_policy"] == "NEXT_BAR_MARKET"
                assert row["trade_intent"] == "reaction_capture"
                if row["is_filled"]:
                    # Handgun fills immediately on the very next bar (bars_pending == 1)
                    assert row["bars_pending"] == 1


def test_sniper_patient_limit_behavior():
    """Verify SNIPER trades use PATIENT_LIMIT and can wait in pending queue."""
    start, end = tape_bounds()
    test_end = pd.Timestamp(end) - pd.Timedelta(days=2)
    test_start = test_end - pd.Timedelta(days=14)

    res = run_replay("franz_framework", start_date=test_start, end_date=test_end, horizon_bars=48)
    trades = res["trades"]
    if not trades.empty:
        sniper_trades = trades.loc[trades["weapon"] == "SNIPER"]
        if not sniper_trades.empty:
            for _, row in sniper_trades.iterrows():
                assert row["execution_policy"] == "PATIENT_LIMIT"
                assert row["trade_intent"] == "trend_capture"
                assert row["exit_model"] == "RUNNER"


def test_backward_compatibility_adjie():
    """Verify Adjie Baseline continues to function with full metadata compatibility."""
    adjie = get_persona("adjie_copilot")
    start, end = tape_bounds()
    cursor = pd.Timestamp(start) + pd.Timedelta(days=30)
    dec = adjie.decide(cursor)
    assert dec["strategy"] == "Adjie Copilot Baseline"
    assert dec["trade_intent"] == "pullback_scalp"
    assert dec["execution_policy"] == "PATIENT_LIMIT"
    assert dec["exit_model"] == "SCALP"
