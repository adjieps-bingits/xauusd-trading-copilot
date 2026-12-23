"""Inspection script to see all signals and trades from 2026-09-01 to 2026-09-14."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd

from strategies.personas.capital_sim import simulate_capital
from strategies.personas.runner import run_replay

res = run_replay(
    "franz_framework",
    start_date="2026-09-01",
    end_date="2026-09-14",
    horizon_bars=96,
)

trades = res["trades"]
summary = res["summary"]

print("=== SUMMARY ===")
print("Total Signals:", summary.get("total_signals"))
print("Filled Trades:", summary.get("filled_trades"))
print("Unfilled Trades:", summary.get("unfilled_trades"))
print("Wins:", summary.get("wins"))
print("Losses:", summary.get("losses"))
print("Open:", summary.get("open_unresolved"))

print("\n=== ALL TRADES ===")
if not trades.empty:
    cols = [c for c in [
        "datetime", "entry_datetime", "exit_datetime", "side", "weapon", "execution_policy",
        "intended_entry", "entry", "sl", "tp", "is_filled", "status", "result",
        "m1_reaction_status", "net_r", "net_usd"
    ] if c in trades.columns]
    print(trades[cols].to_string())

cap = simulate_capital(trades, starting_balance=1000.0, sizing_mode="FIXED_RISK_PCT", risk_pct=1.0)
print("\n=== CAPITAL SIM ===")
print("Ending Balance:", cap.get("ending_balance"))
print("Return %:", cap.get("return_pct"))
print("Max DD %:", cap.get("max_drawdown_pct"))
print("Max DD $:", cap.get("max_drawdown_usd"))
print("Recommended Min Capital:", cap.get("recommended_min_capital"))
print("Regime Attribution:", cap.get("regime_attribution"))
