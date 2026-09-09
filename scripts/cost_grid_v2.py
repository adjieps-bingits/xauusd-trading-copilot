"""COST GRID V2 — sensitivity only on FIXED locked mask (VALID). TEST locked.

Not an optimizer: do not pick a "best" spread. Report curve + break-even.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np
import pandas as pd

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

from locked_rule_backtest import (  # noqa: E402
    _signal_mask,
    load_locked_rule,
    simulate_rule,
)

SPREADS = [0.05, 0.10, 0.15, 0.20, 0.30]


def _pack_signal(r: pd.Series, r_net: pd.Series, m: pd.Series) -> dict:
    rr = r[m].dropna()
    if rr.empty:
        return {"n": 0}
    rn = r_net[m].loc[rr.index]
    gw = float(rn[rn > 0].sum()) if (rn > 0).any() else 0.0
    gl = float((-rn[rn <= 0]).sum()) if (rn <= 0).any() else 0.0
    return {
        "n": int(len(rr)),
        "wr": float((rr > 0).mean()),
        "mean_r_gross": float(rr.mean()),
        "mean_r_net": float(rn.mean()),
        "pf_r": (gw / gl) if gl > 0 else None,
    }


def _year_exec(summary: dict, year: int) -> dict:
    y = summary.get(f"year_{year}") or {}
    return {
        "n": y.get("n"),
        "wr": y.get("winrate"),
        "pf": y.get("profit_factor"),
        "avg_r": y.get("avg_r"),
        "return_pct_approx": y.get("return_pct_approx"),
        "net_pnl": y.get("net_pnl"),
    }


def _side_split(trades: pd.DataFrame) -> dict:
    if trades.empty or "side" not in trades.columns:
        return {}
    out = {}
    for side, part in trades.groupby("side"):
        w = part[part["pnl"] > 0]
        l = part[part["pnl"] <= 0]
        gw = float(w["pnl"].sum()) if len(w) else 0.0
        gl = float((-l["pnl"]).sum()) if len(l) else 0.0
        out[str(side)] = {
            "n": int(len(part)),
            "wr": float((part["pnl"] > 0).mean()),
            "avg_r": float(part["r_multiple"].mean()),
            "pf": (gw / gl) if gl > 0 else None,
            "net_pnl": float(part["pnl"].sum()),
        }
    return out


def _monotonic_decreasing(xs: list[float]) -> bool:
    """True if each step is <= previous (non-increasing), allowing tiny float noise."""
    for a, b in zip(xs, xs[1:]):
        if b > a + 1e-12:
            return False
    return True


def main() -> None:
    cfg = load_config()
    rule_base = load_locked_rule()
    # Hard-assert frozen mask params (do not silently drift)
    r0 = rule_base["rule"]
    assert r0["side_mode"] == "trend"
    assert float(r0["atr_pctile_max"]) == 0.25
    assert list(r0["hours_utc"]) == [3, 4, 5, 6]
    assert float(r0["sl_atr"]) == 1.0
    assert float(r0["tp_atr"]) == 2.0
    assert r0["session"] == "asia"

    df = pd.read_parquet(DEFAULT_GOLD)
    # Require barrier_v2 columns
    if "barrier_trend_r" not in df.columns:
        raise SystemExit("gold missing barrier_trend_r — run locked_rule_v2_rebaseline or label with barrier_v2 first")
    sem = None
    # attrs may not survive parquet; check config
    if str((cfg.get("barrier") or {}).get("semantics_version", "")).lower() != "barrier_v2":
        print("WARNING: experiment.yaml barrier may not be v2; assuming gold was labeled with v2 R columns")

    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    dt = pd.to_datetime(valid["datetime"], utc=True)
    mask = _signal_mask(valid, rule_base) & valid["barrier_trend_r"].notna()
    r = valid["barrier_trend_r"]
    sl = float(r0["sl_atr"])
    atr = valid["atr"].replace(0, np.nan)

    run_dir = start_run(
        tag="cost_grid_v2_locked_mask",
        cfg={
            "locked_rule": rule_base,
            "spreads": SPREADS,
            "purpose": "sensitivity_not_optimization",
            "split": "valid",
            "test_locked": True,
        },
        notes="Cost grid V2 on FIXED locked mask; VALID only; no cooldown/TEST/rule change.",
        status="EXPLORATORY",
    )

    rows = []
    detail = []
    for sp in SPREADS:
        cost = sp / (sl * atr)
        r_net = r - cost
        sig_pool = _pack_signal(r, r_net, mask)
        sig_24 = _pack_signal(r, r_net, mask & (dt.dt.year == 2024))
        sig_25 = _pack_signal(r, r_net, mask & (dt.dt.year == 2025))

        rule = json.loads(json.dumps(rule_base))  # deep copy
        rule["rule"]["spread_price"] = float(sp)
        trades, summary = simulate_rule(valid, rule)
        # year DD not in summary — approximate from equity path if needed
        y24 = _year_exec(summary, 2024)
        y25 = _year_exec(summary, 2025)
        sides = _side_split(trades)

        row = {
            "spread": sp,
            "signal_n": sig_pool.get("n"),
            "signal_wr": sig_pool.get("wr"),
            "signal_mean_r_gross": sig_pool.get("mean_r_gross"),
            "signal_mean_r_net": sig_pool.get("mean_r_net"),
            "signal_pf_r": sig_pool.get("pf_r"),
            "signal_n_2024": sig_24.get("n"),
            "signal_mean_r_net_2024": sig_24.get("mean_r_net"),
            "signal_pf_r_2024": sig_24.get("pf_r"),
            "signal_n_2025": sig_25.get("n"),
            "signal_mean_r_net_2025": sig_25.get("mean_r_net"),
            "signal_pf_r_2025": sig_25.get("pf_r"),
            "exec_n": summary.get("n_trades"),
            "exec_wr": summary.get("winrate"),
            "exec_mean_r": summary.get("avg_r"),
            "exec_pf": summary.get("profit_factor"),
            "exec_return_pct": summary.get("return_pct"),
            "exec_max_dd_pct": summary.get("max_drawdown_pct"),
            "exec_pf_2024": y24.get("pf"),
            "exec_return_2024": y24.get("return_pct_approx"),
            "exec_pf_2025": y25.get("pf"),
            "exec_return_2025": y25.get("return_pct_approx"),
            "long_n": (sides.get("LONG") or {}).get("n"),
            "long_pf": (sides.get("LONG") or {}).get("pf"),
            "short_n": (sides.get("SHORT") or {}).get("n"),
            "short_pf": (sides.get("SHORT") or {}).get("pf"),
        }
        rows.append(row)
        detail.append(
            {
                "spread": sp,
                "signal": {"pool": sig_pool, "y2024": sig_24, "y2025": sig_25},
                "execution": summary,
                "sides": sides,
            }
        )
        write_frame(trades, run_dir / "artifacts" / f"trades_spread_{str(sp).replace('.', 'p')}.csv")

    table = pd.DataFrame(rows)
    write_frame(table, run_dir / "artifacts" / "cost_grid_summary.csv")
    (run_dir / "artifacts" / "cost_grid_detail.json").write_text(
        json.dumps(detail, indent=2, default=str), encoding="utf-8"
    )

    # Break-even: highest spread with signal mean_r_net > 0 and exec_pf > 1 (if any)
    sig_nets = [float(x) for x in table["signal_mean_r_net"].tolist()]
    exec_pfs = [float(x) if pd.notna(x) else float("nan") for x in table["exec_pf"].tolist()]
    mono_sig = _monotonic_decreasing(sig_nets)
    # exec mean R monotonic too
    exec_rs = [float(x) if pd.notna(x) else float("nan") for x in table["exec_mean_r"].tolist()]
    mono_exec_r = _monotonic_decreasing(exec_rs)

    be_sig = None
    for sp, mr in zip(table["spread"], table["signal_mean_r_net"]):
        if mr is not None and mr > 0:
            be_sig = float(sp)
    be_exec = None
    for sp, pf in zip(table["spread"], table["exec_pf"]):
        if pf is not None and pf > 1.0:
            be_exec = float(sp)

    pos_ge_020_sig = bool(
        (table.loc[table["spread"] >= 0.20, "signal_mean_r_net"] > 0).any()
    )
    pos_ge_020_exec = bool((table.loc[table["spread"] >= 0.20, "exec_pf"] > 1.0).any())

    # Interpretation
    # ROBUST: signal net>0 at >=0.20 and mono-ish; FRAGILE: only thin at <=0.10; NO EDGE: never >0
    if (table["signal_mean_r_net"] <= 0).all() and (
        table["exec_pf"].fillna(0) <= 1
    ).all():
        verdict = "C_NO_EDGE"
    elif pos_ge_020_sig and mono_sig:
        verdict = "A_COST_ROBUST"
    elif (table.loc[table["spread"] <= 0.10, "signal_mean_r_net"] > 0).any():
        verdict = "B_COST_FRAGILE"
    else:
        verdict = "C_NO_EDGE"

    # Cost robustness PASS if signal mean_r_net>0 at baseline 0.10 AND monotonic non-increasing
    cost_pass = bool(
        float(table.loc[table["spread"] == 0.10, "signal_mean_r_net"].iloc[0]) > 0
        and mono_sig
    )

    decision = {
        "verdict": verdict,
        "cost_robustness_gate": "PASS" if cost_pass else "FAIL",
        "break_even_spread_signal_mean_r_net_gt0": be_sig,
        "break_even_spread_exec_pf_gt1": be_exec,
        "monotonic_signal_mean_r_net": mono_sig,
        "monotonic_exec_mean_r": mono_exec_r,
        "signal_positive_at_spread_ge_0_20": pos_ge_020_sig,
        "exec_pf_gt1_at_spread_ge_0_20": pos_ge_020_exec,
        "note": "Sensitivity only — do not treat max PF spread as selected config.",
    }
    (run_dir / "artifacts" / "cost_grid_decision.json").write_text(
        json.dumps(decision, indent=2), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "gate": decision["cost_robustness_gate"],
            "verdict": verdict,
            "break_even_signal": be_sig,
            "break_even_exec": be_exec,
        },
        run_dir,
    )

    # Pretty summary table
    show_cols = [
        "spread",
        "signal_n",
        "signal_mean_r_net",
        "signal_pf_r",
        "exec_n",
        "exec_mean_r",
        "exec_pf",
        "exec_return_pct",
        "exec_max_dd_pct",
        "exec_pf_2024",
        "exec_pf_2025",
    ]
    print(table[show_cols].to_string(index=False))
    lines = [
        f"verdict={verdict} cost_gate={decision['cost_robustness_gate']}",
        f"break_even_signal={be_sig} break_even_exec={be_exec}",
        f"monotonic_signal_meanR_net={mono_sig} monotonic_exec_meanR={mono_exec_r}",
        f"signal_pos_ge_0.20={pos_ge_020_sig} exec_pf_gt1_ge_0.20={pos_ge_020_exec}",
        "TEST locked. No rule change. No cooldown. Not an optimization.",
    ]
    finalize_run(lines, run_dir)
    log_block("COST GRID V2", lines)
    print(json.dumps(decision, indent=2))
    print(f"\nexperiment -> {run_dir}")


if __name__ == "__main__":
    main()
