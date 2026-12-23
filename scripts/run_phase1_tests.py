"""Phase 1 Stabilization Test Runner (Standard Library unittest).

Runs without requiring third-party test runners.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd

from strategies.personas import PERSONAS, get_persona
from strategies.personas.franz_config import FranzConfig, HandgunConfig, SniperConfig
from strategies.personas.franz_persona import FranzPersona
from strategies.personas.franz_report import build_report
from strategies.personas.mtf_data import frames_mtf
from strategies.personas.runner import run_replay
from xaucopilot.agent.costs import fill_prices
from xaucopilot.lab.replay import tape_bounds


def test_1_registry():
    assert "franz_framework" in PERSONAS
    assert "adjie_copilot" in PERSONAS
    print("[PASS] Test 1: Personas registered.")


def test_2_franz_config_and_weapon():
    custom_cfg = FranzConfig(
        config_version="FRANZ_CUSTOM_TEST",
        handgun=HandgunConfig(target_r=1.2, max_target_rr=1.4, expiry_pending_bars=5),
        sniper=SniperConfig(target_r=2.8, max_target_rr=3.5, partial_exit_r=1.2),
    )
    persona = FranzPersona(config=custom_cfg)
    assert persona.config.config_version == "FRANZ_CUSTOM_TEST"
    assert persona.config.handgun.target_r == 1.2
    assert persona.config.sniper.target_r == 2.8
    print("[PASS] Test 2: Franz configurable weapon identity.")


def test_3_cost_fill():
    mid = 2500.0
    spread = 0.30
    buy_fill = fill_prices("BUY", mid, spread)
    sell_fill = fill_prices("SELL", mid, spread)
    assert buy_fill["entry_fill"] == 2500.15
    assert sell_fill["entry_fill"] == 2499.85
    print("[PASS] Test 3: Cost model fill prices.")


def test_4_unresolved_isolation():
    mock_trades = pd.DataFrame(
        [
            {
                "datetime": pd.Timestamp("2024-01-01 10:00"),
                "exit_datetime": pd.Timestamp("2024-01-01 11:00"),
                "is_filled": True,
                "result": "WIN",
                "gross_r": 1.5,
                "net_r": 1.3,
                "gross_usd": 15.0,
                "net_usd": 13.0,
                "usd": 13.0,
                "cost_usd": 2.0,
                "mfe_r": 1.6,
                "mae_r": 0.2,
            },
            {
                "datetime": pd.Timestamp("2024-01-01 12:00"),
                "exit_datetime": pd.Timestamp("2024-01-01 13:00"),
                "is_filled": True,
                "result": "LOSS",
                "gross_r": -1.0,
                "net_r": -1.2,
                "gross_usd": -10.0,
                "net_usd": -12.0,
                "usd": -12.0,
                "cost_usd": 2.0,
                "mfe_r": 0.3,
                "mae_r": 1.0,
            },
            {
                "datetime": pd.Timestamp("2024-01-01 14:00"),
                "exit_datetime": pd.Timestamp("2024-01-01 18:00"),
                "is_filled": True,
                "result": "OPEN",
                "gross_r": 0.5,
                "net_r": 0.3,
                "gross_usd": 5.0,
                "net_usd": 3.0,
                "usd": 3.0,
                "cost_usd": 2.0,
                "mfe_r": 0.8,
                "mae_r": 0.4,
            },
            {
                "datetime": pd.Timestamp("2024-01-01 19:00"),
                "exit_datetime": pd.Timestamp("2024-01-01 20:00"),
                "is_filled": False,
                "result": "CANCELLED",
                "gross_r": 0.0,
                "net_r": 0.0,
                "gross_usd": 0.0,
                "net_usd": 0.0,
                "usd": 0.0,
                "cost_usd": 0.0,
                "mfe_r": 0.0,
                "mae_r": 0.0,
            },
        ]
    )
    rep = build_report(mock_trades)
    assert rep["total_signals"] == 4
    assert rep["filled_trades"] == 3
    assert rep["unfilled_trades"] == 1
    assert rep["fill_rate_pct"] == 75.0
    assert rep["wins"] == 1
    assert rep["losses"] == 1
    assert rep["open_unresolved"] == 1
    assert rep["win_rate"] == 50.0
    assert rep["net_usd"] == 1.0
    assert rep["sum_gross_usd"] == 5.0
    assert rep["total_cost_usd"] == 4.0
    print("[PASS] Test 4: Unresolved trade isolation & realized PnL accuracy.")


def test_5_replay_smoke():
    start, end = tape_bounds()
    test_end = pd.Timestamp(end) - pd.Timedelta(days=2)
    test_start = test_end - pd.Timedelta(days=14)

    for persona_name in ("franz_framework", "adjie_copilot"):
        res = run_replay(persona_name, start_date=test_start, end_date=test_end, horizon_bars=48)
        trades = res["trades"]
        summary = res["summary"]
        assert "fill_rate_pct" in summary
        assert "sum_gross_r" in summary
        assert "sum_net_r" in summary
        assert "total_cost_usd" in summary
        if not trades.empty:
            row = trades.iloc[0]
            assert "strategy_version" in row
            assert "config_version" in row
            assert "execution_model_version" in row
            assert "dataset_version" in row
            assert "is_filled" in row
            assert "cost_usd" in row
        print(f"[PASS] Test 5: Replay execution & versioning for {persona_name} (n={len(trades)} signals).")


def test_7_phase1_5_and_phase2():
    from strategies.personas.capital_sim import (
        resolve_dynamic_window,
        simulate_capital,
        simulate_monte_carlo,
    )
    from strategies.personas.comparison import compare_personas
    from strategies.personas.franz_config import HandgunConfig
    from strategies.personas.franz_lifecycle import validate_m1_reaction

    # 1. Dynamic window
    assert resolve_dynamic_window(0.85) <= 4
    assert resolve_dynamic_window(0.25) >= 8

    # 2. M1 severity
    m1_failed = pd.DataFrame(
        [
            {"open": 2500.0, "high": 2500.2, "low": 2498.5, "close": 2498.8},
            {"open": 2498.8, "high": 2499.0, "low": 2497.0, "close": 2497.2},
            {"open": 2497.2, "high": 2497.5, "low": 2495.5, "close": 2495.8},
        ]
    )
    res_3 = validate_m1_reaction(m1_failed, "BUY", fill_price=2500.0, sl_price=2495.0)
    assert res_3["status"] == "FAILED"
    assert res_3["action"] == "EARLY_EXIT"

    # 3. Capital sim
    mock_trades = pd.DataFrame(
        [
            {"is_filled": True, "risk_points": 2.0, "net_r": 1.5, "gross_r": 1.7, "market_regime": "SIDEWAYS", "result": "WIN"},
            {"is_filled": True, "risk_points": 2.0, "net_r": -1.0, "gross_r": -0.8, "market_regime": "TRENDING_BULL", "result": "LOSS"},
        ]
    )
    cap = simulate_capital(mock_trades, starting_balance=1000.0, risk_pct=1.0)
    assert cap["account_survived"] is True
    assert cap["recommended_min_capital"] > 0
    assert "SIDEWAYS" in cap["regime_attribution"]

    # 4. Comparison
    comp = compare_personas({"A": {"trades": mock_trades, "summary": {"persona": "A"}}}, starting_balance=1000.0)
    assert len(comp["comparison_table"]) == 1
    print("[PASS] Test 7: Phase 1.5 M1 Lifecycle & Phase 2 Capital Sim + Comparison.")


def main():
    print("========================================")
    print("RUNNING COMPLETE ENGINE TEST SUITE")
    print("========================================")
    test_1_registry()
    test_2_franz_config_and_weapon()
    test_3_cost_fill()
    test_4_unresolved_isolation()
    test_5_replay_smoke()
    test_6_weapon_execution_policies()
    test_7_phase1_5_and_phase2()
    print("========================================")
    print("ALL TESTS (PHASE 1, 1.5, & 2) PASSED!")
    print("========================================")


if __name__ == "__main__":
    main()
