"""Persona Head-to-Head Comparison Matrix (Phase 2).

Generates comparative intelligence between personas (e.g. Adjie Baseline vs Franz Framework):
- Capital survivability
- Win rate & R expectancy
- Drawdown & ruin probability
- Regime attribution comparison
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from strategies.personas.capital_sim import simulate_capital


def compare_personas(
    persona_results: dict[str, dict[str, Any]],
    starting_balance: float = 1000.0,
    sizing_mode: str = "FIXED_RISK_PCT",
    risk_pct: float = 1.0,
) -> dict[str, Any]:
    """Generates comparison matrix between persona replays."""
    rows: list[dict[str, Any]] = []
    cap_results: dict[str, dict[str, Any]] = {}

    for name, res in persona_results.items():
        trades = res.get("trades", pd.DataFrame())
        summary = res.get("summary", {})
        cap = simulate_capital(
            trades, starting_balance=starting_balance, sizing_mode=sizing_mode, risk_pct=risk_pct
        )
        cap_results[name] = cap

        best_regime = "-"
        regime_attr = cap.get("regime_attribution", {})
        if regime_attr:
            best_regime = max(regime_attr.items(), key=lambda x: x[1].get("net_usd", 0.0))[0]

        rows.append(
            {
                "Persona": summary.get("persona", name),
                "Total Signals": summary.get("total_signals", 0),
                "Filled Trades": summary.get("filled_trades", 0),
                "Fill Rate": f"{summary.get('fill_rate_pct', 0.0)}%" if summary.get("fill_rate_pct") is not None else "-",
                "Win Rate": f"{summary.get('win_rate', 0.0)}%" if summary.get("win_rate") is not None else "-",
                "Avg Gross R": f"{summary.get('avg_gross_r', 0.0):+.3f}R" if summary.get("avg_gross_r") is not None else "-",
                "Avg Net R": f"{summary.get('avg_net_r', 0.0):+.3f}R" if summary.get("avg_net_r") is not None else "-",
                "Ending Balance": f"${cap.get('ending_balance', starting_balance):,.2f}",
                "Net Profit": f"${cap.get('net_profit_usd', 0.0):+,.2f}",
                "Return (%)": f"{cap.get('return_pct', 0.0):+.1f}%",
                "Max Drawdown (%)": f"{cap.get('max_drawdown_pct', 0.0):.1f}%",
                "Max Drawdown ($)": f"${cap.get('max_drawdown_usd', 0.0):,.2f}",
                "Losing Streak (Max)": cap.get("longest_losing_streak", 0),
                "Recommended Min Capital": f"${cap.get('recommended_min_capital', starting_balance):,.2f}",
                "Best Regime": best_regime,
                "Profit Factor": cap.get("profit_factor", 0.0),
            }
        )

    comparison_df = pd.DataFrame(rows)
    return {
        "comparison_table": comparison_df,
        "capital_results": cap_results,
    }
