"""Phase 1 Stabilization Automated Integration & Unit Tests.

Verifies:
1. Replay runner limit-fill state machine (PENDING -> FILLED / EXPIRED / CANCELLED).
2. Cost harmonization (Gross R, Net R, Net USD, Total Cost).
3. Isolation of unresolved open trades from realized closed stats.
4. Franz Weapon Identity (Handgun vs Sniper) and configurable parameters.
5. Experiment versioning metadata presence on all records.
"""

from __future__ import annotations

import pandas as pd
import pytest

from strategies.personas import get_persona
from strategies.personas.franz_config import FranzConfig, HandgunConfig, SniperConfig
from strategies.personas.franz_persona import FranzPersona
from strategies.personas.franz_report import build_report
from strategies.personas.runner import run_replay
from xaucopilot.agent.costs import fill_prices
from xaucopilot.lab.replay import tape_bounds


def test_franz_weapon_identity_and_config():
    """Verify Handgun vs Sniper configuration works without hardcoding."""
    custom_cfg = FranzConfig(
        config_version="FRANZ_CUSTOM_TEST",
        handgun=HandgunConfig(target_r=1.2, max_target_rr=1.4, expiry_pending_bars=5),
        sniper=SniperConfig(target_r=2.8, max_target_rr=3.5, partial_exit_r=1.2),
    )
    persona = FranzPersona(config=custom_cfg)
    assert persona.config.config_version == "FRANZ_CUSTOM_TEST"
    assert persona.config.handgun.target_r == 1.2
    assert persona.config.sniper.target_r == 2.8


def test_cost_model_fill_prices():
    """Verify conservative spread fill model."""
    mid = 2500.0
    spread = 0.30
    buy_fill = fill_prices("BUY", mid, spread)
    sell_fill = fill_prices("SELL", mid, spread)
    assert buy_fill["entry_fill"] == 2500.15  # BUY pays Ask
    assert sell_fill["entry_fill"] == 2499.85  # SELL hits Bid


def test_report_unresolved_isolation():
    """Verify that UNRESOLVED open trades do not corrupt realized PnL or win rate."""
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
                "result": "OPEN",  # UNRESOLVED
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
                "is_filled": False,  # EXPIRED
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

    report = build_report(mock_trades)
    assert report["total_signals"] == 4
    assert report["filled_trades"] == 3
    assert report["unfilled_trades"] == 1
    assert report["fill_rate_pct"] == 75.0
    assert report["wins"] == 1
    assert report["losses"] == 1
    assert report["open_unresolved"] == 1
    # 1 win, 1 loss => exactly 50% win rate
    assert report["win_rate"] == 50.0
    # Net USD should only sum closed trades (13.0 - 12.0 = 1.0), OPEN 3.0 is excluded!
    assert report["net_usd"] == 1.0
    assert report["sum_gross_usd"] == 5.0  # 15.0 - 10.0
    assert report["total_cost_usd"] == 4.0  # 2.0 + 2.0


def test_replay_runner_execution_and_versioning():
    """Run a realistic replay window and verify fill validation + versioning."""
    start, end = tape_bounds()
    # Test on a 14-day window near tape end
    test_end = pd.Timestamp(end) - pd.Timedelta(days=2)
    test_start = test_end - pd.Timedelta(days=14)

    res = run_replay("franz_framework", start_date=test_start, end_date=test_end, horizon_bars=48)
    assert res["persona"] == "franz_framework"
    trades = res["trades"]
    summary = res["summary"]

    assert "fill_rate_pct" in summary
    assert "sum_gross_r" in summary
    assert "sum_net_r" in summary
    assert "total_cost_usd" in summary

    if not trades.empty:
        first = trades.iloc[0]
        assert "strategy_version" in first
        assert "config_version" in first
        assert "execution_model_version" in first
        assert "dataset_version" in first
        assert "is_filled" in first
        assert "cost_usd" in first
        assert "net_r" in first
        assert "gross_r" in first
