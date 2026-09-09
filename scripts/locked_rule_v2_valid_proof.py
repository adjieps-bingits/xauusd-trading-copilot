"""VALID proof for locked_rule_v2 (mask + LATER_ANY / occupancy_c1).

Compares FIRST_ONLY (v1 behavior) vs LATER_ANY (v2) on same locked mask.
Does NOT open TEST. Does not retune thresholds.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, PROJECT_ROOT, write_frame
from tpie.utils import load_config

from capacity_controlled_exp import (  # noqa: E402
    SPREAD,
    _build_universe,
    _classify_c1_occupancy_order,
)
from locked_rule_backtest import load_locked_rule  # noqa: E402
from selection_vs_capacity_norm import (  # noqa: E402
    TOTAL_RISK_PCT,
    _row_from_summary,
    _simulate_selection_one_pos,
)

V2_PATH = PROJECT_ROOT / "config" / "locked_rule_v2.yaml"


def main() -> None:
    cfg = load_config()
    v2 = load_locked_rule(V2_PATH)
    v2["rule"]["spread_price"] = SPREAD
    assert v2["rule"]["selection_policy"] == "LATER_ANY"
    assert v2["rule"]["wave_scheme"] == "occupancy_c1"
    assert float(v2["rule"]["atr_pctile_max"]) == 0.25
    assert list(v2["rule"]["hours_utc"]) == [3, 4, 5, 6]

    df = __import__("pandas").read_parquet(DEFAULT_GOLD)
    if "barrier_trend_r" not in df.columns:
        raise SystemExit("Need barrier_v2 gold (barrier_trend_r).")

    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    print("build universe + occupancy_c1...", flush=True)
    uni = _classify_c1_occupancy_order(_build_universe(valid, v2))
    print(f"  n={len(uni)}", flush=True)

    run_dir = start_run(
        tag="locked_rule_v2_valid_proof",
        cfg={
            "locked_rule_v2": v2,
            "split": "valid",
            "compare": ["FIRST_ONLY", "LATER_ANY"],
            "wave_scheme": "occupancy_c1",
            "risk_pct": TOTAL_RISK_PCT,
            "test_locked": True,
        },
        notes=(
            "VALID proof for locked_rule_v2 = Asia mask + LATER_ANY. "
            "Baseline FIRST_ONLY recorded for contrast. TEST locked."
        ),
        status="EXPLORATORY",
    )
    # snapshot v2 yaml into run
    (run_dir / "artifacts" / "locked_rule_v2_snapshot.yaml").write_text(
        V2_PATH.read_text(encoding="utf-8"), encoding="utf-8"
    )
    write_frame(uni, run_dir / "artifacts" / "signal_universe.csv")

    rows = []
    summaries = {}
    for pol in ["FIRST_ONLY", "LATER_ANY"]:
        tdf, s = _simulate_selection_one_pos(uni, pol)
        write_frame(tdf, run_dir / "artifacts" / f"trades_{pol}.csv")
        summaries[pol] = s
        rows.append(_row_from_summary(s))

    tbl = __import__("pandas").DataFrame(rows)
    write_frame(tbl, run_dir / "artifacts" / "table_v1_vs_v2.csv")

    first, later = summaries["FIRST_ONLY"], summaries["LATER_ANY"]
    gate = {
        "v2_2024_PF_gt_1": (later["year_2024"]["profit_factor"] or 0) > 1.0,
        "v2_2025_PF_gt_1": (later["year_2025"]["profit_factor"] or 0) > 1.0,
        "v2_DD_le_v1": later["max_dd_pct"] <= first["max_dd_pct"],
        "v2_PF_gt_v1": (later["profit_factor"] or 0) > (first["profit_factor"] or 0),
    }
    gate["pass_valid_proof_soft"] = all(
        [gate["v2_2024_PF_gt_1"], gate["v2_2025_PF_gt_1"], gate["v2_DD_le_v1"]]
    )

    payload = {
        "status": "EXPLORATORY",
        "rule_version": "locked_rule_v2",
        "selection_policy": "LATER_ANY",
        "wave_scheme": "occupancy_c1",
        "FIRST_ONLY": first,
        "LATER_ANY": later,
        "gate": gate,
        "note": "Soft VALID proof only. Do not open TEST without explicit decision.",
    }
    (run_dir / "artifacts" / "v2_valid_proof.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "pass_valid_proof_soft": gate["pass_valid_proof_soft"],
            "v1_PF": first["profit_factor"],
            "v2_PF": later["profit_factor"],
            "v1_2025_PF": first["year_2025"]["profit_factor"],
            "v2_2025_PF": later["year_2025"]["profit_factor"],
            "v1_maxDD": first["max_dd_pct"],
            "v2_maxDD": later["max_dd_pct"],
            "v2_n": later["n_executed"],
        },
        run_dir,
    )

    summary_lines = [
        f"v2 LATER_ANY PF={later['profit_factor']:.3f} ret={later['return_pct']:.1f}% "
        f"DD={later['max_dd_pct']:.1f}% n={later['n_executed']}",
        f"v1 FIRST_ONLY PF={first['profit_factor']:.3f} DD={first['max_dd_pct']:.1f}%",
        f"2024/2025 PF v2={later['year_2024']['profit_factor']:.3f}/"
        f"{later['year_2025']['profit_factor']:.3f} | "
        f"v1={first['year_2024']['profit_factor']:.3f}/{first['year_2025']['profit_factor']:.3f}",
        f"soft_gate_pass={gate['pass_valid_proof_soft']} {gate}",
        "TEST still LOCKED. No deploy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("LOCKED RULE V2 VALID PROOF", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
