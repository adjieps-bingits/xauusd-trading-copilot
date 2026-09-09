"""day_flip year stability — descriptive only (discovery 2014–2025).

Pre-registered from time_structure_discovery_v2:
  day_flip = calendar day with |close-close_prev|/ATR_bar >= 1.5
             AND direction flips vs prior day move.

For each year in discovery:
  - base_p (non month-end)
  - p_month_end (T0..T-5)
  - delta_p
  - bootstrap CI (seed=42+year)

Also: early/mid/late DOM buckets per year; time-since curve overall.
Holdout 2026 descriptive only — not for selection.

No strategy / PF / confluence / Asia retune.
Pass rule (pre-registered): fraction of discovery years with delta_p > 0
  and (optional) CI excludes 0. Report both; do not promote to trading.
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
DAY_MOVE_ATR = 1.5
N_BOOT = 2000
SEED = 42
V2_REF = "20260908_045841_time_structure_discovery_v2"


def _build_day_panel(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    day = (
        out.groupby("date", as_index=False)
        .agg(
            day_close=("close", "last"),
            atr=("atr", "mean"),
            year=("datetime", lambda s: int(pd.to_datetime(s.iloc[0], utc=True).year)),
            dom=("datetime", lambda s: int(pd.to_datetime(s.iloc[0], utc=True).day)),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    # month-end from date
    day["month_end"] = (day["date"] + pd.offsets.MonthEnd(0)).dt.floor("D")
    day["days_to_month_end"] = (day["month_end"] - day["date"]).dt.days.astype(int)
    day["month_end_window"] = day["days_to_month_end"].isin(MONTH_END_OFFSETS)

    day["prev_close"] = day["day_close"].shift(1)
    day["day_move"] = day["day_close"] - day["prev_close"]
    day["day_move_atr"] = day["day_move"] / day["atr"].replace(0, np.nan)
    day["impulse"] = (day["day_move_atr"].abs() >= DAY_MOVE_ATR).astype(float)
    day.loc[day["day_move_atr"].isna(), "impulse"] = np.nan
    prev_sign = np.sign(day["day_move"].shift(1))
    cur_sign = np.sign(day["day_move"])
    day["flip"] = (
        (day["impulse"] == 1.0)
        & (prev_sign != 0)
        & (cur_sign != 0)
        & (prev_sign != cur_sign)
    ).astype(float)
    day.loc[day["impulse"].isna(), "flip"] = np.nan
    return day


def _rate(s: pd.Series) -> float | None:
    x = pd.to_numeric(s, errors="coerce").dropna()
    return None if x.empty else float(x.mean())


def _boot_diff(a: pd.Series, b: pd.Series, seed: int) -> dict:
    aa = pd.to_numeric(a, errors="coerce").dropna().to_numpy(float)
    bb = pd.to_numeric(b, errors="coerce").dropna().to_numpy(float)
    if len(aa) == 0 or len(bb) == 0:
        return {"diff": None, "ci_low": None, "ci_high": None, "n_a": 0, "n_b": 0}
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


def _year_row(part: pd.DataFrame, year: int | str, seed: int) -> dict:
    me = part[part["month_end_window"]]
    ot = part[~part["month_end_window"]]
    boot = _boot_diff(me["flip"], ot["flip"], seed)
    early = part[(part["dom"] >= 1) & (part["dom"] <= 10)]
    mid = part[(part["dom"] >= 11) & (part["dom"] <= 20)]
    late = part[(part["dom"] >= 21) & (part["dom"] <= 31)]
    return {
        "year": year,
        "n_days": int(len(part)),
        "n_flip_defined": int(part["flip"].notna().sum()),
        "p_flip_all": _rate(part["flip"]),
        "p_flip_month_end": _rate(me["flip"]),
        "p_flip_other": _rate(ot["flip"]),
        "delta_p": boot["diff"],
        "ci_low": boot["ci_low"],
        "ci_high": boot["ci_high"],
        "ci_excludes_0": bool(
            boot["ci_low"] is not None
            and boot["ci_high"] is not None
            and (boot["ci_low"] > 0 or boot["ci_high"] < 0)
        ),
        "delta_positive": boot["diff"] is not None and boot["diff"] > 0,
        "p_early": _rate(early["flip"]),
        "p_mid": _rate(mid["flip"]),
        "p_late": _rate(late["flip"]),
        "late_minus_early": (
            None
            if _rate(early["flip"]) is None or _rate(late["flip"]) is None
            else _rate(late["flip"]) - _rate(early["flip"])
        ),
    }


def _time_since(day: pd.DataFrame, max_days: int = 30) -> pd.DataFrame:
    d = day.sort_values("date").reset_index(drop=True)
    last = None
    elapsed = []
    for _, row in d.iterrows():
        if last is None:
            elapsed.append(np.nan)
        else:
            elapsed.append(float((row["date"] - last).days))
        if row["flip"] == 1.0:
            last = row["date"]
    d = d.copy()
    d["days_since"] = elapsed
    rows = []
    for k in range(1, max_days + 1):
        part = d[d["days_since"] == k]
        rows.append(
            {
                "days_since_last_flip": k,
                "n_days": int(len(part)),
                "p_flip": _rate(part["flip"]),
            }
        )
    part = d[d["days_since"] > max_days]
    rows.append(
        {
            "days_since_last_flip": f">{max_days}",
            "n_days": int(len(part)),
            "p_flip": _rate(part["flip"]),
        }
    )
    return pd.DataFrame(rows)


def main() -> None:
    load_config()
    df = pd.read_parquet(DEFAULT_GOLD)
    print("build day_flip panel...", flush=True)
    day = _build_day_panel(df)
    disc = day[day["date"] <= DISCOVERY_END.floor("D")].copy()
    hold = day[day["date"] >= HOLDOUT_START.floor("D")].copy()

    years = sorted(int(y) for y in disc["year"].dropna().unique() if 2014 <= int(y) <= 2025)
    print(f"  discovery days={len(disc)} years={years} hold_days={len(hold)}", flush=True)

    run_dir = start_run(
        tag="day_flip_year_stability_v1",
        cfg={
            "turn_def": "day_flip",
            "day_move_atr": DAY_MOVE_ATR,
            "month_end": "days_to_month_end in 0..5",
            "discovery_years": years,
            "holdout": "2026_descriptive_only",
            "v2_ref": V2_REF,
            "pass_rule_soft": "fraction years with delta_p>0; also report CI-excl-0 count",
            "no_strategy": True,
        },
        notes=(
            "day_flip month-end effect stability by year (2014–2025). "
            "Descriptive only. 2026 holdout not for selection."
        ),
        status="EXPLORATORY",
    )

    rows = []
    for y in years:
        rows.append(_year_row(disc[disc["year"] == y], y, seed=SEED + y))
    # pooled discovery
    rows.append(_year_row(disc, "DISCOVERY_ALL", seed=SEED))
    if len(hold):
        rows.append(_year_row(hold, "HOLDOUT_2026", seed=SEED + 2026))

    tbl = pd.DataFrame(rows)
    write_frame(tbl, run_dir / "artifacts" / "table_year_stability.csv")
    write_frame(disc, run_dir / "artifacts" / "day_panel_discovery.csv")

    since = _time_since(disc)
    write_frame(since, run_dir / "artifacts" / "table_time_since_flip.csv")

    disc_years = tbl[tbl["year"].apply(lambda x: isinstance(x, (int, np.integer)))]
    n_y = len(disc_years)
    n_pos = int(disc_years["delta_positive"].sum())
    n_ci = int(disc_years["ci_excludes_0"].sum())
    n_ci_pos = int(
        ((disc_years["ci_excludes_0"]) & (disc_years["delta_p"] > 0)).sum()
    )
    frac_pos = n_pos / n_y if n_y else None

    # pre-registered soft stability bars (not trading gates)
    stable_sign = frac_pos is not None and frac_pos >= (2 / 3)
    strong_stable = n_ci_pos >= max(1, n_y // 2)

    hold_row = tbl[tbl["year"] == "HOLDOUT_2026"]
    hold_delta = float(hold_row["delta_p"].iloc[0]) if len(hold_row) else None

    answers = {
        "1_n_discovery_years": n_y,
        "2_years_delta_positive": n_pos,
        "2_frac_delta_positive": frac_pos,
        "3_years_ci_excludes_0": n_ci,
        "3_years_ci_excludes_0_and_positive": n_ci_pos,
        "4_soft_stable_sign_ge_2thirds": stable_sign,
        "4_soft_strong_ci_pos_ge_half": strong_stable,
        "5_holdout_2026_delta_p": hold_delta,
        "5_holdout_same_sign_as_pooled": (
            None
            if hold_delta is None
            else hold_delta > 0
            and float(tbl.loc[tbl["year"] == "DISCOVERY_ALL", "delta_p"].iloc[0]) > 0
        ),
        "6_verdict": (
            "STABLE_PHENOMENON_CANDIDATE"
            if stable_sign and strong_stable
            else (
                "WEAK_UNSTABLE"
                if (frac_pos or 0) < 0.5
                else "MIXED_NOT_ROBUST"
            )
        ),
        "7_next": (
            "If STABLE: still NO strategy — optional mechanism/descriptive deepen only. "
            "If MIXED/WEAK: close month-end day_flip claim; do not build confluence on it."
        ),
    }

    payload = {
        "status": "EXPLORATORY",
        "answers": answers,
        "year_table": rows,
        "v2_ref": V2_REF,
    }
    (run_dir / "artifacts" / "day_flip_stability.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": answers["6_verdict"],
            "frac_delta_positive": frac_pos,
            "n_ci_pos": n_ci_pos,
            "holdout_2026_delta_p": hold_delta,
        },
        run_dir,
    )

    (run_dir / "artifacts" / "STABILITY_REPORT.md").write_text(
        "\n".join(
            [
                "# day_flip year stability",
                "",
                tbl.to_string(index=False),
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
        f"verdict={answers['6_verdict']}",
        f"years Δ>0: {n_pos}/{n_y} ({frac_pos:.2f}) | CI≠0 & +: {n_ci_pos}/{n_y}",
        f"pooled Δ={tbl.loc[tbl['year']=='DISCOVERY_ALL','delta_p'].iloc[0]} "
        f"hold2026 Δ={hold_delta}",
        "Descriptive only. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("DAY_FLIP YEAR STABILITY", summary_lines)
    print(f"DONE {run_dir}")
    print(json.dumps(answers, indent=2, default=str))


if __name__ == "__main__":
    main()
