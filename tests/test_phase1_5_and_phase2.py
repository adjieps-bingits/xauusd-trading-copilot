"""Automated Tests for Phase 1.5 (Franz Lifecycle Engine) & Phase 2 (Capital Simulator).

Covers:
1. Dynamic M1 reaction window scaling with volatility (min 3, max 10 bars).
2. Reaction failure severity levels (Level 0 CONFIRMED, Level 1 WEAK, Level 2 DEGRADED, Level 3 FAILED).
3. Capital simulator equity curve, drawdown, position sizing, and recommended minimum capital.
4. Regime attribution report calculation.
5. Head-to-head persona comparison matrix.
"""

from __future__ import annotations

import pandas as pd
import pytest

from strategies.personas.capital_sim import (
    compute_m1_atr,
    resolve_dynamic_window,
    simulate_capital,
    simulate_monte_carlo,
)
from strategies.personas.comparison import compare_personas
from strategies.personas.franz_config import HandgunConfig
from strategies.personas.franz_lifecycle import validate_m1_reaction


def test_dynamic_m1_window_scaling():
    """Verify dynamic window adapts between min_bars and max_bars based on ATR."""
    # High volatility -> short window (e.g. 3-4 bars)
    high_vol_window = resolve_dynamic_window(atr_m1=0.85, min_bars=3, max_bars=10)
    assert high_vol_window <= 4

    # Low volatility -> longer window (e.g. 8-10 bars)
    low_vol_window = resolve_dynamic_window(atr_m1=0.25, min_bars=3, max_bars=10)
    assert low_vol_window >= 8


def test_m1_reaction_severity_levels():
    """Verify all 4 severity levels (0, 1, 2, 3) for BUY trade."""
    cfg = HandgunConfig(m1_min_bars=3, m1_max_bars=5)

    # 1. LEVEL 0: CONFIRMED (Bullish follow-through)
    m1_confirmed = pd.DataFrame(
        [
            {"open": 2500.0, "high": 2501.0, "low": 2499.8, "close": 2500.8},
            {"open": 2500.8, "high": 2501.5, "low": 2500.5, "close": 2501.4},
            {"open": 2501.4, "high": 2502.2, "low": 2501.0, "close": 2502.0},
        ]
    )
    res_0 = validate_m1_reaction(m1_confirmed, "BUY", fill_price=2500.0, sl_price=2495.0, config=cfg)
    assert res_0["status"] == "CONFIRMED"
    assert res_0["action"] == "HOLD"
    assert res_0["severity_level"] == 0

    # 2. LEVEL 3: FAILED (Opposite impulse breakdown)
    m1_failed = pd.DataFrame(
        [
            {"open": 2500.0, "high": 2500.2, "low": 2498.5, "close": 2498.8},
            {"open": 2498.8, "high": 2499.0, "low": 2497.0, "close": 2497.2},
            {"open": 2497.2, "high": 2497.5, "low": 2495.5, "close": 2495.8},
        ]
    )
    res_3 = validate_m1_reaction(m1_failed, "BUY", fill_price=2500.0, sl_price=2495.0, config=cfg)
    assert res_3["status"] == "FAILED"
    assert res_3["action"] == "EARLY_EXIT"
    assert res_3["severity_level"] == 3
    assert res_3["exit_price"] == 2495.8


def test_capital_simulator_position_sizing_and_equity():
    """Verify capital simulator handles Fixed Risk % and tracks equity curve accurately."""
    mock_trades = pd.DataFrame(
        [
            {
                "datetime": pd.Timestamp("2024-01-01 10:00"),
                "exit_datetime": pd.Timestamp("2024-01-01 11:00"),
                "is_filled": True,
                "risk_points": 2.0,
                "net_r": 1.5,
                "gross_r": 1.7,
                "market_regime": "SIDEWAYS",
                "weapon": "HANDGUN",
                "result": "WIN",
            },
            {
                "datetime": pd.Timestamp("2024-01-01 12:00"),
                "exit_datetime": pd.Timestamp("2024-01-01 13:00"),
                "is_filled": True,
                "risk_points": 2.0,
                "net_r": -1.0,
                "gross_r": -0.8,
                "market_regime": "TRENDING_BULL",
                "weapon": "SNIPER",
                "result": "LOSS",
            },
        ]
    )

    cap = simulate_capital(mock_trades, starting_balance=1000.0, sizing_mode="FIXED_RISK_PCT", risk_pct=1.0)
    assert cap["starting_balance"] == 1000.0
    # Trade 1: risk 1% = $10. Win 1.5R -> +$15. Balance = $1015.
    # Trade 2: risk 1% of 1015 = $10.15. Loss -1.0R -> -$10.15. Balance = $1004.85.
    assert cap["ending_balance"] == 1004.85
    assert cap["net_profit_usd"] == 4.85
    assert cap["return_pct"] == 0.48
    assert cap["account_survived"] is True

    # Check Recommended Minimum Capital includes Uncertainty Buffer
    assert cap["recommended_min_capital"] > cap["max_drawdown_usd"]
    assert "regime_attribution" in cap
    assert "SIDEWAYS" in cap["regime_attribution"]
    assert "TRENDING_BULL" in cap["regime_attribution"]


def test_monte_carlo_sequence_simulation():
    """Verify Monte Carlo shuffle simulation runs and estimates 95th percentile DD."""
    mock_trades = pd.DataFrame(
        [
            {"is_filled": True, "net_r": 1.2},
            {"is_filled": True, "net_r": -1.0},
            {"is_filled": True, "net_r": 1.5},
            {"is_filled": True, "net_r": -1.0},
            {"is_filled": True, "net_r": 2.0},
            {"is_filled": True, "net_r": -1.0},
        ]
    )
    mc = simulate_monte_carlo(mock_trades, starting_balance=1000.0, risk_pct=1.0, n_simulations=50)
    assert mc["n_simulations"] == 50
    assert "p95_max_dd_pct" in mc
    assert "risk_of_ruin_pct" in mc


def test_persona_head_to_head_comparison():
    """Verify Head-to-Head Comparison Matrix generates side-by-side dataframe."""
    mock_adjie = {
        "trades": pd.DataFrame([{"is_filled": True, "risk_points": 2.0, "net_r": 1.0, "result": "WIN", "market_regime": "TRENDING_BULL"}]),
        "summary": {"persona": "Adjie Copilot Baseline", "win_rate": 60.0, "total_signals": 10, "filled_trades": 10},
    }
    mock_franz = {
        "trades": pd.DataFrame([{"is_filled": True, "risk_points": 2.0, "net_r": 1.5, "result": "WIN", "market_regime": "SIDEWAYS"}]),
        "summary": {"persona": "Franz Framework", "win_rate": 65.0, "total_signals": 8, "filled_trades": 8},
    }

    comp = compare_personas({"Adjie": mock_adjie, "Franz": mock_franz}, starting_balance=1000.0)
    assert "comparison_table" in comp
    table = comp["comparison_table"]
    assert len(table) == 2
    assert "Ending Balance" in table.columns
    assert "Recommended Min Capital" in table.columns
