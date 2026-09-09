"""GOLD_TAIL_MECHANISM_v1 — prior-day range location → side on compress+tail.

docs/HYPOTHESIS_GOLD_TAIL_MECHANISM_v1.md
Inherits H9 compression/H/q95. Research only.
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
ATR_PCTILE_MAX = 0.20
COMPRESS_BARS = 8
H = 16
TAIL_Q = 0.95
ALPHA = 0.01
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_GOLD_TAIL_MECHANISM_v1.md"


def _session_bucket(hour: int) -> str:
    if 0 <= hour < 6:
        return "asia"
    if 6 <= hour < 8:
        return "pre_london"
    if 8 <= hour < 12:
        return "london"
    if 12 <= hour < 20:
        return "ny"
    return "other"


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    for col in ("atr", "atr_pctile", "close", "high", "low"):
        if col not in out.columns:
            raise SystemExit(f"missing: {col}")

    hi = out["high"].to_numpy(float)
    lo = out["low"].to_numpy(float)
    atr = out["atr"].to_numpy(float)
    s_hi, s_lo = pd.Series(hi), pd.Series(lo)
    fwd_max_hi = s_hi.iloc[::-1].rolling(H, min_periods=H).max().iloc[::-1].shift(-1)
    fwd_min_lo = s_lo.iloc[::-1].rolling(H, min_periods=H).min().iloc[::-1].shift(-1)
    span = (fwd_max_hi - fwd_min_lo).to_numpy(float)
    out["R_fwd"] = span / np.where(np.isfinite(atr) & (atr > 0), atr, np.nan)
    out["close_fwd"] = out["close"].shift(-H)
    out["fwd_atr"] = (out["close_fwd"] - out["close"]) / out["atr"].replace(0, np.nan)

    out["date"] = out["datetime"].dt.floor("D")
    day = (
        out.groupby("date", as_index=False)
        .agg(high_d=("high", "max"), low_d=("low", "min"))
        .sort_values("date")
    )
    day["high_prev"] = day["high_d"].shift(1)
    day["low_prev"] = day["low_d"].shift(1)
    out = out.merge(day[["date", "high_prev", "low_prev"]], on="date", how="left")
    denom = (out["high_prev"] - out["low_prev"]).to_numpy(float)
    loc = (out["close"].to_numpy(float) - out["low_prev"].to_numpy(float)) / np.where(
        np.isfinite(denom) & (np.abs(denom) > 1e-12), denom, np.nan
    )
    out["loc"] = loc
    out["side"] = np.where(loc >= 0.5, 1.0, -1.0)
    out.loc[~np.isfinite(loc), "side"] = np.nan

    out["atr_slope"] = out["atr"] - out["atr"].shift(8)
    out["hour"] = out["datetime"].dt.hour
    out["session"] = out["hour"].map(_session_bucket)
    return out


def _compress_entries(atr_pctile: np.ndarray) -> np.ndarray:
    n = len(atr_pctile)
    below = np.isfinite(atr_pctile) & (atr_pctile <= ATR_PCTILE_MAX)
    run = np.zeros(n, dtype=bool)
    if n >= COMPRESS_BARS:
        c = np.cumsum(below.astype(int))
        c = np.insert(c, 0, 0)
        for i in range(COMPRESS_BARS - 1, n):
            run[i] = (c[i + 1] - c[i + 1 - COMPRESS_BARS]) == COMPRESS_BARS
    prev = np.roll(run, 1)
    prev[0] = False
    return run & ~prev


def _align_rate(fwd: np.ndarray, side: np.ndarray) -> tuple[float, int]:
    m = np.isfinite(fwd) & (fwd != 0) & np.isfinite(side)
    if m.sum() == 0:
        return np.nan, 0
    return float(np.mean(np.sign(fwd[m]) == np.sign(side[m]))), int(m.sum())


def _null_emp(fwd: np.ndarray, side: np.ndarray, seed: int) -> tuple[float, float, np.ndarray]:
    p_real, n = _align_rate(fwd, side)
    if n < 20 or not np.isfinite(p_real):
        return p_real, np.nan, np.array([])
    rng = np.random.default_rng(seed)
    m = np.isfinite(fwd) & (fwd != 0) & np.isfinite(side)
    f, s = fwd[m], side[m].copy()
    rates = np.empty(N_NULL, dtype=float)
    for i in range(N_NULL):
        rates[i] = float(np.mean(np.sign(f) == np.sign(rng.permutation(s))))
    return p_real, float((rates >= p_real).mean()), rates


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock GOLD_TAIL_MECHANISM_v1 first")

    print("prepare M15 + prior-day loc...", flush=True)
    df = _prepare(pd.read_parquet(DEFAULT_GOLD))
    disc = (df["datetime"] <= DISCOVERY_END).to_numpy()
    hold = (df["datetime"] >= HOLDOUT_START).to_numpy()
    elig = (
        np.isfinite(df["atr_pctile"].to_numpy(float))
        & np.isfinite(df["R_fwd"].to_numpy(float))
        & np.isfinite(df["fwd_atr"].to_numpy(float))
        & np.isfinite(df["side"].to_numpy(float))
    )
    compress = _compress_entries(df["atr_pctile"].to_numpy(float))
    R = df["R_fwd"].to_numpy(float)
    fwd = df["fwd_atr"].to_numpy(float)
    side = df["side"].to_numpy(float)
    loc = df["loc"].to_numpy(float)

    disc_elig = np.where(disc & elig)[0]
    q95 = float(np.quantile(R[disc_elig], TAIL_Q))
    tail = R >= q95
    entry = compress & elig
    prim = np.where(disc & entry & tail)[0]
    all_comp = np.where(disc & entry)[0]
    hold_prim = np.where(hold & entry & (R >= q95) & np.isfinite(side))[0]

    run_dir = start_run(
        tag="gold_tail_mechanism_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_GOLD_TAIL_MECHANISM_v1.md",
            "inherits": "GOLD_TAIL_EVENT_v1",
            "side_rule": "prior_day_loc>=0.5 → +1 else -1",
            "q95_discovery": q95,
            "H": H,
            "N_NULL": N_NULL,
            "no_strategy": True,
        },
        notes="H11 prior-day location side on compress+tail. Research only.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    print(f"  q95={q95:.4f} n_primary={len(prim)}", flush=True)
    p_align, emp_p, null_rates = _null_emp(fwd[prim], side[prim], SEED)
    write_frame(pd.DataFrame({"p_null_align": null_rates}), run_dir / "artifacts" / "null_rates.csv")

    p_all, n_all = _align_rate(fwd[all_comp], side[all_comp])
    years = df["datetime"].dt.year.to_numpy()
    y_rows = []
    for y in (2024, 2025):
        yi = prim[years[prim] == y]
        py, ny = _align_rate(fwd[yi], side[yi])
        y_rows.append({"slice": f"y{y}", "n": ny, "p_align": py})
    write_frame(pd.DataFrame(y_rows), run_dir / "artifacts" / "table_year_align.csv")

    hold_p, hold_emp, hold_null = _null_emp(fwd[hold_prim], side[hold_prim], SEED + 1)
    if len(hold_null):
        write_frame(pd.DataFrame({"p_null_align": hold_null}), run_dir / "artifacts" / "null_rates_holdout.csv")

    sess = df["session"].to_numpy()
    sess_rows = []
    for s in ("asia", "pre_london", "london", "ny", "other"):
        si = prim[sess[prim] == s]
        py, ny = _align_rate(fwd[si], side[si])
        sess_rows.append({"session": s, "n": ny, "p_align": py})
    write_frame(pd.DataFrame(sess_rows), run_dir / "artifacts" / "table_session_desc.csv")

    # loc tercile descriptive
    loc_p = loc[prim]
    qs = np.nanquantile(loc_p[np.isfinite(loc_p)], [1 / 3, 2 / 3])
    terc = np.full(len(prim), -1)
    terc[loc_p <= qs[0]] = 0
    terc[(loc_p > qs[0]) & (loc_p <= qs[1])] = 1
    terc[loc_p > qs[1]] = 2
    t_rows = []
    for k, name in enumerate(("low", "mid", "high")):
        m = terc == k
        if m.sum() == 0:
            continue
        t_rows.append(
            {
                "tercile": name,
                "n": int(m.sum()),
                "mean_abs_fwd": float(np.nanmean(np.abs(fwd[prim][m]))),
                "mean_R_fwd": float(np.nanmean(R[prim][m])),
                "p_align": _align_rate(fwd[prim][m], side[prim][m])[0],
            }
        )
    write_frame(pd.DataFrame(t_rows), run_dir / "artifacts" / "table_loc_tercile_desc.csv")

    ent = pd.DataFrame(
        {
            "datetime": df["datetime"].iloc[prim].to_numpy(),
            "loc": loc[prim],
            "side": side[prim],
            "fwd_atr": fwd[prim],
            "R_fwd": R[prim],
            "align": np.sign(fwd[prim]) == np.sign(side[prim]),
            "session": sess[prim],
        }
    )
    write_frame(ent, run_dir / "artifacts" / "primary_events_discovery.csv")

    d24, d25 = y_rows[0]["p_align"], y_rows[1]["p_align"]
    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA:
        if np.isfinite(d24) and np.isfinite(d25) and ((d24 - 0.5) * (d25 - 0.5) < 0):
            verdict = "UNSTABLE"
        else:
            verdict = "CANDIDATE"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "emp_p": emp_p,
        "p_align_primary": p_align,
        "n_primary": int(len(prim)),
        "p_align_all_compress": p_all,
        "n_all_compress": n_all,
        "q95": q95,
        "hold_p_align": hold_p,
        "hold_emp_p": hold_emp,
        "n_hold_primary": int(len(hold_prim)),
        "years": y_rows,
        "sessions": sess_rows,
        "loc_terciles": t_rows,
        "null_mean": float(np.mean(null_rates)) if len(null_rates) else None,
    }
    (run_dir / "artifacts" / "mechanism_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} p_align={p_align} n_primary={len(prim)}",
        f"all_compress p_align={p_all} n={n_all}",
        f"y2024 p={d24} y2025 p={d25} hold p={hold_p} hold_emp={hold_emp}",
        "GOLD_TAIL_MECHANISM_v1 locked. No strategy / challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "p_align": p_align,
            "n_primary": int(len(prim)),
            "hold_emp_p": hold_emp,
            "hold_p_align": hold_p,
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("GOLD TAIL MECHANISM V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
