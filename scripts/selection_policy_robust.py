"""Selection-policy robustness across wave definitions (VALID only).

Schemes:
  - occupancy_c1: virtual one-position overlap (prior diag)
  - gap4h: new wave if gap between consecutive signals > 4 hours
  - asia_day: rank within UTC calendar day

Policies (one position, 1% risk, locked mask): FIRST_ONLY, SECOND_ONLY,
LATER_ANY, SKIP_FIRST_TAKE_NEXT.

Pre-registered soft gate (not a freeze):
  2024_PF > 1 AND 2025_PF > 1 AND maxDD <= FIRST_ONLY maxDD (same scheme).

No threshold/cooldown/TEST. Do not pick a single winner from noise.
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

from capacity_controlled_exp import (  # noqa: E402
    SPREAD,
    SEED,
    N_BOOT,
    _bootstrap_diff_ci,
    _bootstrap_mean_ci,
    _build_universe,
    _classify_c1_occupancy_order,
    _r_stats,
)
from locked_rule_backtest import load_locked_rule  # noqa: E402
from selection_vs_capacity_norm import (  # noqa: E402
    TOTAL_RISK_PCT,
    _row_from_summary,
    _simulate_selection_one_pos,
)

POLICIES = ["FIRST_ONLY", "SECOND_ONLY", "LATER_ANY", "SKIP_FIRST_TAKE_NEXT"]
SCHEMES = ["occupancy_c1", "gap4h", "asia_day"]


def _labels_from_ranks(ranks: list[int]) -> list[str]:
    out = []
    for r in ranks:
        if r == 1:
            out.append("FIRST")
        elif r == 2:
            out.append("SECOND")
        else:
            out.append("THIRD_PLUS")
    return out


def _classify_gap4h(uni: pd.DataFrame, gap_hours: float = 4.0) -> pd.DataFrame:
    out = uni.sort_values("signal_idx").reset_index(drop=True)
    times = pd.to_datetime(out["signal_time"], utc=True)
    ranks: list[int] = []
    rank = 0
    prev = None
    for t in times:
        if prev is None or (t - prev).total_seconds() > gap_hours * 3600.0:
            rank = 1
        else:
            rank += 1
        ranks.append(rank)
        prev = t
    out["occ_order"] = _labels_from_ranks(ranks)
    out["occ_rank"] = ranks
    return out


def _classify_asia_day(uni: pd.DataFrame) -> pd.DataFrame:
    out = uni.sort_values("signal_idx").reset_index(drop=True)
    times = pd.to_datetime(out["signal_time"], utc=True)
    days = times.dt.floor("D")
    ranks: list[int] = []
    rank = 0
    prev_day = None
    for d in days:
        if prev_day is None or d != prev_day:
            rank = 1
        else:
            rank += 1
        ranks.append(rank)
        prev_day = d
    out["occ_order"] = _labels_from_ranks(ranks)
    out["occ_rank"] = ranks
    return out


def _apply_scheme(uni_base: pd.DataFrame, scheme: str) -> pd.DataFrame:
    base = uni_base.drop(columns=["occ_order", "occ_rank"], errors="ignore").copy()
    if scheme == "occupancy_c1":
        return _classify_c1_occupancy_order(base)
    if scheme == "gap4h":
        return _classify_gap4h(base)
    if scheme == "asia_day":
        return _classify_asia_day(base)
    raise ValueError(scheme)


def _order_expectancy(uni: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for label in ["FIRST", "SECOND", "THIRD_PLUS", "LATER"]:
        if label == "LATER":
            part = uni[uni["occ_order"].isin(["SECOND", "THIRD_PLUS"])]
        else:
            part = uni[uni["occ_order"] == label]
        st = _r_stats(part["barrier_r"], part["barrier_r_net"])
        row = {"order": label, **st}
        for y in [2024, 2025]:
            yp = part[part["year"] == y]
            ys = _r_stats(yp["barrier_r"], yp["barrier_r_net"])
            row[f"{y}_n"] = ys["n"]
            row[f"{y}_mean_r_net"] = ys["mean_r_net"]
            row[f"{y}_pf_r"] = ys["pf_r"]
        rows.append(row)
    return pd.DataFrame(rows)


def _gate(summary: dict, first_dd: float | None) -> dict:
    pf24 = summary["year_2024"]["profit_factor"]
    pf25 = summary["year_2025"]["profit_factor"]
    dd = summary["max_dd_pct"]
    ok_years = (
        pf24 is not None
        and pf25 is not None
        and pf24 > 1.0
        and pf25 > 1.0
    )
    ok_dd = first_dd is not None and dd is not None and dd <= first_dd + 1e-9
    return {
        "pass_dual_year_pf": ok_years,
        "pass_dd_vs_first": ok_dd,
        "pass_gate": bool(ok_years and ok_dd),
        "2024_PF": pf24,
        "2025_PF": pf25,
        "maxDD": dd,
        "first_DD_ref": first_dd,
    }


def main() -> None:
    cfg = load_config()
    rule = load_locked_rule()
    rule["rule"]["spread_price"] = SPREAD
    assert float(rule["rule"]["atr_pctile_max"]) == 0.25
    assert list(rule["rule"]["hours_utc"]) == [3, 4, 5, 6]

    df = pd.read_parquet(DEFAULT_GOLD)
    if "barrier_trend_r" not in df.columns:
        raise SystemExit("Need barrier_v2 gold (barrier_trend_r).")

    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    print("build universe...", flush=True)
    uni_base = _build_universe(valid, rule)
    print(f"  n={len(uni_base)}", flush=True)

    run_dir = start_run(
        tag="selection_policy_robust_v1",
        cfg={
            "locked_rule": rule,
            "spread": SPREAD,
            "split": "valid",
            "schemes": SCHEMES,
            "policies": POLICIES,
            "risk_pct": TOTAL_RISK_PCT,
            "bootstrap_seed": SEED,
            "bootstrap_n": N_BOOT,
            "gate": "2024_PF>1 & 2025_PF>1 & maxDD<=FIRST_ONLY_DD (same scheme)",
            "purpose": "selection_policy_wave_definition_robustness",
        },
        notes=(
            "Robustness of selection policies across occupancy/gap4h/asia_day wave defs. "
            "TEST locked. Locked mask frozen. Soft gate only — no auto-promote."
        ),
        status="EXPLORATORY",
    )
    write_frame(uni_base, run_dir / "artifacts" / "signal_universe_base.csv")

    all_policy_rows = []
    all_order_rows = []
    boot_rows = []
    gate_rows = []
    detail: dict = {}

    for scheme in SCHEMES:
        print(f"scheme={scheme}", flush=True)
        uni = _apply_scheme(uni_base, scheme)
        write_frame(uni, run_dir / "artifacts" / f"universe_{scheme}.csv")

        ot = _order_expectancy(uni)
        ot.insert(0, "scheme", scheme)
        all_order_rows.append(ot)

        # signal-level bootstrap FIRST vs LATER
        first_s = uni[uni["occ_order"] == "FIRST"]["barrier_r_net"].to_numpy()
        later_s = uni[uni["occ_order"].isin(["SECOND", "THIRD_PLUS"])]["barrier_r_net"].to_numpy()
        boot = {
            "scheme": scheme,
            "first_mean_r_net": _bootstrap_mean_ci(first_s, seed=SEED),
            "later_mean_r_net": _bootstrap_mean_ci(later_s, seed=SEED + 1),
            "later_minus_first": _bootstrap_diff_ci(later_s, first_s, seed=SEED + 2),
        }
        for y, yseed in [(2024, 100), (2025, 200)]:
            f = uni[(uni["occ_order"] == "FIRST") & (uni["year"] == y)]["barrier_r_net"].to_numpy()
            l = uni[
                (uni["occ_order"].isin(["SECOND", "THIRD_PLUS"])) & (uni["year"] == y)
            ]["barrier_r_net"].to_numpy()
            boot[f"year_{y}"] = {
                "first": _bootstrap_mean_ci(f, seed=SEED + yseed),
                "later": _bootstrap_mean_ci(l, seed=SEED + yseed + 1),
                "later_minus_first": _bootstrap_diff_ci(l, f, seed=SEED + yseed + 2),
            }
        boot_rows.append(boot)

        scheme_summaries = {}
        for pol in POLICIES:
            tdf, summary = _simulate_selection_one_pos(uni, pol)
            write_frame(tdf, run_dir / "artifacts" / f"trades_{scheme}_{pol}.csv")
            # trade-level bootstrap meanR
            r = tdf["r_multiple"].to_numpy() if len(tdf) else np.array([])
            summary["bootstrap_mean_r"] = _bootstrap_mean_ci(r, seed=SEED + hash(scheme + pol) % 10000)
            scheme_summaries[pol] = summary
            row = _row_from_summary(summary)
            row["scheme"] = scheme
            all_policy_rows.append(row)

        first_dd = scheme_summaries["FIRST_ONLY"]["max_dd_pct"]
        for pol in POLICIES:
            g = _gate(scheme_summaries[pol], first_dd)
            gate_rows.append({"scheme": scheme, "policy": pol, **g})

        # does LATER beat FIRST on overall PF and 2025 PF?
        fsum = scheme_summaries["FIRST_ONLY"]
        detail[scheme] = {
            "order_table": ot.to_dict(orient="records"),
            "policies": scheme_summaries,
            "bootstrap_signal": boot,
            "later_pf_gt_first": (
                scheme_summaries["LATER_ANY"]["profit_factor"] is not None
                and fsum["profit_factor"] is not None
                and scheme_summaries["LATER_ANY"]["profit_factor"] > fsum["profit_factor"]
            ),
            "later_2025_pf_gt_first": (
                scheme_summaries["LATER_ANY"]["year_2025"]["profit_factor"] is not None
                and fsum["year_2025"]["profit_factor"] is not None
                and scheme_summaries["LATER_ANY"]["year_2025"]["profit_factor"]
                > fsum["year_2025"]["profit_factor"]
            ),
            "second_2025_pf_gt_first": (
                scheme_summaries["SECOND_ONLY"]["year_2025"]["profit_factor"] is not None
                and fsum["year_2025"]["profit_factor"] is not None
                and scheme_summaries["SECOND_ONLY"]["year_2025"]["profit_factor"]
                > fsum["year_2025"]["profit_factor"]
            ),
        }

    policy_tbl = pd.DataFrame(all_policy_rows)
    order_tbl = pd.concat(all_order_rows, ignore_index=True)
    gate_tbl = pd.DataFrame(gate_rows)
    write_frame(policy_tbl, run_dir / "artifacts" / "table_policy_by_scheme.csv")
    write_frame(order_tbl, run_dir / "artifacts" / "table_order_by_scheme.csv")
    write_frame(gate_tbl, run_dir / "artifacts" / "table_gates.csv")

    # stability rollup
    later_beats = {s: detail[s]["later_pf_gt_first"] for s in SCHEMES}
    later_2025 = {s: detail[s]["later_2025_pf_gt_first"] for s in SCHEMES}
    second_2025 = {s: detail[s]["second_2025_pf_gt_first"] for s in SCHEMES}
    gates_pass = gate_tbl[gate_tbl["pass_gate"]]

    # policies that pass gate in ALL schemes
    pass_counts = (
        gate_tbl[gate_tbl["pass_gate"]].groupby("policy").size().to_dict()
        if len(gates_pass)
        else {}
    )
    stable_pass = [p for p in POLICIES if pass_counts.get(p, 0) == len(SCHEMES)]

    answers = {
        "1_later_beats_first_all_schemes": all(later_beats.values()),
        "1_detail": later_beats,
        "2_later_beats_first_2025_all_schemes": all(later_2025.values()),
        "2_detail": later_2025,
        "3_second_beats_first_2025_all_schemes": all(second_2025.values()),
        "3_detail": second_2025,
        "4_policies_passing_gate_all_schemes": stable_pass,
        "4_gate_pass_counts": pass_counts,
        "5_verdict": (
            "ROBUST_SELECTION_SIGNAL"
            if all(later_beats.values()) and all(later_2025.values())
            else (
                "PARTIAL_ROBUST"
                if sum(later_beats.values()) >= 2 and sum(later_2025.values()) >= 2
                else "SCHEME_SENSITIVE"
            )
        ),
        "6_next": (
            "If ROBUST/PARTIAL: consider candidate locked_rule_v2 = mask + one selection policy "
            "that passes gate on >=2 schemes — still VALID only, no TEST. "
            "If SCHEME_SENSITIVE: do not promote; inspect wave definition dependence."
        ),
    }

    payload = {
        "status": "EXPLORATORY",
        "answers": answers,
        "bootstrap": boot_rows,
        "gates": gate_rows,
        "detail_flags": {
            s: {
                "later_pf_gt_first": detail[s]["later_pf_gt_first"],
                "later_2025_pf_gt_first": detail[s]["later_2025_pf_gt_first"],
                "second_2025_pf_gt_first": detail[s]["second_2025_pf_gt_first"],
            }
            for s in SCHEMES
        },
        "note": "Soft gate only. No auto-promote to locked rule. TEST locked.",
    }
    # trim huge policy dicts from payload — keep summaries metrics only
    slim_policies = {}
    for s in SCHEMES:
        slim_policies[s] = {
            pol: {
                k: detail[s]["policies"][pol][k]
                for k in (
                    "label",
                    "n_executed",
                    "mean_r",
                    "profit_factor",
                    "return_pct",
                    "max_dd_pct",
                    "year_2024",
                    "year_2025",
                    "bootstrap_mean_r",
                    "eligible_mean_r_net",
                )
                if k in detail[s]["policies"][pol]
            }
            for pol in POLICIES
        }
    payload["policy_summaries"] = slim_policies

    (run_dir / "artifacts" / "robustness_diagnosis.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": answers["5_verdict"],
            "later_beats_all_schemes": answers["1_later_beats_first_all_schemes"],
            "later_2025_beats_all": answers["2_later_beats_first_2025_all_schemes"],
            "stable_gate_policies": stable_pass,
            "gate_pass_counts": pass_counts,
        },
        run_dir,
    )

    (run_dir / "artifacts" / "ROBUST_REPORT.md").write_text(
        "\n".join(
            [
                "# Selection policy robustness",
                "",
                "## Order expectancy by scheme",
                "",
                order_tbl.to_string(index=False),
                "",
                "## Policy backtests by scheme",
                "",
                policy_tbl.to_string(index=False),
                "",
                "## Gates",
                "",
                gate_tbl.to_string(index=False),
                "",
                "## Answers",
                "",
                *[f"- **{k}**: {v}" for k, v in answers.items()],
                "",
                "## Bootstrap (signal-level later-first)",
                "",
                "```json",
                json.dumps(boot_rows, indent=2, default=str),
                "```",
                "",
            ]
        ),
        encoding="utf-8",
    )

    summary_lines = [
        f"verdict={answers['5_verdict']}",
        f"LATER>FIRST PF all schemes={answers['1_later_beats_first_all_schemes']} {later_beats}",
        f"LATER>FIRST 2025 all={answers['2_later_beats_first_2025_all_schemes']} {later_2025}",
        f"gate pass all-schemes policies={stable_pass} counts={pass_counts}",
        "Soft gate only. No promote. TEST locked.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("SELECTION POLICY ROBUST", summary_lines)
    print(f"DONE {run_dir}")
    print(json.dumps(answers, indent=2, default=str))


if __name__ == "__main__":
    main()
