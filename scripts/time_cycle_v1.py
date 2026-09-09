"""TIME_CYCLE_v1 — endogenous spectral periods + circular-shift null.

docs/HYPOTHESIS_TIME_CYCLE_v1.md
Primary: vol_day periodogram at P∈{5,10,20,21,42,63,126,252}.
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
SEED = 42
N_NULL = 200
PERIODS = [5, 10, 20, 21, 42, 63, 126, 252]
ALPHA_BONF = 0.01 / len(PERIODS)
MATERIAL_ATR = 1.5
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_TIME_CYCLE_v1.md"


def _daily_panel(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    atr = out["atr"].to_numpy(float)
    hl = (out["high"].to_numpy(float) - out["low"].to_numpy(float)) / np.where(atr > 0, atr, np.nan)
    out["hl_atr"] = hl
    day = (
        out.groupby("date", as_index=False)
        .agg(
            close=("close", "last"),
            atr=("atr", "mean"),
            vol_day=("hl_atr", "mean"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    day["close_prev"] = day["close"].shift(1)
    day["r_day"] = np.log(day["close"]) - np.log(day["close_prev"])
    day["abs_r"] = day["r_day"].abs()
    day["material_turn"] = (
        (day["close"] - day["close_prev"]).abs() / day["atr"].replace(0, np.nan) >= MATERIAL_ATR
    ).astype(float)
    day.loc[day["atr"].isna() | day["close_prev"].isna(), "material_turn"] = np.nan
    return day


def _power_at_periods(x: np.ndarray, periods: list[int]) -> dict[int, float]:
    """Periodogram power at frequency nearest 1/P (FFT)."""
    x = np.asarray(x, dtype=float)
    m = np.isfinite(x)
    x = x[m]
    x = x - np.nanmean(x)
    n = len(x)
    if n < max(periods) * 3:
        return {p: np.nan for p in periods}
    # rFFT power
    spec = np.fft.rfft(x)
    power = (np.abs(spec) ** 2) / n
    freqs = np.fft.rfftfreq(n, d=1.0)  # cycles per day
    out = {}
    for p in periods:
        f_target = 1.0 / p
        # skip f=0
        idx = int(np.argmin(np.abs(freqs - f_target)))
        if idx == 0 and n > 1:
            idx = 1
        out[p] = float(power[idx])
    return out


def _emp_tests(x: np.ndarray, seed: int) -> tuple[dict, pd.DataFrame]:
    real = _power_at_periods(x, PERIODS)
    n = len(x)
    rng = np.random.default_rng(seed)
    shifts = rng.choice(np.arange(1, n), size=min(N_NULL, n - 1), replace=False)
    rows = []
    for K in shifts:
        xs = np.roll(x, int(K))
        pw = _power_at_periods(xs, PERIODS)
        rows.append({"K": int(K), **{f"p{p}": pw[p] for p in PERIODS}})
    null = pd.DataFrame(rows)
    emp = {}
    for p in PERIODS:
        col = f"p{p}"
        rp = real[p]
        if not np.isfinite(rp) or col not in null or null[col].isna().all():
            emp[p] = {"power": rp, "emp_p": None, "pass_bonf": False}
            continue
        ep = float((null[col].dropna() >= rp).mean())
        emp[p] = {
            "power": rp,
            "emp_p": ep,
            "pass_bonf": bool(ep < ALPHA_BONF),
            "pass_raw_0_01": bool(ep < 0.01),
        }
    return emp, null


def _gap_stats(day: pd.DataFrame) -> dict:
    d = day.dropna(subset=["material_turn"]).sort_values("date")
    turns = d.loc[d["material_turn"] == 1.0, "date"].to_numpy()
    if len(turns) < 5:
        return {"n_turns": int(len(turns)), "mean_gap": None, "var_gap": None}
    gaps = np.diff(turns).astype("timedelta64[D]").astype(float)
    return {
        "n_turns": int(len(turns)),
        "n_gaps": int(len(gaps)),
        "mean_gap_days": float(np.mean(gaps)),
        "var_gap_days": float(np.var(gaps)),
        "p50_gap": float(np.median(gaps)),
        "p90_gap": float(np.quantile(gaps, 0.9)),
        "note": "descriptive vs geometric; not primary verdict",
    }


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock TIME_CYCLE_v1 first")

    print("build daily panel...", flush=True)
    day = _daily_panel(pd.read_parquet(DEFAULT_GOLD))
    disc = day[day["date"] <= DISCOVERY_END.floor("D")].copy()
    hold = day[day["date"] >= HOLDOUT_START.floor("D")].copy()
    print(f"  disc_days={len(disc)} hold_days={len(hold)}", flush=True)

    run_dir = start_run(
        tag="time_cycle_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_TIME_CYCLE_v1.md",
            "periods": PERIODS,
            "N_NULL": N_NULL,
            "alpha_bonferroni": ALPHA_BONF,
            "primary": "vol_day",
            "secondary": "abs_r",
            "no_strategy": True,
        },
        notes="TIME_CYCLE_v1 endogenous spectral periods + circular-shift null. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    write_frame(disc, run_dir / "artifacts" / "day_panel_discovery.csv")

    vol = disc["vol_day"].to_numpy(float)
    vol = vol[np.isfinite(vol)]
    abr = disc["abs_r"].to_numpy(float)
    abr = abr[np.isfinite(abr)]

    print("primary vol_day spectrum + null...", flush=True)
    emp_vol, null_vol = _emp_tests(vol, SEED)
    write_frame(null_vol, run_dir / "artifacts" / "null_vol_shifts.csv")

    print("secondary abs_r spectrum + null...", flush=True)
    emp_abs, null_abs = _emp_tests(abr, SEED + 1)
    write_frame(null_abs, run_dir / "artifacts" / "null_absr_shifts.csv")

    # holdout
    hold_vol = hold["vol_day"].to_numpy(float)
    hold_vol = hold_vol[np.isfinite(hold_vol)]
    emp_hold = {}
    if len(hold_vol) > max(PERIODS) * 2:
        print("holdout vol_day...", flush=True)
        emp_hold, null_hold = _emp_tests(hold_vol, SEED + 2)
        write_frame(null_hold, run_dir / "artifacts" / "null_vol_holdout_shifts.csv")

    gaps = _gap_stats(disc)

    rows = []
    for p in PERIODS:
        rows.append(
            {
                "period": p,
                "vol_power": emp_vol[p]["power"],
                "vol_emp_p": emp_vol[p]["emp_p"],
                "vol_pass_bonf": emp_vol[p]["pass_bonf"],
                "absr_power": emp_abs[p]["power"],
                "absr_emp_p": emp_abs[p]["emp_p"],
                "absr_pass_bonf": emp_abs[p]["pass_bonf"],
                "hold_vol_emp_p": emp_hold.get(p, {}).get("emp_p"),
                "hold_vol_pass_raw_0_01": emp_hold.get(p, {}).get("pass_raw_0_01"),
            }
        )
    tbl = pd.DataFrame(rows)
    write_frame(tbl, run_dir / "artifacts" / "table_period_tests.csv")

    survivors = [p for p in PERIODS if emp_vol[p]["pass_bonf"]]
    if not survivors:
        verdict = "NULL"
    elif emp_hold and all(
        (emp_hold.get(p, {}).get("emp_p") is None) or (emp_hold[p]["emp_p"] >= 0.01)
        for p in survivors
    ):
        verdict = "UNSTABLE"
    else:
        verdict = "CANDIDATE"

    answers = {
        "verdict": verdict,
        "survivors_vol_bonferroni": survivors,
        "alpha_bonf": ALPHA_BONF,
        "emp_vol": emp_vol,
        "emp_abs_r": emp_abs,
        "emp_hold_vol": emp_hold,
        "gap_descriptive": gaps,
        "note": "Endogenous cycles only. No strategy. Lunar closed.",
    }
    (run_dir / "artifacts" / "time_cycle_diagnosis.json").write_text(
        json.dumps(answers, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "survivors": survivors,
            "min_vol_emp_p": min(
                (emp_vol[p]["emp_p"] for p in PERIODS if emp_vol[p]["emp_p"] is not None),
                default=None,
            ),
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict} survivors_bonf={survivors}",
        "vol emp_p by P: "
        + ", ".join(f"{p}:{emp_vol[p]['emp_p']}" for p in PERIODS),
        "abs_r emp_p by P: "
        + ", ".join(f"{p}:{emp_abs[p]['emp_p']}" for p in PERIODS),
        f"gaps mean={gaps.get('mean_gap_days')} p50={gaps.get('p50_gap')} n_turns={gaps.get('n_turns')}",
        "TIME_CYCLE_v1 locked. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("TIME CYCLE V1", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
