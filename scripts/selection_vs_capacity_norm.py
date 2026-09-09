"""Risk-normalized capacity + selection-policy diagnostic (VALID only).

Locked signal universe unchanged. No threshold/cooldown/spread/TEST optimization.
Compares:
  A) Capacity C1/C2/C3/C_ALL with FIXED total risk budget (=1% equity)
  B) One-position selection policies: FIRST / SECOND / THIRD+ / SKIP_FIRST / LATER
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
    START_EQUITY,
    _build_universe,
    _classify_c1_occupancy_order,
    _r_stats,
    _year_isolated_dd,
)
from locked_rule_backtest import load_locked_rule  # noqa: E402

TOTAL_RISK_PCT = 1.0  # portfolio budget when all concurrent slots used


def _pf_pnl(part: pd.DataFrame) -> float | None:
    if part.empty:
        return None
    gw = float(part.loc[part["pnl"] > 0, "pnl"].sum())
    gl = float((-part.loc[part["pnl"] <= 0, "pnl"]).sum())
    return (gw / gl) if gl > 0 else None


def _summarize_trades(
    tdf: pd.DataFrame,
    *,
    label: str,
    n_universe: int,
    start_equity: float,
    max_dd: float,
    extra: dict | None = None,
) -> dict:
    n_exec = int(len(tdf))
    out = {
        "label": label,
        "n_universe": n_universe,
        "n_executed": n_exec,
        "execution_rate": (n_exec / n_universe) if n_universe else None,
        "mean_r": float(tdf["r_multiple"].mean()) if n_exec else None,
        "mean_barrier_r_net": (
            float(tdf["barrier_r_net"].dropna().mean()) if n_exec else None
        ),
        "wr": float((tdf["pnl"] > 0).mean()) if n_exec else None,
        "profit_factor": _pf_pnl(tdf) if n_exec else None,
        "return_pct": (
            float((float(tdf["equity"].iloc[-1]) - start_equity) / start_equity * 100.0)
            if n_exec
            else None
        ),
        "max_dd_pct": float(max_dd * 100.0),
        "end_equity": float(tdf["equity"].iloc[-1]) if n_exec else start_equity,
    }
    for y in [2024, 2025]:
        part = tdf[tdf["year"] == y] if n_exec else pd.DataFrame()
        out[f"year_{y}"] = {
            "n": int(len(part)),
            "mean_r": float(part["r_multiple"].mean()) if len(part) else None,
            "mean_barrier_r_net": (
                float(part["barrier_r_net"].dropna().mean()) if len(part) else None
            ),
            "profit_factor": _pf_pnl(part) if len(part) else None,
            "return_pct_approx": (
                float(part["pnl"].sum() / start_equity * 100.0) if len(part) else None
            ),
            "max_dd_pct_isolated": _year_isolated_dd(tdf, y, start_equity) if n_exec else None,
        }
    if extra:
        out.update(extra)
    return out


def _simulate_capacity_risk_norm(
    uni: pd.DataFrame,
    max_positions: int | None,
    *,
    total_risk_pct: float = TOTAL_RISK_PCT,
    start_equity: float = START_EQUITY,
) -> tuple[pd.DataFrame, dict]:
    """Concurrent slots allowed; each NEW trade risks total_risk/cap (C_ALL: /open+1)."""
    rows = uni.sort_values("signal_idx").reset_index(drop=True)
    fixed_cap = None if max_positions is None else int(max_positions)
    hard_cap = 10**9 if fixed_cap is None else fixed_cap

    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    open_exits: list[int] = []
    trades: list[dict] = []

    for _, row in rows.iterrows():
        i = int(row["signal_idx"])
        open_exits = [e for e in open_exits if e >= i]
        if len(open_exits) >= hard_cap:
            continue

        # risk-normalized: split budget across intended concurrent slots
        if fixed_cap is not None:
            risk_pct = total_risk_pct / float(fixed_cap)
        else:
            risk_pct = total_risk_pct / float(len(open_exits) + 1)

        sl_dist = float(row["sl_dist"])
        risk_cash = equity * (risk_pct / 100.0)
        if sl_dist <= 0 or risk_cash <= 0:
            continue

        r_mult = float(row["r_multiple"])
        pnl = float(r_mult * risk_cash)
        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        open_exits.append(int(row["exit_i"]))
        trades.append(
            {
                "signal_idx": i,
                "signal_time": row["signal_time"],
                "year": int(row["year"]),
                "occ_order": row["occ_order"],
                "entry_time": row["entry_time"],
                "exit_time": row["exit_time"],
                "side": row["side"],
                "hold_bars": int(row["hold_bars"]),
                "r_multiple": r_mult,
                "barrier_r_net": row["barrier_r_net"],
                "risk_pct_used": risk_pct,
                "pnl": pnl,
                "equity": float(equity),
                "reason": row["reason"],
            }
        )

    tdf = pd.DataFrame(trades)
    label = "C_ALL_norm" if fixed_cap is None else f"C{fixed_cap}_norm"
    summary = _summarize_trades(
        tdf,
        label=label,
        n_universe=len(uni),
        start_equity=start_equity,
        max_dd=max_dd,
        extra={
            "sizing": (
                f"{total_risk_pct}% / {fixed_cap} per new trade"
                if fixed_cap is not None
                else f"{total_risk_pct}% / (open+1) per new trade"
            ),
            "max_positions": fixed_cap if fixed_cap is not None else "ALL",
        },
    )
    return tdf, summary


def _simulate_selection_one_pos(
    uni: pd.DataFrame,
    policy: str,
    *,
    risk_pct: float = TOTAL_RISK_PCT,
    start_equity: float = START_EQUITY,
) -> tuple[pd.DataFrame, dict]:
    """One concurrent position; filter which occupancy-order signals may enter when flat.

    occ_order is precomputed under virtual C1 occupancy (same as prior diag).
    Policies:
      FIRST_ONLY, SECOND_ONLY, THIRD_PLUS_ONLY, LATER_ANY,
      SKIP_FIRST_TAKE_NEXT (= first eligible LATER signal per virtual wave, when flat)
    """
    rows = uni.sort_values("signal_idx").reset_index(drop=True)
    # wave id: each FIRST starts a new wave; following SECOND/THIRD+ inherit
    wave_ids = []
    wid = 0
    for _, row in rows.iterrows():
        if row["occ_order"] == "FIRST":
            wid += 1
        wave_ids.append(wid)
    rows = rows.copy()
    rows["wave_id"] = wave_ids

    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    busy_until = -1
    trades: list[dict] = []
    waves_taken: set[int] = set()

    for _, row in rows.iterrows():
        i = int(row["signal_idx"])
        if i <= busy_until:
            continue

        order = str(row["occ_order"])
        wave = int(row["wave_id"])
        ok = False
        if policy == "FIRST_ONLY":
            ok = order == "FIRST"
        elif policy == "SECOND_ONLY":
            ok = order == "SECOND"
        elif policy == "THIRD_PLUS_ONLY":
            ok = order == "THIRD_PLUS"
        elif policy == "LATER_ANY":
            ok = order in ("SECOND", "THIRD_PLUS")
        elif policy == "SKIP_FIRST_TAKE_NEXT":
            # one later signal per wave, prefer earliest later (SECOND then THIRD+)
            ok = order in ("SECOND", "THIRD_PLUS") and wave not in waves_taken
        else:
            raise ValueError(policy)

        if not ok:
            continue

        sl_dist = float(row["sl_dist"])
        risk_cash = equity * (risk_pct / 100.0)
        if sl_dist <= 0 or risk_cash <= 0:
            continue

        r_mult = float(row["r_multiple"])
        pnl = float(r_mult * risk_cash)
        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        busy_until = int(row["exit_i"])
        waves_taken.add(wave)
        trades.append(
            {
                "signal_idx": i,
                "signal_time": row["signal_time"],
                "year": int(row["year"]),
                "occ_order": order,
                "wave_id": wave,
                "entry_time": row["entry_time"],
                "exit_time": row["exit_time"],
                "side": row["side"],
                "hold_bars": int(row["hold_bars"]),
                "r_multiple": r_mult,
                "barrier_r_net": row["barrier_r_net"],
                "risk_pct_used": risk_pct,
                "pnl": pnl,
                "equity": float(equity),
                "reason": row["reason"],
            }
        )

    tdf = pd.DataFrame(trades)
    # signal-level quality of the *eligible* set (not only executed)
    if policy == "FIRST_ONLY":
        elig = uni[uni["occ_order"] == "FIRST"]
    elif policy == "SECOND_ONLY":
        elig = uni[uni["occ_order"] == "SECOND"]
    elif policy == "THIRD_PLUS_ONLY":
        elig = uni[uni["occ_order"] == "THIRD_PLUS"]
    elif policy in ("LATER_ANY", "SKIP_FIRST_TAKE_NEXT"):
        elig = uni[uni["occ_order"].isin(["SECOND", "THIRD_PLUS"])]
    else:
        elig = uni
    elig_stats = _r_stats(elig["barrier_r"], elig["barrier_r_net"])

    summary = _summarize_trades(
        tdf,
        label=policy,
        n_universe=len(uni),
        start_equity=start_equity,
        max_dd=max_dd,
        extra={
            "sizing": f"{risk_pct}% per trade (one position)",
            "eligible_n": elig_stats["n"],
            "eligible_mean_r_net": elig_stats["mean_r_net"],
            "eligible_pf_r": elig_stats["pf_r"],
        },
    )
    return tdf, summary


def _row_from_summary(s: dict) -> dict:
    return {
        "label": s["label"],
        "n_exec": s["n_executed"],
        "exec_rate": s["execution_rate"],
        "meanR": s["mean_r"],
        "meanR_barrier_net": s.get("mean_barrier_r_net"),
        "PF": s["profit_factor"],
        "return_pct": s["return_pct"],
        "maxDD": s["max_dd_pct"],
        "2024_PF": s["year_2024"]["profit_factor"],
        "2024_ret": s["year_2024"]["return_pct_approx"],
        "2024_DD": s["year_2024"]["max_dd_pct_isolated"],
        "2024_meanR": s["year_2024"]["mean_r"],
        "2025_PF": s["year_2025"]["profit_factor"],
        "2025_ret": s["year_2025"]["return_pct_approx"],
        "2025_DD": s["year_2025"]["max_dd_pct_isolated"],
        "2025_meanR": s["year_2025"]["mean_r"],
        "sizing": s.get("sizing"),
        "eligible_mean_r_net": s.get("eligible_mean_r_net"),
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
    uni = _classify_c1_occupancy_order(_build_universe(valid, rule))
    print(f"  n={len(uni)}", flush=True)

    run_dir = start_run(
        tag="selection_vs_capacity_norm_v1",
        cfg={
            "locked_rule": rule,
            "spread": SPREAD,
            "split": "valid",
            "total_risk_pct": TOTAL_RISK_PCT,
            "purpose": "risk_norm_capacity_plus_selection_policy",
            "note": "No winner picking. TEST locked. Locked mask frozen.",
        },
        notes=(
            "Risk-normalized capacity (1% total budget) + one-pos selection policies. "
            "Diagnostic only; do not retune locked rule / TEST."
        ),
        status="EXPLORATORY",
    )
    write_frame(uni, run_dir / "artifacts" / "signal_universe.csv")

    cap_summaries = []
    for label, cap in [("C1_norm", 1), ("C2_norm", 2), ("C3_norm", 3), ("C_ALL_norm", None)]:
        print(f"capacity {label}...", flush=True)
        tdf, s = _simulate_capacity_risk_norm(uni, cap)
        write_frame(tdf, run_dir / "artifacts" / f"trades_{label}.csv")
        cap_summaries.append(s)

    sel_policies = [
        "FIRST_ONLY",
        "SECOND_ONLY",
        "THIRD_PLUS_ONLY",
        "LATER_ANY",
        "SKIP_FIRST_TAKE_NEXT",
    ]
    sel_summaries = []
    for pol in sel_policies:
        print(f"selection {pol}...", flush=True)
        tdf, s = _simulate_selection_one_pos(uni, pol)
        write_frame(tdf, run_dir / "artifacts" / f"trades_{pol}.csv")
        sel_summaries.append(s)

    cap_tbl = pd.DataFrame([_row_from_summary(s) for s in cap_summaries])
    sel_tbl = pd.DataFrame([_row_from_summary(s) for s in sel_summaries])
    write_frame(cap_tbl, run_dir / "artifacts" / "table_capacity_risk_norm.csv")
    write_frame(sel_tbl, run_dir / "artifacts" / "table_selection_policy.csv")

    c1 = next(s for s in cap_summaries if s["label"] == "C1_norm")
    c2 = next(s for s in cap_summaries if s["label"] == "C2_norm")
    c3 = next(s for s in cap_summaries if s["label"] == "C3_norm")
    call = next(s for s in cap_summaries if s["label"] == "C_ALL_norm")
    first = next(s for s in sel_summaries if s["label"] == "FIRST_ONLY")
    second = next(s for s in sel_summaries if s["label"] == "SECOND_ONLY")
    skip = next(s for s in sel_summaries if s["label"] == "SKIP_FIRST_TAKE_NEXT")
    later = next(s for s in sel_summaries if s["label"] == "LATER_ANY")

    def _better_2025(a: dict, b: dict) -> bool:
        pa, pb = a["year_2025"]["profit_factor"], b["year_2025"]["profit_factor"]
        if pa is None or pb is None:
            return False
        return pa > pb

    answers = {
        "1_risk_norm_capacity_still_helps_2025": (
            f"C1_2025_PF={c1['year_2025']['profit_factor']} "
            f"C2={c2['year_2025']['profit_factor']} "
            f"C3={c3['year_2025']['profit_factor']} "
            f"C_ALL={call['year_2025']['profit_factor']}; "
            f"DD C1={c1['max_dd_pct']:.1f} C2={c2['max_dd_pct']:.1f} "
            f"C3={c3['max_dd_pct']:.1f} C_ALL={call['max_dd_pct']:.1f}. "
            f"Capacity helps under risk-norm="
            f"{_better_2025(c2, c1) or _better_2025(c3, c1)}."
        ),
        "2_selection_beats_first_only": (
            f"FIRST PF={first['profit_factor']} meanR={first['mean_r']}; "
            f"SECOND PF={second['profit_factor']} meanR={second['mean_r']}; "
            f"SKIP_FIRST PF={skip['profit_factor']} meanR={skip['mean_r']}; "
            f"LATER_ANY PF={later['profit_factor']} meanR={later['mean_r']}."
        ),
        "3_2025_selection": (
            f"FIRST_2025_PF={first['year_2025']['profit_factor']} "
            f"meanR={first['year_2025']['mean_r']}; "
            f"SECOND_2025_PF={second['year_2025']['profit_factor']}; "
            f"SKIP_2025_PF={skip['year_2025']['profit_factor']}; "
            f"LATER_2025_PF={later['year_2025']['profit_factor']}."
        ),
        "4_main_lever": (
            "Compare (a) risk-norm capacity PF/DD lift vs (b) one-pos selection PF/meanR lift. "
            "Prefer lever that improves 2025 without exploding DD under equal risk budget. "
            "Do NOT freeze a winner from this single run."
        ),
        "5_constraints": "Locked rule unchanged. TEST locked. No cooldown/threshold hunt.",
    }

    payload = {
        "status": "EXPLORATORY",
        "capacity_risk_norm": cap_summaries,
        "selection_policies": sel_summaries,
        "answers": answers,
        "note": "Diagnostic. Equal total risk budget for capacity legs. C_ALL_norm uses 1%/(open+1).",
    }
    (run_dir / "artifacts" / "selection_capacity_norm.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "C1_norm_PF": c1["profit_factor"],
            "C2_norm_PF": c2["profit_factor"],
            "C3_norm_PF": c3["profit_factor"],
            "C_ALL_norm_PF": call["profit_factor"],
            "C1_norm_2025_PF": c1["year_2025"]["profit_factor"],
            "C2_norm_2025_PF": c2["year_2025"]["profit_factor"],
            "FIRST_ONLY_PF": first["profit_factor"],
            "SKIP_FIRST_PF": skip["profit_factor"],
            "SECOND_ONLY_PF": second["profit_factor"],
            "LATER_ANY_PF": later["profit_factor"],
            "FIRST_2025_PF": first["year_2025"]["profit_factor"],
            "SKIP_2025_PF": skip["year_2025"]["profit_factor"],
        },
        run_dir,
    )

    (run_dir / "artifacts" / "NORM_REPORT.md").write_text(
        "\n".join(
            [
                "# Selection vs capacity (risk-normalized)",
                "",
                "## Capacity (total risk budget 1%)",
                "",
                cap_tbl.to_string(index=False),
                "",
                "## Selection (one position, 1% each)",
                "",
                sel_tbl.to_string(index=False),
                "",
                "## Answers",
                "",
                *[f"- **{k}**: {v}" for k, v in answers.items()],
                "",
            ]
        ),
        encoding="utf-8",
    )

    summary_lines = [
        f"C_norm PF C1={c1['profit_factor']:.3f} C2={c2['profit_factor']:.3f} "
        f"C3={c3['profit_factor']:.3f} ALL={call['profit_factor']:.3f} | "
        f"2025 PF {c1['year_2025']['profit_factor']:.3f}/{c2['year_2025']['profit_factor']:.3f}/"
        f"{c3['year_2025']['profit_factor']:.3f}/{call['year_2025']['profit_factor']:.3f}",
        f"Select PF FIRST={first['profit_factor']:.3f} SECOND={second['profit_factor']:.3f} "
        f"SKIP={skip['profit_factor']:.3f} LATER={later['profit_factor']:.3f} | "
        f"2025 FIRST={first['year_2025']['profit_factor']} SKIP={skip['year_2025']['profit_factor']}",
        f"DD norm C1={c1['max_dd_pct']:.1f}% C2={c2['max_dd_pct']:.1f}% "
        f"C3={c3['max_dd_pct']:.1f}% ALL={call['max_dd_pct']:.1f}%",
        "Diagnostic only. No winner. TEST locked.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("SELECTION VS CAPACITY NORM", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
