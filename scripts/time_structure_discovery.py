"""TIME STRUCTURE DISCOVERY v1 — phenomena first, no strategy, no optimization.

Pre-specified claims (from external hypothesis, NOT mined from this run):
  1) Month-end window T-5..T0 has higher turning / different forward dynamics
     than other calendar days.
  2) Day-of-month map may show temporal structure (DESCRIPTIVE — do not pick
     a "best day").
  3) Time-since-last-turning may change next-turn probability (cycle without astrology).

Turning definition (LOCKED, matches project label grid winner):
  first-hit ±1 ATR within horizon 16 bars (H4h_ATR1).
  turn_any = |first_hit_dir| == 1 (non-ambiguous first touch exists).
  Also report y_reversal rate where defined.

Discovery sample: 2014 → 2025-12-31 (train+valid).
Holdout 2026: reported DESCRIPTIVE ONLY — not for hypothesis selection.
No PF hunting. No session/ATR filters. No TEST retune of Asia rule.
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
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

HORIZON = 16  # locked H4h
DISCOVERY_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
HOLDOUT_START = pd.Timestamp("2026-01-01 00:00:00", tz="UTC")
MONTH_END_OFFSETS = list(range(0, 6))  # T0..T-5 inclusive as days-to-month-end 0..5


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    dt = out["datetime"]
    out["date"] = dt.dt.floor("D")
    out["year"] = dt.dt.year
    out["month"] = dt.dt.month
    out["dom"] = dt.dt.day.astype(int)
    # last calendar day of that month
    out["month_end"] = (dt + pd.offsets.MonthEnd(0)).dt.floor("D")
    out["days_to_month_end"] = (out["month_end"] - out["date"]).dt.days.astype(int)
    out["month_end_window"] = out["days_to_month_end"].isin(MONTH_END_OFFSETS)

    # turning / forward dynamics
    fhd = out["first_hit_dir"].to_numpy(float) if "first_hit_dir" in out.columns else np.full(len(out), np.nan)
    out["turn_any"] = (np.abs(fhd) == 1).astype(float)
    out["turn_any"] = out["turn_any"].where(np.isfinite(fhd), np.nan)

    if "y_reversal" in out.columns:
        out["y_reversal"] = pd.to_numeric(out["y_reversal"], errors="coerce")
    else:
        out["y_reversal"] = np.nan

    close = out["close"].to_numpy(float)
    high = out["high"].to_numpy(float)
    low = out["low"].to_numpy(float)
    atr = out["atr"].to_numpy(float)
    n = len(out)
    abs_move_atr = np.full(n, np.nan)
    signed_move_atr = np.full(n, np.nan)
    for i in range(n - HORIZON):
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            continue
        hh = np.nanmax(high[i + 1 : i + 1 + HORIZON])
        ll = np.nanmin(low[i + 1 : i + 1 + HORIZON])
        abs_move_atr[i] = max(hh - close[i], close[i] - ll) / a
        signed_move_atr[i] = (close[i + HORIZON] - close[i]) / a
    out["fwd_abs_move_atr"] = abs_move_atr
    out["fwd_signed_move_atr"] = signed_move_atr
    out["fwd_barrier_trend_r"] = (
        pd.to_numeric(out["barrier_trend_r"], errors="coerce")
        if "barrier_trend_r" in out.columns
        else np.nan
    )
    return out


def _rate(s: pd.Series) -> float | None:
    x = s.dropna()
    if x.empty:
        return None
    return float(x.mean())


def _mean(s: pd.Series) -> float | None:
    x = pd.to_numeric(s, errors="coerce").dropna()
    if x.empty:
        return None
    return float(x.mean())


def _block_stats(part: pd.DataFrame) -> dict:
    return {
        "n_bars": int(len(part)),
        "n_turn_defined": int(part["turn_any"].notna().sum()),
        "p_turn_any": _rate(part["turn_any"]),
        "p_y_reversal": _rate(part["y_reversal"]),
        "mean_fwd_abs_move_atr": _mean(part["fwd_abs_move_atr"]),
        "mean_fwd_signed_move_atr": _mean(part["fwd_signed_move_atr"]),
        "mean_barrier_trend_r": _mean(part["fwd_barrier_trend_r"]),
        "mean_atr": _mean(part["atr"]),
        "mean_atr_pctile": _mean(part["atr_pctile"]) if "atr_pctile" in part.columns else None,
    }


def _exp1_month_end(disc: pd.DataFrame) -> dict:
    me = disc[disc["month_end_window"]]
    ot = disc[~disc["month_end_window"]]
    by_offset = []
    for d in MONTH_END_OFFSETS:
        part = disc[disc["days_to_month_end"] == d]
        by_offset.append({"days_to_month_end": d, "label": f"T-{d}" if d else "T0", **_block_stats(part)})
    me_s, ot_s = _block_stats(me), _block_stats(ot)
    return {
        "month_end_window_T0_to_Tm5": me_s,
        "other_days": ot_s,
        "delta_p_turn": (
            None
            if me_s["p_turn_any"] is None or ot_s["p_turn_any"] is None
            else float(me_s["p_turn_any"] - ot_s["p_turn_any"])
        ),
        "delta_mean_abs_move_atr": (
            None
            if me_s["mean_fwd_abs_move_atr"] is None or ot_s["mean_fwd_abs_move_atr"] is None
            else float(me_s["mean_fwd_abs_move_atr"] - ot_s["mean_fwd_abs_move_atr"])
        ),
        "delta_p_y_reversal": (
            None
            if me_s["p_y_reversal"] is None or ot_s["p_y_reversal"] is None
            else float(me_s["p_y_reversal"] - ot_s["p_y_reversal"])
        ),
        "by_offset": by_offset,
    }


def _exp2_dom_map(disc: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for dom in range(1, 32):
        part = disc[disc["dom"] == dom]
        rows.append({"day_of_month": dom, **_block_stats(part)})
    return pd.DataFrame(rows)


def _exp3_time_since_turn(disc: pd.DataFrame, max_days: int = 20) -> pd.DataFrame:
    """Daily panel: days since last day that had any turning bar."""
    # day-level: turn if any bar that day has turn_any==1
    day = (
        disc.groupby("date", as_index=False)
        .agg(
            turn_day=("turn_any", lambda s: float((s.dropna() == 1).any()) if s.notna().any() else np.nan),
            n_bars=("turn_any", "size"),
            mean_abs=("fwd_abs_move_atr", "mean"),
            mean_signed=("fwd_signed_move_atr", "mean"),
            mean_br=("fwd_barrier_trend_r", "mean"),
            p_rev=("y_reversal", "mean"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    last = None
    elapsed = []
    for _, row in day.iterrows():
        if last is None:
            elapsed.append(np.nan)
        else:
            elapsed.append(float((row["date"] - last).days))
        if row["turn_day"] == 1.0:
            last = row["date"]
    day["days_since_last_turn_day"] = elapsed

    # next-day turn probability by elapsed bucket (at day t, elapsed so far; outcome = turn on day t)
    rows = []
    for d in range(0, max_days + 1):
        # d==0: same-day weird; use 1..max
        part = day[day["days_since_last_turn_day"] == d]
        if d == 0:
            continue
        rows.append(
            {
                "days_since_last_turn_day": d,
                "n_days": int(len(part)),
                "p_turn_day": _rate(part["turn_day"]),
                "mean_fwd_abs_move_atr": _mean(part["mean_abs"]),
                "mean_fwd_signed_move_atr": _mean(part["mean_signed"]),
                "mean_barrier_trend_r": _mean(part["mean_br"]),
                "p_y_reversal": _mean(part["p_rev"]),
            }
        )
    # also 7+ aggregate
    part = day[day["days_since_last_turn_day"] > max_days]
    rows.append(
        {
            "days_since_last_turn_day": f">{max_days}",
            "n_days": int(len(part)),
            "p_turn_day": _rate(part["turn_day"]),
            "mean_fwd_abs_move_atr": _mean(part["mean_abs"]),
            "mean_fwd_signed_move_atr": _mean(part["mean_signed"]),
            "mean_barrier_trend_r": _mean(part["mean_br"]),
            "p_y_reversal": _mean(part["p_rev"]),
        }
    )
    return pd.DataFrame(rows), day


def _bootstrap_rate_diff(
    a: pd.Series, b: pd.Series, seed: int = 42, n_boot: int = 2000
) -> dict:
    aa = a.dropna().to_numpy(float)
    bb = b.dropna().to_numpy(float)
    if len(aa) == 0 or len(bb) == 0:
        return {"diff": None, "ci_low": None, "ci_high": None, "n_a": len(aa), "n_b": len(bb)}
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        diffs[i] = rng.choice(aa, size=len(aa), replace=True).mean() - rng.choice(
            bb, size=len(bb), replace=True
        ).mean()
    return {
        "diff": float(aa.mean() - bb.mean()),
        "ci_low": float(np.quantile(diffs, 0.025)),
        "ci_high": float(np.quantile(diffs, 0.975)),
        "n_a": int(len(aa)),
        "n_b": int(len(bb)),
    }


def main() -> None:
    cfg = load_config()
    df = pd.read_parquet(DEFAULT_GOLD)
    need = ["datetime", "close", "high", "low", "atr", "first_hit_dir"]
    for c in need:
        if c not in df.columns:
            raise SystemExit(f"Missing {c} in gold — need labeled dataset.")

    print("prep features / turning flags...", flush=True)
    all_df = _prep(df)
    disc = all_df[all_df["datetime"] <= DISCOVERY_END].copy()
    hold = all_df[all_df["datetime"] >= HOLDOUT_START].copy()
    print(f"  discovery n={len(disc)}  holdout2026 n={len(hold)}", flush=True)

    run_dir = start_run(
        tag="time_structure_discovery_v1",
        cfg={
            "purpose": "phenomenon_discovery_not_strategy",
            "discovery_end": str(DISCOVERY_END),
            "holdout": "2026_descriptive_only",
            "turning": "first_hit ±1 ATR / 16 bars (H4h_ATR1)",
            "month_end_window": "days_to_month_end in {0,1,2,3,4,5}",
            "no_optimization": True,
            "no_asia_retune": True,
            "paradigm": "TIME_STRUCTURE_DISCOVERY",
        },
        notes=(
            "TIME STRUCTURE DISCOVERY v1: month-end effect, DOM map, time-since-turn. "
            "No strategy/PF hunt. Discovery≤2025; 2026 descriptive only."
        ),
        status="EXPLORATORY",
    )

    # --- Exp 1 ---
    print("exp1 month-end...", flush=True)
    exp1 = _exp1_month_end(disc)
    boot_turn = _bootstrap_rate_diff(
        disc.loc[disc["month_end_window"], "turn_any"],
        disc.loc[~disc["month_end_window"], "turn_any"],
        seed=42,
    )
    boot_rev = _bootstrap_rate_diff(
        disc.loc[disc["month_end_window"], "y_reversal"],
        disc.loc[~disc["month_end_window"], "y_reversal"],
        seed=43,
    )
    exp1["bootstrap_delta_p_turn"] = boot_turn
    exp1["bootstrap_delta_p_y_reversal"] = boot_rev
    exp1_hold = _exp1_month_end(hold) if len(hold) else {}

    # --- Exp 2 ---
    print("exp2 day-of-month map...", flush=True)
    dom_tbl = _exp2_dom_map(disc)
    write_frame(dom_tbl, run_dir / "artifacts" / "table_day_of_month.csv")
    # structure flags (descriptive, not selection): early 1-10, mid 11-20, late 21-31
    buckets = []
    for name, lo, hi in [("early_1_10", 1, 10), ("mid_11_20", 11, 20), ("late_21_31", 21, 31)]:
        part = disc[(disc["dom"] >= lo) & (disc["dom"] <= hi)]
        buckets.append({"bucket": name, **_block_stats(part)})
    bucket_tbl = pd.DataFrame(buckets)
    write_frame(bucket_tbl, run_dir / "artifacts" / "table_dom_buckets.csv")

    # --- Exp 3 ---
    print("exp3 time-since-turning...", flush=True)
    since_tbl, day_panel = _exp3_time_since_turn(disc)
    write_frame(since_tbl, run_dir / "artifacts" / "table_time_since_turn.csv")
    write_frame(day_panel, run_dir / "artifacts" / "day_panel_turns.csv")

    # Verdict helpers (phenomenon present?) — conservative
    ci = boot_turn
    month_end_signal = (
        ci["diff"] is not None
        and ci["ci_low"] is not None
        and (ci["ci_low"] > 0 or ci["ci_high"] < 0)  # CI excludes 0
    )
    # DOM late vs early abs move
    early = next(b for b in buckets if b["bucket"] == "early_1_10")
    late = next(b for b in buckets if b["bucket"] == "late_21_31")
    late_vs_early_abs = (
        None
        if early["mean_fwd_abs_move_atr"] is None or late["mean_fwd_abs_move_atr"] is None
        else float(late["mean_fwd_abs_move_atr"] - early["mean_fwd_abs_move_atr"])
    )

    answers = {
        "1_month_end_elevates_turning": month_end_signal,
        "1_delta_p_turn": exp1["delta_p_turn"],
        "1_bootstrap_p_turn": boot_turn,
        "1_note": (
            "CI excludes 0 => temporal month-end effect on turn rate (discovery sample). "
            "Else effect weak/absent under this turning definition."
        ),
        "2_dom_map_is_descriptive_only": True,
        "2_late_minus_early_abs_move_atr": late_vs_early_abs,
        "2_buckets": buckets,
        "3_time_since_table_saved": True,
        "3_note": "Inspect table_time_since_turn.csv for non-flat p_turn_day vs elapsed.",
        "4_confluence": "SKIPPED_BY_DESIGN",
        "5_paradigm": "Seek phenomena, not PF. No Asia retune. 2026 not used for selection.",
        "6_holdout_2026_month_end_delta_p_turn": exp1_hold.get("delta_p_turn"),
    }

    payload = {
        "status": "EXPLORATORY",
        "discovery_n": int(len(disc)),
        "holdout_n": int(len(hold)),
        "exp1_month_end": exp1,
        "exp1_holdout_2026_descriptive": exp1_hold,
        "exp2_buckets": buckets,
        "answers": answers,
        "locked_rule_v2": "TEST_FAIL_DO_NOT_DEPLOY — unrelated path",
    }
    (run_dir / "artifacts" / "time_structure_diagnosis.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )
    write_frame(pd.DataFrame(exp1["by_offset"]), run_dir / "artifacts" / "table_month_end_offsets.csv")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "delta_p_turn_month_end": exp1["delta_p_turn"],
            "boot_p_turn_ci": [boot_turn["ci_low"], boot_turn["ci_high"]],
            "month_end_effect_ci_excludes_0": month_end_signal,
            "late_minus_early_abs_atr": late_vs_early_abs,
            "holdout_2026_delta_p_turn": exp1_hold.get("delta_p_turn"),
        },
        run_dir,
    )

    (run_dir / "artifacts" / "TIME_REPORT.md").write_text(
        "\n".join(
            [
                "# Time structure discovery v1",
                "",
                "Phenomena only. No strategy. Discovery ≤2025. 2026 descriptive only.",
                "",
                "## Exp1 month-end vs other",
                "",
                f"- delta_p_turn={exp1['delta_p_turn']}",
                f"- bootstrap={boot_turn}",
                f"- delta_abs_move={exp1['delta_mean_abs_move_atr']}",
                f"- holdout2026_delta_p_turn={exp1_hold.get('delta_p_turn')}",
                "",
                "## Exp2 DOM buckets",
                "",
                bucket_tbl.to_string(index=False),
                "",
                "## Exp3 time-since-turn (head)",
                "",
                since_tbl.head(25).to_string(index=False),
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
        f"disc≤2025 n={len(disc)} hold2026 n={len(hold)}",
        f"month_end Δp_turn={exp1['delta_p_turn']:.5f} "
        f"CI95=[{boot_turn['ci_low']},{boot_turn['ci_high']}] "
        f"effect={month_end_signal}",
        f"late-early absATR={late_vs_early_abs} | hold2026 Δp_turn={exp1_hold.get('delta_p_turn')}",
        "No strategy/PF. Asia path closed. Seek phenomena.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("TIME STRUCTURE DISCOVERY V1", summary_lines)
    print(f"DONE {run_dir}")
    print(json.dumps(answers, indent=2, default=str))


if __name__ == "__main__":
    main()
