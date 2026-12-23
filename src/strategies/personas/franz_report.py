"""Reporting and diagnostic metrics for persona replays with Cost Harmonization and Capital Simulation.

Takes the trades DataFrame produced by `strategies.personas.runner.run_replay`
and computes:
- Realized Net R vs Gross R
- Realized Net USD vs Gross USD vs Total Cost USD
- Fill rate diagnostics (Filled vs Unfilled / Expired)
- Unresolved (Open) separation from closed performance
- Capital simulation metrics (Equity curve, Drawdown %, Recommended Min Capital)
- Regime attribution analysis
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from strategies.personas.capital_sim import simulate_capital

MIN_N_FOR_VERDICT = 15


def _drawdown_net_r(trades: pd.DataFrame) -> float:
    closed = trades.loc[trades["result"].isin(("WIN", "LOSS")) & trades["is_filled"]].sort_values("exit_datetime")
    if closed.empty or "net_r" not in closed.columns:
        return 0.0
    equity = closed["net_r"].cumsum()
    peak = equity.cummax()
    return round(float((equity - peak).min()), 3)


def _bucket_verdict(win_rate: float | None, avg_net_r: float | None, n: int) -> str:
    if n < MIN_N_FOR_VERDICT or win_rate is None or avg_net_r is None:
        return f"insufficient sample (n={n})"
    if avg_net_r > 0.2 and win_rate >= 50:
        return "strong positive edge"
    if avg_net_r > 0.0 and win_rate >= 45:
        return "marginal positive edge"
    if avg_net_r <= 0.0 and win_rate >= 50:
        return "negative edge (spread/cost eaten)"
    return "avoid / unprofitable"


def _bucket_stats(trades: pd.DataFrame, col: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    filled = trades.loc[trades["is_filled"] & trades["result"].isin(("WIN", "LOSS"))]
    if col not in filled.columns or filled.empty:
        return out

    for key, grp in filled.groupby(col):
        n = int(len(grp))
        wins = int((grp["result"] == "WIN").sum())
        losses = int((grp["result"] == "LOSS").sum())
        n_closed = wins + losses
        win_rate = round(100.0 * wins / n_closed, 1) if n_closed else None
        avg_gross_r = round(float(grp["gross_r"].mean()), 3) if n_closed else None
        avg_net_r = round(float(grp["net_r"].mean()), 3) if n_closed else None
        net_usd = round(float(grp["net_usd"].sum()), 2) if n_closed else 0.0

        out[str(key)] = {
            "n_closed": n_closed,
            "win_rate": win_rate,
            "avg_gross_r": avg_gross_r,
            "avg_net_r": avg_net_r,
            "net_usd": net_usd,
            "verdict": _bucket_verdict(win_rate, avg_net_r, n_closed),
        }
    return out


def build_report(trades: pd.DataFrame) -> dict[str, Any]:
    if trades is None or trades.empty:
        return {
            "total_signals": 0,
            "filled_trades": 0,
            "unfilled_trades": 0,
            "fill_rate_pct": None,
            "wins": 0,
            "losses": 0,
            "open": 0,
            "win_rate": None,
            "avg_gross_r": None,
            "avg_net_r": None,
            "sum_gross_r": 0.0,
            "sum_net_r": 0.0,
            "max_dd_net_r": 0.0,
            "avg_mfe_r": None,
            "avg_mae_r": None,
            "sum_gross_usd": 0.0,
            "sum_net_usd": 0.0,
            "net_usd": 0.0,
            "total_cost_usd": 0.0,
            "by_market_regime": {},
            "by_weapon": {},
            "capital_sim": {},
            "note": "No trades produced in this window.",
        }

    total_signals = int(len(trades))
    is_filled_mask = trades["is_filled"].fillna(False).astype(bool) if "is_filled" in trades.columns else pd.Series(True, index=trades.index)
    filled_trades = int(is_filled_mask.sum())
    unfilled_trades = total_signals - filled_trades
    fill_rate_pct = round(100.0 * filled_trades / total_signals, 1) if total_signals else None

    # Closed trades (strictly FILLED and resolved to WIN or LOSS)
    closed = trades.loc[is_filled_mask & trades["result"].isin(("WIN", "LOSS"))]
    open_trades = trades.loc[is_filled_mask & (trades["result"] == "OPEN")]

    wins = int((closed["result"] == "WIN").sum())
    losses = int((closed["result"] == "LOSS").sum())
    n_closed = wins + losses
    win_rate = round(100.0 * wins / n_closed, 1) if n_closed else None

    # R metrics
    has_net_r = "net_r" in closed.columns
    has_gross_r = "gross_r" in closed.columns
    avg_gross_r = round(float(closed["gross_r"].mean()), 3) if n_closed and has_gross_r else None
    avg_net_r = round(float(closed["net_r"].mean()), 3) if n_closed and has_net_r else (
        round(float(closed["r_multiple"].mean()), 3) if n_closed else None
    )
    sum_gross_r = round(float(closed["gross_r"].sum()), 3) if n_closed and has_gross_r else 0.0
    sum_net_r = round(float(closed["net_r"].sum()), 3) if n_closed and has_net_r else (
        round(float(closed["r_multiple"].sum()), 3) if n_closed else 0.0
    )

    # Cost & USD metrics (strictly from closed trades)
    has_usd = n_closed and "net_usd" in closed.columns
    sum_gross_usd = round(float(closed["gross_usd"].sum()), 2) if n_closed and "gross_usd" in closed.columns else 0.0
    sum_net_usd = round(float(closed["net_usd"].sum()), 2) if has_usd else (
        round(float(closed["usd"].sum()), 2) if n_closed and "usd" in closed.columns else 0.0
    )
    total_cost_usd = round(float(closed["cost_usd"].sum()), 2) if n_closed and "cost_usd" in closed.columns else 0.0

    # Capital simulation
    cap_sim = simulate_capital(trades, starting_balance=1000.0, sizing_mode="FIXED_RISK_PCT", risk_pct=1.0)

    return {
        "total_signals": total_signals,
        "filled_trades": filled_trades,
        "unfilled_trades": unfilled_trades,
        "fill_rate_pct": fill_rate_pct,
        "wins": wins,
        "losses": losses,
        "open_unresolved": int(len(open_trades)),
        "win_rate": win_rate,
        "avg_gross_r": avg_gross_r,
        "avg_net_r": avg_net_r,
        "sum_gross_r": sum_gross_r,
        "sum_net_r": sum_net_r,
        "max_dd_net_r": _drawdown_net_r(trades),
        "avg_mfe_r": round(float(closed["mfe_r"].mean()), 3) if n_closed else None,
        "avg_mae_r": round(float(closed["mae_r"].mean()), 3) if n_closed else None,
        "sum_gross_usd": sum_gross_usd,
        "sum_net_usd": sum_net_usd,
        "net_usd": sum_net_usd,  # canonical net USD
        "total_cost_usd": total_cost_usd,
        "by_market_regime": _bucket_stats(trades, "market_regime"),
        "by_weapon": _bucket_stats(trades, "weapon"),
        "capital_sim": {
            "starting_balance": cap_sim.get("starting_balance"),
            "ending_balance": cap_sim.get("ending_balance"),
            "net_profit_usd": cap_sim.get("net_profit_usd"),
            "return_pct": cap_sim.get("return_pct"),
            "max_drawdown_usd": cap_sim.get("max_drawdown_usd"),
            "max_drawdown_pct": cap_sim.get("max_drawdown_pct"),
            "longest_losing_streak": cap_sim.get("longest_losing_streak"),
            "recommended_min_capital": cap_sim.get("recommended_min_capital"),
            "regime_attribution": cap_sim.get("regime_attribution"),
        },
        "note": "Metrics computed strictly on closed filled trades. Unresolved open trades excluded from realized PnL.",
    }
