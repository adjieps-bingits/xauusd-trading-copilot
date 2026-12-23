"""Capital & Risk Simulation Engine (Phase 2).

Evaluates trading systems not just on per-trade R, but on:
1. Account survivability under finite capital
2. Position sizing (Fixed Risk % vs Fixed Lot)
3. Dynamic equity curve & peak-to-trough drawdown tracking
4. Losing streak resilience & margin failure detection
5. Recommended Minimum Capital (Worst DD + Uncertainty Buffer + Margin)
6. Regime Attribution Report (Trending vs Sideways vs Unclear)
7. Monte Carlo Trade Sequence Risk Simulation
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

USD_PER_PRICE_001 = 1.0  # 0.01 lot XAUUSD = $1.00 per $1 price move
MARGIN_PER_001_LOT_USD = 25.0  # Conservative estimate with 1:100 leverage


def simulate_capital(
    trades_df: pd.DataFrame,
    starting_balance: float = 1000.0,
    sizing_mode: str = "FIXED_RISK_PCT",
    risk_pct: float = 1.0,
    fixed_lot: float = 0.01,
    leverage: float = 100.0,
    uncertainty_buffer_pct: float = 50.0,  # 50% buffer over historical DD
    start_date: Any = None,
    end_date: Any = None,
) -> dict[str, Any]:
    """Runs a path-dependent capital and account survivability simulation."""
    if trades_df is None or trades_df.empty:
        return _empty_capital_result(starting_balance)

    # Filter strictly to filled trades
    filled = trades_df.loc[trades_df["is_filled"].fillna(False).astype(bool)].copy()
    if filled.empty:
        return _empty_capital_result(starting_balance)

    # Sort chronologically by exit time
    if "exit_datetime" in filled.columns:
        filled = filled.sort_values("exit_datetime").reset_index(drop=True)

    balance = float(starting_balance)
    peak = balance
    equity_rows: list[dict[str, Any]] = []
    ruined = False
    margin_call_occurred = False
    max_dd_usd = 0.0
    max_dd_pct = 0.0

    cur_losing_streak = 0
    longest_losing_streak = 0
    cur_win_streak = 0
    longest_win_streak = 0

    margin_per_001 = (2500.0 / leverage) if leverage > 0 else 25.0

    # Prepend baseline anchor point at start_date if available
    first_dt = None
    if start_date is not None:
        first_dt = pd.to_datetime(start_date)
    elif not filled.empty:
        first_dt = pd.to_datetime(filled["datetime"].iloc[0])

    if first_dt is not None:
        equity_rows.append(
            {
                "trade_idx": -1,
                "datetime": first_dt,
                "exit_datetime": first_dt,
                "side": "START",
                "weapon": "INITIAL",
                "market_regime": "BASELINE",
                "status": "INITIAL",
                "result": "BASELINE",
                "balance_before": starting_balance,
                "lot_sized": 0.0,
                "risk_usd": 0.0,
                "margin_required": 0.0,
                "gross_pnl_usd": 0.0,
                "net_pnl_usd": 0.0,
                "cost_usd": 0.0,
                "balance_after": starting_balance,
                "equity_peak": starting_balance,
                "drawdown_usd": 0.0,
                "drawdown_pct": 0.0,
                "is_ruined": False,
            }
        )

    for idx, row in filled.iterrows():
        if ruined:
            break

        bal_before = balance
        risk_pts = float(row.get("risk_points") or 1.0)
        risk_pts = max(risk_pts, 0.50)

        # Position Sizing
        if sizing_mode == "FIXED_RISK_PCT":
            risk_usd = bal_before * (risk_pct / 100.0)
            lot_raw = (risk_usd / risk_pts) * 0.01
            lot = float(np.clip(round(lot_raw, 2), 0.01, 10.0))
        else:
            lot = float(fixed_lot)
            risk_usd = (risk_pts / 0.01) * USD_PER_PRICE_001 * lot

        margin_req = (lot / 0.01) * margin_per_001
        if bal_before < margin_req:
            margin_call_occurred = True

        net_r = float(row.get("net_r") or row.get("r_multiple") or 0.0)
        gross_r = float(row.get("gross_r") or net_r)

        # Trade PnL scaled to position sizing
        net_pnl_usd = round(net_r * risk_usd, 2)
        gross_pnl_usd = round(gross_r * risk_usd, 2)
        cost_usd = round(gross_pnl_usd - net_pnl_usd, 2)

        bal_after = round(bal_before + net_pnl_usd, 2)
        if bal_after <= 0:
            bal_after = 0.0
            ruined = True

        balance = bal_after
        peak = max(peak, balance)
        dd_usd = round(peak - balance, 2)
        dd_pct = round((dd_usd / peak) * 100.0, 2) if peak > 0 else 0.0

        max_dd_usd = max(max_dd_usd, dd_usd)
        max_dd_pct = max(max_dd_pct, dd_pct)

        # Streak tracking
        if net_pnl_usd > 0:
            cur_win_streak += 1
            cur_losing_streak = 0
        elif net_pnl_usd < 0:
            cur_losing_streak += 1
            cur_win_streak = 0
        longest_win_streak = max(longest_win_streak, cur_win_streak)
        longest_losing_streak = max(longest_losing_streak, cur_losing_streak)

        equity_rows.append(
            {
                "trade_idx": idx,
                "datetime": row.get("datetime"),
                "exit_datetime": row.get("exit_datetime"),
                "side": row.get("side"),
                "weapon": row.get("weapon"),
                "market_regime": row.get("market_regime"),
                "status": row.get("status"),
                "result": row.get("result"),
                "balance_before": bal_before,
                "lot_sized": lot,
                "risk_usd": risk_usd,
                "margin_required": margin_req,
                "gross_pnl_usd": gross_pnl_usd,
                "net_pnl_usd": net_pnl_usd,
                "cost_usd": cost_usd,
                "balance_after": bal_after,
                "equity_peak": peak,
                "drawdown_usd": dd_usd,
                "drawdown_pct": dd_pct,
                "is_ruined": ruined,
            }
        )

    equity_curve = pd.DataFrame(equity_rows)

    ending_balance = balance
    net_profit_usd = round(ending_balance - starting_balance, 2)
    return_pct = round((net_profit_usd / starting_balance) * 100.0, 2) if starting_balance > 0 else 0.0

    # Recommended Minimum Capital (Quant Realism Formula):
    # Constraint 1: Minimum broker lot is 0.01. Typical gold stop loss is 20-35 points ($2.00 - $3.50).
    # To strictly maintain risk_pct (e.g. 1.0%), min balance must accommodate 0.01 lot stop loss:
    # min_balance_for_1pct = typical_stop_usd / (risk_pct / 100).
    typical_sl_usd = max(2.50, float(filled["risk_points"].median() if not filled.empty and "risk_points" in filled.columns else 2.50))
    min_balance_sizing = (typical_sl_usd / (risk_pct / 100.0)) if (sizing_mode == "FIXED_RISK_PCT" and risk_pct > 0) else 100.0

    # Constraint 2: Statistical survival cushion (Worst DD + 5 consecutive loss buffer + 3x margin):
    base_margin = 0.01 / 0.01 * margin_per_001
    consecutive_loss_cushion = max(max_dd_usd * 1.5, typical_sl_usd * 5.0)
    margin_cushion = base_margin * 3.0
    recommended_min_capital = round(max(min_balance_sizing, consecutive_loss_cushion + margin_cushion), 2)

    # Regime Attribution Report
    regime_attribution = _build_regime_attribution(equity_curve)

    # Profit Factor
    pos_usd = float(equity_curve.loc[equity_curve["net_pnl_usd"] > 0, "net_pnl_usd"].sum()) if not equity_curve.empty else 0.0
    neg_usd = abs(float(equity_curve.loc[equity_curve["net_pnl_usd"] < 0, "net_pnl_usd"].sum())) if not equity_curve.empty else 0.0
    profit_factor = round(pos_usd / neg_usd, 2) if neg_usd > 0 else (99.0 if pos_usd > 0 else 0.0)

    return {
        "starting_balance": starting_balance,
        "ending_balance": ending_balance,
        "net_profit_usd": net_profit_usd,
        "return_pct": return_pct,
        "max_drawdown_usd": max_dd_usd,
        "max_drawdown_pct": max_dd_pct,
        "peak_equity": peak,
        "worst_equity": round(equity_curve["balance_after"].min(), 2) if not equity_curve.empty else starting_balance,
        "profit_factor": profit_factor,
        "longest_losing_streak": longest_losing_streak,
        "longest_winning_streak": longest_win_streak,
        "account_survived": not ruined,
        "margin_call_occurred": margin_call_occurred,
        "recommended_min_capital": recommended_min_capital,
        "uncertainty_buffer_usd": round(uncertainty_buffer, 2),
        "equity_curve": equity_curve,
        "regime_attribution": regime_attribution,
        "sizing_mode": sizing_mode,
        "risk_pct": risk_pct,
        "fixed_lot": fixed_lot,
    }


def _build_regime_attribution(equity_df: pd.DataFrame) -> dict[str, Any]:
    if equity_df is None or equity_df.empty or "market_regime" not in equity_df.columns:
        return {}

    out: dict[str, Any] = {}
    total_net = float(equity_df["net_pnl_usd"].sum())

    for regime, grp in equity_df.groupby("market_regime"):
        n = int(len(grp))
        wins = int((grp["net_pnl_usd"] > 0).sum())
        losses = int((grp["net_pnl_usd"] < 0).sum())
        net_usd = round(float(grp["net_pnl_usd"].sum()), 2)
        win_rate = round(100.0 * wins / n, 1) if n else None
        contribution_pct = round((net_usd / abs(total_net)) * 100.0, 1) if total_net != 0 else 0.0

        out[str(regime)] = {
            "n_trades": n,
            "wins": wins,
            "losses": losses,
            "win_rate": win_rate,
            "net_usd": net_usd,
            "contribution_pct": contribution_pct,
        }
    return out


def simulate_monte_carlo(
    trades_df: pd.DataFrame,
    starting_balance: float = 1000.0,
    risk_pct: float = 1.0,
    n_simulations: int = 500,
) -> dict[str, Any]:
    """Roadmap feature: Shuffles trade sequence to assess sequence risk & ruin probability."""
    if trades_df is None or trades_df.empty:
        return {"simulations": 0, "risk_of_ruin_pct": 0.0, "p95_max_dd_pct": 0.0}

    filled = trades_df.loc[trades_df["is_filled"].fillna(False).astype(bool)].copy()
    if len(filled) < 5:
        return {"simulations": 0, "risk_of_ruin_pct": 0.0, "p95_max_dd_pct": 0.0}

    r_multiples = filled["net_r"].to_numpy(dtype=float)
    sim_max_dds = []
    ruin_count = 0

    for _ in range(n_simulations):
        shuffled_r = np.random.permutation(r_multiples)
        bal = starting_balance
        peak = bal
        max_dd = 0.0
        ruined = False

        for r in shuffled_r:
            risk_usd = bal * (risk_pct / 100.0)
            pnl = r * risk_usd
            bal += pnl
            if bal <= 0:
                ruined = True
                bal = 0
                max_dd = 100.0
                break
            peak = max(peak, bal)
            dd = (peak - bal) / peak * 100.0
            max_dd = max(max_dd, dd)

        if ruined:
            ruin_count += 1
        sim_max_dds.append(max_dd)

    return {
        "n_simulations": n_simulations,
        "risk_of_ruin_pct": round(100.0 * ruin_count / n_simulations, 1),
        "median_max_dd_pct": round(float(np.median(sim_max_dds)), 1),
        "p95_max_dd_pct": round(float(np.percentile(sim_max_dds, 95)), 1),
    }


def _empty_capital_result(starting_balance: float) -> dict[str, Any]:
    return {
        "starting_balance": starting_balance,
        "ending_balance": starting_balance,
        "net_profit_usd": 0.0,
        "return_pct": 0.0,
        "max_drawdown_usd": 0.0,
        "max_drawdown_pct": 0.0,
        "peak_equity": starting_balance,
        "worst_equity": starting_balance,
        "profit_factor": 0.0,
        "longest_losing_streak": 0,
        "longest_winning_streak": 0,
        "account_survived": True,
        "margin_call_occurred": False,
        "recommended_min_capital": starting_balance,
        "uncertainty_buffer_usd": 0.0,
        "equity_curve": pd.DataFrame(),
        "regime_attribution": {},
        "sizing_mode": "FIXED_RISK_PCT",
        "risk_pct": 1.0,
        "fixed_lot": 0.01,
    }
