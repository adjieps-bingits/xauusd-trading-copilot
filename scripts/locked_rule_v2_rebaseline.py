"""VALID re-baseline: locked rule mask + barrier_v2 R labels (no ML, no TEST, no cooldown).

Compares execution-aligned label expectancy (v2) on the frozen filter.
Also re-runs locked execution backtest for journal consistency.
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
from tpie.labels import add_barrier_labels, add_reversal_labels
from tpie.logging_util import log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, DEFAULT_SILVER, write_frame
from tpie.utils import load_config

from locked_rule_backtest import load_locked_rule, simulate_rule, _signal_mask  # noqa: E402


def main() -> None:
    cfg = load_config()
    cfg = {
        **cfg,
        "barrier": {
            **(cfg.get("barrier") or {}),
            "enabled": True,
            "semantics_version": "barrier_v2",
            "sl_atr": 1.0,
            "tp_atr": 2.0,
            "max_hold_bars": 16,
            "side_mode": "trend",
            "compute_both": True,
            "same_bar": "sl_first",
            "neither": "exclude",
        },
    }
    rule = load_locked_rule()

    silver = pd.read_parquet(DEFAULT_SILVER)
    drop = [
        c
        for c in silver.columns
        if c.startswith("y_")
        or c.startswith("barrier_")
        or c
        in {
            "approach_dir",
            "fwd_max_up_atr",
            "fwd_max_down_atr",
            "first_hit_dir",
            "label_ambiguous",
        }
    ]
    base = silver.drop(columns=drop, errors="ignore")
    labeled = add_reversal_labels(base, cfg)
    labeled = add_barrier_labels(labeled, cfg)
    write_frame(labeled, DEFAULT_GOLD)
    assert labeled.attrs.get("barrier_semantics", {}).get("version") == "barrier_v2"

    splits = chronological_split(labeled, cfg)
    valid = splits["valid"].reset_index(drop=True)
    dt = pd.to_datetime(valid["datetime"], utc=True)
    mask = _signal_mask(valid, rule) & valid["barrier_trend_r"].notna()
    spread = float(rule["rule"]["spread_price"])
    sl = float(rule["rule"]["sl_atr"])
    cost = spread / (sl * valid["atr"].replace(0, np.nan))
    r = valid["barrier_trend_r"]
    r_net = r - cost

    def pack(m: pd.Series) -> dict:
        rr = r[m].dropna()
        rn = r_net[m].loc[rr.index]
        if rr.empty:
            return {"n": 0}
        gw = float(rn[rn > 0].sum()) if (rn > 0).any() else 0.0
        gl = float((-rn[rn <= 0]).sum()) if (rn <= 0).any() else 0.0
        return {
            "n": int(len(rr)),
            "winrate": float((rr > 0).mean()),
            "mean_r": float(rr.mean()),
            "mean_r_net": float(rn.mean()),
            "pf_r": (gw / gl) if gl > 0 else None,
        }

    exp = {
        "pool": pack(mask),
        "y2024": pack(mask & (dt.dt.year == 2024)),
        "y2025": pack(mask & (dt.dt.year == 2025)),
        "semantics": labeled.attrs.get("barrier_semantics"),
        "spread": spread,
    }

    run_dir = start_run(
        tag="locked_rule_v2_rebaseline_valid",
        cfg={"barrier": cfg["barrier"], "locked_rule": rule},
        notes="barrier_v2 expectancy on frozen locked mask + execution BT; TEST locked.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "v2_expectancy.json").write_text(
        json.dumps(exp, indent=2, default=str), encoding="utf-8"
    )

    trades, summary = simulate_rule(valid, rule)
    write_frame(trades, run_dir / "artifacts" / "locked_rule_trades.csv")
    (run_dir / "artifacts" / "locked_rule_summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )

    dual = (
        (exp["y2024"].get("mean_r_net") or -1) > 0
        and (exp["y2025"].get("mean_r_net") or -1) > 0
    )
    write_metrics(
        {
            "status": "EXPLORATORY",
            "gate": "PASS_SOFT" if dual else "FAIL",
            "bt_profit_factor": summary.get("profit_factor"),
            "bt_return_pct": summary.get("return_pct"),
            "bt_max_dd_pct": summary.get("max_drawdown_pct"),
            "v2_mean_r_net_pool": exp["pool"].get("mean_r_net"),
            "v2_mean_r_net_2024": exp["y2024"].get("mean_r_net"),
            "v2_mean_r_net_2025": exp["y2025"].get("mean_r_net"),
        },
        run_dir,
    )
    lines = [
        f"v2_expectancy pool={exp['pool']}",
        f"v2_2024={exp['y2024']}",
        f"v2_2025={exp['y2025']}",
        f"dual_year_v2_net={'YES' if dual else 'NO'}",
        f"exec_bt PF={summary.get('profit_factor')} ret%={summary.get('return_pct')} "
        f"DD%={summary.get('max_drawdown_pct')}",
        f"exec_2024={summary.get('year_2024')}",
        f"exec_2025={summary.get('year_2025')}",
        "TEST locked. No cooldown.",
    ]
    finalize_run(lines, run_dir)
    log_block("LOCKED RULE V2 REBASELINE", lines)
    print(json.dumps({"expectancy_v2": exp, "execution_bt": summary}, indent=2, default=str))


if __name__ == "__main__":
    main()
