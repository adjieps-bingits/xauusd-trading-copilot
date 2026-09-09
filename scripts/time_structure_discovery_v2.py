"""TIME STRUCTURE DISCOVERY v2 — stricter pre-registered turning defs.

v1 failed economically: ±1 ATR / 16 bars turns on ~95% of bars (saturated).

Pre-registered turning definitions (a priori — report ALL, do NOT pick best for trading):
  A) fh_2atr_h16  — first touch ±2 ATR within 16 bars
  B) fh_3atr_h16  — first touch ±3 ATR within 16 bars
  C) fh_2atr_h64  — first touch ±2 ATR within 64 bars (~1 trading day)
  D) day_impulse  — calendar day |close-close_prev| / ATR_bar >= 1.5
  E) day_flip     — day_impulse AND direction flips vs prior day move

Discovery: datetime <= 2025-12-31. Holdout 2026 descriptive only.
No strategy, no PF, no Asia retune, no confluence.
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

DISCOVERY_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
HOLDOUT_START = pd.Timestamp("2026-01-01 00:00:00", tz="UTC")
MONTH_END_OFFSETS = list(range(0, 6))
SEED = 42
N_BOOT = 2000

# Pre-registered defs — do not add post-hoc favorites from results
TURN_DEFS = [
    {"id": "fh_2atr_h16", "kind": "first_hit", "atr_mult": 2.0, "horizon": 16},
    {"id": "fh_3atr_h16", "kind": "first_hit", "atr_mult": 3.0, "horizon": 16},
    {"id": "fh_2atr_h64", "kind": "first_hit", "atr_mult": 2.0, "horizon": 64},
    {"id": "day_impulse", "kind": "day_impulse", "day_move_atr": 1.5},
    {"id": "day_flip", "kind": "day_flip", "day_move_atr": 1.5},
]


def _first_hit_flag(
    close: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    atr: np.ndarray,
    horizon: int,
    atr_mult: float,
) -> np.ndarray:
    """1 if either side ±atr_mult*ATR is touched within horizon; NaN if incomplete."""
    n = len(close)
    out = np.full(n, np.nan)
    for t in range(n - horizon):
        a = atr[t]
        if not np.isfinite(a) or a <= 0:
            continue
        thr = atr_mult * a
        c0 = close[t]
        hit = False
        for k in range(1, horizon + 1):
            if high[t + k] >= c0 + thr or low[t + k] <= c0 - thr:
                hit = True
                break
        out[t] = 1.0 if hit else 0.0
    return out


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    dt = out["datetime"]
    out["date"] = dt.dt.floor("D")
    out["dom"] = dt.dt.day.astype(int)
    out["month_end"] = (dt + pd.offsets.MonthEnd(0)).dt.floor("D")
    out["days_to_month_end"] = (out["month_end"] - out["date"]).dt.days.astype(int)
    out["month_end_window"] = out["days_to_month_end"].isin(MONTH_END_OFFSETS)

    close = out["close"].to_numpy(float)
    high = out["high"].to_numpy(float)
    low = out["low"].to_numpy(float)
    atr = out["atr"].to_numpy(float)

    print("  computing first-hit turn flags...", flush=True)
    for spec in TURN_DEFS:
        if spec["kind"] != "first_hit":
            continue
        col = f"turn_{spec['id']}"
        print(f"    {col}...", flush=True)
        out[col] = _first_hit_flag(
            close, high, low, atr, int(spec["horizon"]), float(spec["atr_mult"])
        )

    # day-level impulse / flip (broadcast to bars)
    print("  computing day impulse/flip...", flush=True)
    day = (
        out.groupby("date", as_index=False)
        .agg(day_open=("close", "first"), day_close=("close", "last"), atr=("atr", "mean"))
        .sort_values("date")
        .reset_index(drop=True)
    )
    day["prev_close"] = day["day_close"].shift(1)
    day["day_move"] = day["day_close"] - day["prev_close"]
    day["day_move_atr"] = day["day_move"] / day["atr"].replace(0, np.nan)
    day["impulse"] = (day["day_move_atr"].abs() >= 1.5).astype(float)
    day.loc[day["day_move_atr"].isna(), "impulse"] = np.nan
    prev_sign = np.sign(day["day_move"].shift(1))
    cur_sign = np.sign(day["day_move"])
    day["flip"] = (
        (day["impulse"] == 1.0) & (prev_sign != 0) & (cur_sign != 0) & (prev_sign != cur_sign)
    ).astype(float)
    day.loc[day["impulse"].isna(), "flip"] = np.nan

    out = out.merge(
        day[["date", "impulse", "flip", "day_move_atr"]],
        on="date",
        how="left",
        suffixes=("", "_y"),
    )
    out["turn_day_impulse"] = out["impulse"]
    out["turn_day_flip"] = out["flip"]
    return out, day


def _rate(s: pd.Series) -> float | None:
    x = pd.to_numeric(s, errors="coerce").dropna()
    return None if x.empty else float(x.mean())


def _mean(s: pd.Series) -> float | None:
    x = pd.to_numeric(s, errors="coerce").dropna()
    return None if x.empty else float(x.mean())


def _block(part: pd.DataFrame, turn_col: str) -> dict:
    return {
        "n": int(len(part)),
        "n_defined": int(part[turn_col].notna().sum()),
        "p_turn": _rate(part[turn_col]),
        "mean_atr": _mean(part["atr"]),
    }


def _bootstrap_diff(a: pd.Series, b: pd.Series, seed: int) -> dict:
    aa = pd.to_numeric(a, errors="coerce").dropna().to_numpy(float)
    bb = pd.to_numeric(b, errors="coerce").dropna().to_numpy(float)
    if len(aa) == 0 or len(bb) == 0:
        return {"diff": None, "ci_low": None, "ci_high": None, "n_a": len(aa), "n_b": len(bb)}
    rng = np.random.default_rng(seed)
    diffs = np.empty(N_BOOT)
    for i in range(N_BOOT):
        diffs[i] = rng.choice(aa, len(aa), replace=True).mean() - rng.choice(
            bb, len(bb), replace=True
        ).mean()
    return {
        "diff": float(aa.mean() - bb.mean()),
        "ci_low": float(np.quantile(diffs, 0.025)),
        "ci_high": float(np.quantile(diffs, 0.975)),
        "n_a": int(len(aa)),
        "n_b": int(len(bb)),
    }


def _month_end_for_col(df: pd.DataFrame, turn_col: str, seed: int) -> dict:
    me = df[df["month_end_window"]]
    ot = df[~df["month_end_window"]]
    boot = _bootstrap_diff(me[turn_col], ot[turn_col], seed)
    by_off = []
    for d in MONTH_END_OFFSETS:
        by_off.append(
            {
                "days_to_month_end": d,
                "label": "T0" if d == 0 else f"T-{d}",
                **_block(df[df["days_to_month_end"] == d], turn_col),
            }
        )
    return {
        "month_end": _block(me, turn_col),
        "other": _block(ot, turn_col),
        "bootstrap": boot,
        "ci_excludes_0": bool(
            boot["ci_low"] is not None
            and boot["ci_high"] is not None
            and (boot["ci_low"] > 0 or boot["ci_high"] < 0)
        ),
        "by_offset": by_off,
    }


def _dom_buckets(df: pd.DataFrame, turn_col: str) -> list[dict]:
    rows = []
    for name, lo, hi in [("early_1_10", 1, 10), ("mid_11_20", 11, 20), ("late_21_31", 21, 31)]:
        part = df[(df["dom"] >= lo) & (df["dom"] <= hi)]
        rows.append({"bucket": name, **_block(part, turn_col)})
    return rows


def _time_since_day(day: pd.DataFrame, flag_col: str, max_days: int = 30) -> pd.DataFrame:
    d = day.sort_values("date").reset_index(drop=True)
    # map impulse/flip column names
    if flag_col == "turn_day_impulse":
        series = d["impulse"]
    elif flag_col == "turn_day_flip":
        series = d["flip"]
    else:
        # aggregate bar flag to day: any turn that day
        return pd.DataFrame()

    last = None
    elapsed = []
    for i, row in d.iterrows():
        if last is None:
            elapsed.append(np.nan)
        else:
            elapsed.append(float((row["date"] - last).days))
        if series.iloc[i] == 1.0:
            last = row["date"]
    d = d.copy()
    d["days_since"] = elapsed
    d["flag"] = series

    rows = []
    for k in range(1, max_days + 1):
        part = d[d["days_since"] == k]
        rows.append(
            {
                "days_since_last": k,
                "n_days": int(len(part)),
                "p_flag_day": _rate(part["flag"]),
            }
        )
    part = d[d["days_since"] > max_days]
    rows.append(
        {
            "days_since_last": f">{max_days}",
            "n_days": int(len(part)),
            "p_flag_day": _rate(part["flag"]),
        }
    )
    return pd.DataFrame(rows)


def _time_since_from_bars(df: pd.DataFrame, turn_col: str, max_days: int = 30) -> pd.DataFrame:
    day = (
        df.groupby("date", as_index=False)
        .agg(turn_day=(turn_col, lambda s: float((s.dropna() == 1).any()) if s.notna().any() else np.nan))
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
    day["days_since"] = elapsed
    rows = []
    for k in range(1, max_days + 1):
        part = day[day["days_since"] == k]
        rows.append(
            {
                "days_since_last": k,
                "n_days": int(len(part)),
                "p_turn_day": _rate(part["turn_day"]),
            }
        )
    part = day[day["days_since"] > max_days]
    rows.append(
        {
            "days_since_last": f">{max_days}",
            "n_days": int(len(part)),
            "p_turn_day": _rate(part["turn_day"]),
        }
    )
    return pd.DataFrame(rows)


def main() -> None:
    load_config()
    df = pd.read_parquet(DEFAULT_GOLD)
    for c in ("datetime", "close", "high", "low", "atr"):
        if c not in df.columns:
            raise SystemExit(f"missing {c}")

    print("prep...", flush=True)
    all_df, day_panel = _prep(df)
    disc = all_df[all_df["datetime"] <= DISCOVERY_END].copy()
    hold = all_df[all_df["datetime"] >= HOLDOUT_START].copy()
    day_disc = day_panel[day_panel["date"] <= DISCOVERY_END.floor("D")].copy()
    print(f"  discovery bars={len(disc)} hold={len(hold)}", flush=True)

    run_dir = start_run(
        tag="time_structure_discovery_v2",
        cfg={
            "purpose": "stricter_turning_phenomenon_discovery",
            "turn_defs_preregistered": TURN_DEFS,
            "discovery_end": str(DISCOVERY_END),
            "holdout_2026": "descriptive_only",
            "no_pick_best_for_trading": True,
            "v1_ref": "20260908_044105_time_structure_discovery_v1",
        },
        notes=(
            "TIME STRUCTURE v2: pre-registered stricter turns. Report all defs. "
            "No strategy/PF/confluence. Discovery≤2025."
        ),
        status="EXPLORATORY",
    )

    col_map = {
        "fh_2atr_h16": "turn_fh_2atr_h16",
        "fh_3atr_h16": "turn_fh_3atr_h16",
        "fh_2atr_h64": "turn_fh_2atr_h64",
        "day_impulse": "turn_day_impulse",
        "day_flip": "turn_day_flip",
    }

    summary_rows = []
    detail = {}
    seed = SEED
    for spec in TURN_DEFS:
        tid = spec["id"]
        col = col_map[tid]
        print(f"analyze {tid}...", flush=True)
        exp1 = _month_end_for_col(disc, col, seed)
        seed += 1
        exp1_h = _month_end_for_col(hold, col, seed) if len(hold) else {}
        seed += 1
        buckets = _dom_buckets(disc, col)

        if tid in ("day_impulse", "day_flip"):
            since = _time_since_day(day_disc, col)
        else:
            since = _time_since_from_bars(disc, col)
        write_frame(since, run_dir / "artifacts" / f"time_since_{tid}.csv")
        write_frame(pd.DataFrame(exp1["by_offset"]), run_dir / "artifacts" / f"month_end_offsets_{tid}.csv")

        base_p = exp1["other"]["p_turn"]
        # economic relevance: base rate not saturated (>0.05 and <0.90) and CI excludes 0
        usable = (
            base_p is not None
            and 0.05 <= base_p <= 0.90
            and exp1["ci_excludes_0"]
        )
        summary_rows.append(
            {
                "turn_def": tid,
                "base_p_other": base_p,
                "p_month_end": exp1["month_end"]["p_turn"],
                "delta_p": exp1["bootstrap"]["diff"],
                "ci_low": exp1["bootstrap"]["ci_low"],
                "ci_high": exp1["bootstrap"]["ci_high"],
                "ci_excludes_0": exp1["ci_excludes_0"],
                "economically_usable_base_rate": (
                    base_p is not None and 0.05 <= base_p <= 0.90
                ),
                "phenomenon_candidate": usable,
                "hold2026_delta_p": exp1_h.get("bootstrap", {}).get("diff") if exp1_h else None,
                "early_p": buckets[0]["p_turn"],
                "late_p": buckets[2]["p_turn"],
                "late_minus_early_p": (
                    None
                    if buckets[0]["p_turn"] is None or buckets[2]["p_turn"] is None
                    else buckets[2]["p_turn"] - buckets[0]["p_turn"]
                ),
            }
        )
        detail[tid] = {
            "exp1": exp1,
            "exp1_holdout": exp1_h,
            "dom_buckets": buckets,
            "phenomenon_candidate": usable,
        }

    sum_tbl = pd.DataFrame(summary_rows)
    write_frame(sum_tbl, run_dir / "artifacts" / "table_turn_defs_summary.csv")
    write_frame(day_disc, run_dir / "artifacts" / "day_panel_discovery.csv")

    candidates = sum_tbl.loc[sum_tbl["phenomenon_candidate"] == True, "turn_def"].tolist()
    answers = {
        "1_v1_lesson": "±1ATR/16 saturated (~95%); need rarer turns for time structure.",
        "2_defs_tested": [s["id"] for s in TURN_DEFS],
        "3_phenomenon_candidates": candidates,
        "3_rule": "candidate = base_p in [0.05,0.90] AND month-end Δp CI excludes 0 (discovery).",
        "4_do_not": "Do not pick max-delta def for a strategy. No confluence yet.",
        "5_if_no_candidates": "Month-end time claim unsupported under these stricter defs too.",
        "6_next": (
            "If candidates exist: deepen THAT def only (year stability) still descriptive. "
            "If none: try daily OHLC swing structure or close TIME chapter for month-end claim."
        ),
    }

    payload = {
        "status": "EXPLORATORY",
        "answers": answers,
        "summary": summary_rows,
        "detail": detail,
    }
    (run_dir / "artifacts" / "time_structure_v2.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "n_defs": len(TURN_DEFS),
            "phenomenon_candidates": candidates,
            "n_candidates": len(candidates),
        },
        run_dir,
    )

    (run_dir / "artifacts" / "TIME_REPORT_V2.md").write_text(
        "\n".join(
            [
                "# Time structure discovery v2",
                "",
                "Pre-registered stricter turns. No strategy.",
                "",
                sum_tbl.to_string(index=False),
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
        f"defs={len(TURN_DEFS)} candidates={candidates}",
        "summary table: artifacts/table_turn_defs_summary.csv",
        "No pick-best / no PF / no Asia retune.",
    ]
    # add one-liners per def
    for _, r in sum_tbl.iterrows():
        summary_lines.append(
            f"{r['turn_def']}: base_p={r['base_p_other']} Δ={r['delta_p']} "
            f"CI=[{r['ci_low']},{r['ci_high']}] cand={r['phenomenon_candidate']}"
        )
    finalize_run(summary_lines[:8], run_dir)
    # write fuller report lines into TIME already; also dump all to console
    log_block("TIME STRUCTURE DISCOVERY V2", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
