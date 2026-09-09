"""ONE-SHOT TEST for locked_rule_v2 (LATER_ANY / occupancy_c1).

IMPORTANT:
  - Policy/mask frozen before this run — do not retune after seeing results.
  - Occupancy waves classified on FULL timeline so TEST boundary is not reset cold.
  - Metrics reported on TEST-window trades only (fresh 10k book on those trades).
  - FIRST_ONLY logged for contrast only — not for picking.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import pandas as pd

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, PROJECT_ROOT, write_frame
from tpie.utils import load_config

from capacity_controlled_exp import (  # noqa: E402
    SPREAD,
    START_EQUITY,
    _build_universe,
    _classify_c1_occupancy_order,
)
from locked_rule_backtest import load_locked_rule  # noqa: E402
from selection_vs_capacity_norm import (  # noqa: E402
    TOTAL_RISK_PCT,
    _pf_pnl,
    _simulate_selection_one_pos,
)

V2_PATH = PROJECT_ROOT / "config" / "locked_rule_v2.yaml"
VALID_PROOF = "20260908_040109_locked_rule_v2_valid_proof"


def _rescore_window(tdf: pd.DataFrame, start_equity: float = START_EQUITY) -> dict:
    """PF / return / DD on a trade subset with fresh equity walk."""
    if tdf.empty:
        return {
            "n_executed": 0,
            "mean_r": None,
            "wr": None,
            "profit_factor": None,
            "return_pct": None,
            "max_dd_pct": None,
            "end_equity": start_equity,
        }
    part = tdf.sort_values("signal_idx").reset_index(drop=True)
    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    pnls = []
    for _, row in part.iterrows():
        # rebuild pnl at 1% of *current* equity from r_multiple
        risk_cash = equity * (TOTAL_RISK_PCT / 100.0)
        pnl = float(row["r_multiple"]) * risk_cash
        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        pnls.append(pnl)
    scored = part.copy()
    scored["pnl"] = pnls
    scored["equity"] = None  # not path-identical to incremental column
    return {
        "n_executed": int(len(scored)),
        "mean_r": float(scored["r_multiple"].mean()),
        "mean_barrier_r_net": float(scored["barrier_r_net"].dropna().mean())
        if scored["barrier_r_net"].notna().any()
        else None,
        "wr": float((scored["pnl"] > 0).mean()),
        "profit_factor": _pf_pnl(scored),
        "return_pct": float((equity - start_equity) / start_equity * 100.0),
        "max_dd_pct": float(max_dd * 100.0),
        "end_equity": float(equity),
        "trades": scored,
    }


def main() -> None:
    cfg = load_config()
    v2 = load_locked_rule(V2_PATH)
    v2["rule"]["spread_price"] = SPREAD
    assert v2["rule"]["selection_policy"] == "LATER_ANY"
    assert v2["rule"]["wave_scheme"] == "occupancy_c1"

    df = pd.read_parquet(DEFAULT_GOLD)
    if "barrier_trend_r" not in df.columns:
        raise SystemExit("Need barrier_v2 gold (barrier_trend_r).")

    parts = chronological_split(df, cfg)
    test = parts["test"].reset_index(drop=True)
    t0 = pd.to_datetime(test["datetime"], utc=True).min()
    t1 = pd.to_datetime(test["datetime"], utc=True).max()
    print(f"TEST window: {t0} → {t1}  bars={len(test)}", flush=True)
    print("WARNING: ONE-SHOT TEST — do not retune after this.", flush=True)

    # Full timeline for correct occupancy / one-pos state into TEST
    full = df.reset_index(drop=True)
    print("build FULL universe + occupancy_c1...", flush=True)
    uni_all = _classify_c1_occupancy_order(_build_universe(full, v2))
    st = pd.to_datetime(uni_all["signal_time"], utc=True)
    uni_test = uni_all[(st >= t0) & (st <= t1)].copy()
    print(f"  signals all={len(uni_all)} test_window={len(uni_test)}", flush=True)

    run_dir = start_run(
        tag="locked_rule_v2_test_oneshot",
        cfg={
            "locked_rule_v2": v2,
            "split": "test",
            "test_window": {"start": str(t0), "end": str(t1), "n_bars": len(test)},
            "wave_scheme": "occupancy_c1",
            "selection_policy": "LATER_ANY",
            "valid_proof_ref": VALID_PROOF,
            "one_shot": True,
            "no_retune": True,
        },
        notes=(
            "ONE-SHOT TEST for locked_rule_v2 LATER_ANY. "
            "Occupancy classified on full timeline; metrics on TEST trades only. "
            "Do not retune. FIRST_ONLY contrast only."
        ),
        status="TEST_ONE_SHOT",
    )
    (run_dir / "artifacts" / "locked_rule_v2_snapshot.yaml").write_text(
        V2_PATH.read_text(encoding="utf-8"), encoding="utf-8"
    )
    write_frame(uni_test, run_dir / "artifacts" / "signal_universe_test.csv")

    results = {}
    rows = []
    for pol in ["FIRST_ONLY", "LATER_ANY"]:
        # Simulate on FULL universe so state carries into TEST
        tdf_all, _ = _simulate_selection_one_pos(uni_all, pol)
        write_frame(tdf_all, run_dir / "artifacts" / f"trades_all_{pol}.csv")
        if tdf_all.empty:
            tdf_test = tdf_all
        else:
            ts = pd.to_datetime(tdf_all["signal_time"], utc=True)
            tdf_test = tdf_all[(ts >= t0) & (ts <= t1)].copy()
        write_frame(tdf_test, run_dir / "artifacts" / f"trades_test_{pol}.csv")
        scored = _rescore_window(tdf_test)
        trades_scored = scored.pop("trades", pd.DataFrame())
        if len(trades_scored):
            write_frame(trades_scored, run_dir / "artifacts" / f"trades_test_rescored_{pol}.csv")
        # signal expectancy in TEST window by policy eligibility
        if pol == "FIRST_ONLY":
            elig = uni_test[uni_test["occ_order"] == "FIRST"]
        else:
            elig = uni_test[uni_test["occ_order"].isin(["SECOND", "THIRD_PLUS"])]
        from capacity_controlled_exp import _r_stats

        elig_stats = _r_stats(elig["barrier_r"], elig["barrier_r_net"])
        summary = {
            "label": pol,
            **{k: scored[k] for k in scored},
            "n_signals_test": int(len(uni_test)),
            "eligible_n_test": elig_stats["n"],
            "eligible_mean_r_net_test": elig_stats["mean_r_net"],
            "eligible_pf_r_test": elig_stats["pf_r"],
        }
        results[pol] = summary
        rows.append(
            {
                "label": pol,
                "n_exec": summary["n_executed"],
                "meanR": summary["mean_r"],
                "PF": summary["profit_factor"],
                "return_pct": summary["return_pct"],
                "maxDD": summary["max_dd_pct"],
                "eligible_mean_r_net": summary["eligible_mean_r_net_test"],
                "n_signals_test": summary["n_signals_test"],
            }
        )

    tbl = pd.DataFrame(rows)
    write_frame(tbl, run_dir / "artifacts" / "table_test_v1_vs_v2.csv")

    v2 = results["LATER_ANY"]
    v1 = results["FIRST_ONLY"]
    # Soft readout only — not for re-optimization
    readout = {
        "v2_PF": v2["profit_factor"],
        "v2_return_pct": v2["return_pct"],
        "v2_maxDD": v2["max_dd_pct"],
        "v2_n": v2["n_executed"],
        "v2_meanR": v2["mean_r"],
        "v1_PF": v1["profit_factor"],
        "v1_n": v1["n_executed"],
        "v2_eligible_mean_r_net": v2["eligible_mean_r_net_test"],
        "pass_pf_gt_1": (v2["profit_factor"] is not None and v2["profit_factor"] > 1.0),
        "pass_n_ge_30": v2["n_executed"] >= 30,
    }

    payload = {
        "status": "TEST_ONE_SHOT",
        "test_window": {"start": str(t0), "end": str(t1)},
        "valid_proof_ref": VALID_PROOF,
        "LATER_ANY": v2,
        "FIRST_ONLY": v1,
        "readout": readout,
        "warning": "ONE-SHOT. Do not retune rule/policy after this result.",
    }
    (run_dir / "artifacts" / "test_oneshot.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "TEST_ONE_SHOT",
            "v2_PF": v2["profit_factor"],
            "v2_return_pct": v2["return_pct"],
            "v2_maxDD": v2["max_dd_pct"],
            "v2_n": v2["n_executed"],
            "v2_meanR": v2["mean_r"],
            "v1_PF": v1["profit_factor"],
            "pass_pf_gt_1": readout["pass_pf_gt_1"],
            "pass_n_ge_30": readout["pass_n_ge_30"],
        },
        run_dir,
    )

    # stamp config note (non-destructive append via experiment only)
    summary_lines = [
        f"TEST {t0.date()}→{t1.date()} bars={len(test)}",
        f"v2 LATER_ANY n={v2['n_executed']} PF={v2['profit_factor']} "
        f"ret={v2['return_pct']} DD={v2['max_dd_pct']} meanR={v2['mean_r']}",
        f"v1 FIRST_ONLY n={v1['n_executed']} PF={v1['profit_factor']} "
        f"ret={v1['return_pct']} DD={v1['max_dd_pct']}",
        f"readout pass_pf_gt_1={readout['pass_pf_gt_1']} pass_n_ge_30={readout['pass_n_ge_30']}",
        "ONE-SHOT complete. DO NOT RETUNE.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("LOCKED RULE V2 TEST ONE-SHOT", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
