"""LUNAR_HARMONIC_v1 (H5) — sin/cos(φ) market-state + circular-shift placebo.

docs/HYPOTHESIS_LUNAR_HARMONIC_v1.md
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
from scipy import stats

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log_block
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

DISCOVERY_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
HOLDOUT_START = pd.Timestamp("2026-01-01 00:00:00", tz="UTC")
SEED = 42
N_NULL = 200
HORIZON = 16
ALPHA = 0.01
PLACEBO_P = 0.05
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_LUNAR_HARMONIC_v1.md"


def _ols_joint(y: np.ndarray, sin_a: np.ndarray, cos_a: np.ndarray) -> dict:
    m = np.isfinite(y) & np.isfinite(sin_a) & np.isfinite(cos_a)
    y, s, c = y[m], sin_a[m], cos_a[m]
    n = len(y)
    if n < 100:
        return {"n": n, "p_joint": None, "R": None, "rsq": None}
    X = np.column_stack([np.ones(n), s, c])
    # restricted: intercept only
    X0 = np.ones((n, 1))
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    b0, *_ = np.linalg.lstsq(X0, y, rcond=None)
    yhat = X @ b
    yhat0 = X0 @ b0
    sse = float(np.sum((y - yhat) ** 2))
    sse0 = float(np.sum((y - yhat0) ** 2))
    df1, df2 = 2, n - 3
    if sse <= 0 or df2 <= 0:
        return {"n": n, "p_joint": None, "R": None, "rsq": None}
    F = ((sse0 - sse) / df1) / (sse / df2)
    p = float(stats.f.sf(F, df1, df2))
    R = float(np.hypot(b[1], b[2]))
    sst = float(np.sum((y - y.mean()) ** 2))
    rsq = float(1 - sse / sst) if sst > 0 else None
    return {
        "n": int(n),
        "p_joint": p,
        "R": R,
        "rsq": rsq,
        "beta_sin": float(b[1]),
        "beta_cos": float(b[2]),
        "F": float(F),
    }


def _logit_joint(y: np.ndarray, sin_a: np.ndarray, cos_a: np.ndarray) -> dict:
    """Joint LR test via nested logistic (IRLS) vs intercept-only."""
    m = np.isfinite(y) & np.isfinite(sin_a) & np.isfinite(cos_a)
    y = y[m].astype(float)
    s, c = sin_a[m], cos_a[m]
    n = len(y)
    if n < 200 or y.sum() < 20 or (n - y.sum()) < 20:
        return {"n": n, "p_joint": None, "R": None}

    def _fit(X: np.ndarray) -> tuple[np.ndarray, float]:
        # IRLS logistic
        beta = np.zeros(X.shape[1])
        for _ in range(40):
            eta = X @ beta
            eta = np.clip(eta, -30, 30)
            p = 1 / (1 + np.exp(-eta))
            w = p * (1 - p)
            w = np.clip(w, 1e-8, None)
            z = eta + (y - p) / w
            WX = X * w[:, None]
            try:
                beta_new = np.linalg.solve(X.T @ WX, X.T @ (w * z))
            except np.linalg.LinAlgError:
                beta_new, *_ = np.linalg.lstsq(X.T @ WX, X.T @ (w * z), rcond=None)
            if np.max(np.abs(beta_new - beta)) < 1e-8:
                beta = beta_new
                break
            beta = beta_new
        eta = np.clip(X @ beta, -30, 30)
        p = 1 / (1 + np.exp(-eta))
        p = np.clip(p, 1e-12, 1 - 1e-12)
        ll = float(np.sum(y * np.log(p) + (1 - y) * np.log(1 - p)))
        return beta, ll

    X = np.column_stack([np.ones(n), s, c])
    X0 = np.ones((n, 1))
    b, ll = _fit(X)
    _, ll0 = _fit(X0)
    lr = 2 * (ll - ll0)
    p = float(stats.chi2.sf(max(lr, 0), 2))
    return {
        "n": int(n),
        "p_joint": p,
        "R": float(np.hypot(b[1], b[2])),
        "beta_sin": float(b[1]),
        "beta_cos": float(b[2]),
        "lr": float(lr),
    }


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    need = ["datetime", "high", "low", "close", "atr", "sun_deg", "moon_deg", "approach_dir"]
    for c in need:
        if c not in df.columns:
            raise SystemExit(f"Missing {c}")
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    phi = (out["moon_deg"].to_numpy(float) - out["sun_deg"].to_numpy(float)) % 360.0
    out["phi"] = phi
    atr = out["atr"].to_numpy(float)
    out["hl_atr"] = (out["high"].to_numpy(float) - out["low"].to_numpy(float)) / np.where(
        atr > 0, atr, np.nan
    )
    close = out["close"].to_numpy(float)
    ad = out["approach_dir"].to_numpy(float)
    persist = np.full(len(out), np.nan)
    for i in range(len(out) - HORIZON):
        if ad[i] == 0 or not np.isfinite(ad[i]):
            continue
        dlt = close[i + HORIZON] - close[i]
        if not np.isfinite(dlt):
            continue
        persist[i] = 1.0 if np.sign(dlt) == np.sign(ad[i]) else 0.0
    out["persist"] = persist
    out["date"] = out["datetime"].dt.floor("D")
    return out


def _sincos(phi_deg: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    r = np.deg2rad(phi_deg % 360.0)
    return np.sin(r), np.cos(r)


def _day_frame(bars: pd.DataFrame, phi: np.ndarray, disc_dates: set, thr: float | None) -> tuple[pd.DataFrame, float]:
    tmp = bars[["date"]].copy()
    tmp["phi"] = phi
    tmp["hl_atr"] = bars["hl_atr"].to_numpy()
    day = (
        tmp.groupby("date", as_index=False)
        .agg(vol_day=("hl_atr", "mean"), phi_mean=("phi", "mean"))
        .sort_values("date")
        .reset_index(drop=True)
    )
    day["vol_prev"] = day["vol_day"].shift(1)
    day["dvol"] = (day["vol_day"] - day["vol_prev"]).abs()
    if thr is None:
        thr = float(day.loc[day["date"].isin(disc_dates), "dvol"].dropna().quantile(0.75))
    day["transition"] = (day["dvol"] >= thr).astype(float)
    day.loc[day["dvol"].isna(), "transition"] = np.nan
    s, c = _sincos(day["phi_mean"].to_numpy())
    day["sin"], day["cos"] = s, c
    return day, thr


def _fit_families(bars: pd.DataFrame, phi: np.ndarray, disc_mask: np.ndarray, thr: float | None) -> tuple[dict, float]:
    s, c = _sincos(phi)
    y_vol = bars["hl_atr"].to_numpy(float)
    y_per = bars["persist"].to_numpy(float)
    A = _ols_joint(y_vol[disc_mask], s[disc_mask], c[disc_mask])
    B = _logit_joint(y_per[disc_mask], s[disc_mask], c[disc_mask])

    disc_dates = set(bars.loc[disc_mask, "date"])
    day, thr_out = _day_frame(bars, phi, disc_dates, thr)
    day_disc = day["date"].isin(disc_dates).to_numpy()
    C = _logit_joint(
        day["transition"].to_numpy(float)[day_disc],
        day["sin"].to_numpy(float)[day_disc],
        day["cos"].to_numpy(float)[day_disc],
    )
    return {"A_vol": A, "B_persist": B, "C_transition": C}, thr_out


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock H5 first")

    print("prep...", flush=True)
    bars = _prep(pd.read_parquet(DEFAULT_GOLD))
    disc_mask = (bars["datetime"] <= DISCOVERY_END).to_numpy()
    hold_mask = (bars["datetime"] >= HOLDOUT_START).to_numpy()
    phi = bars["phi"].to_numpy(float)
    n = len(phi)
    print(f"  n={n} disc={int(disc_mask.sum())}", flush=True)

    run_dir = start_run(
        tag="lunar_harmonic_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_LUNAR_HARMONIC_v1.md",
            "N_NULL": N_NULL,
            "alpha": ALPHA,
            "placebo": "circular_shift_phi",
            "no_strategy": True,
        },
        notes="H5 lunar harmonic sin/cos + circular-shift placebo. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    print("fit real...", flush=True)
    real, thr = _fit_families(bars, phi, disc_mask, None)
    hold_res, _ = _fit_families(bars, phi, hold_mask, thr)

    rng = np.random.default_rng(SEED)
    # unique shifts
    shifts = rng.choice(np.arange(1, n), size=min(N_NULL, n - 1), replace=False)
    null_rows = []
    print(f"placebo circular shifts N={len(shifts)}...", flush=True)
    for i, K in enumerate(shifts):
        if (i + 1) % 40 == 0:
            print(f"  null {i+1}/{len(shifts)}", flush=True)
        phi_n = np.roll(phi, int(K))
        fit_n, _ = _fit_families(bars, phi_n, disc_mask, thr)
        null_rows.append(
            {
                "K": int(K),
                "A_p": fit_n["A_vol"]["p_joint"],
                "A_R": fit_n["A_vol"]["R"],
                "B_p": fit_n["B_persist"]["p_joint"],
                "B_R": fit_n["B_persist"]["R"],
                "C_p": fit_n["C_transition"]["p_joint"],
                "C_R": fit_n["C_transition"]["R"],
            }
        )
    null_df = pd.DataFrame(null_rows)
    write_frame(null_df, run_dir / "artifacts" / "null_circular_shifts.csv")

    def _emp_p(real_p: float | None, null_ps: pd.Series) -> float | None:
        if real_p is None or null_ps.dropna().empty:
            return None
        return float((null_ps.dropna() <= real_p).mean())

    families = {}
    for key, short in [("A_vol", "A"), ("B_persist", "B"), ("C_transition", "C")]:
        rp = real[key]["p_joint"]
        emp = _emp_p(rp, null_df[f"{short}_p"])
        survives = (
            rp is not None
            and rp < ALPHA
            and emp is not None
            and emp < PLACEBO_P
        )
        families[key] = {
            "real": real[key],
            "holdout": hold_res[key],
            "emp_placebo_p": emp,
            "survives_placebo": survives,
        }

    survivors = [k for k, v in families.items() if v["survives_placebo"]]
    if not survivors:
        verdict = "NULL"
    else:
        # unstable if all survivors have holdout p >= alpha
        if all(
            (families[k]["holdout"].get("p_joint") is None)
            or (families[k]["holdout"]["p_joint"] >= ALPHA)
            for k in survivors
        ):
            verdict = "UNSTABLE"
        else:
            verdict = "CANDIDATE"

    answers = {
        "verdict": verdict,
        "survivors": survivors,
        "families": families,
        "transition_threshold_q75": thr,
        "N_NULL": len(shifts),
        "note": "Circular-shift placebo. No strategy.",
    }
    # JSON-safe
    (run_dir / "artifacts" / "lunar_harmonic_diagnosis.json").write_text(
        json.dumps(answers, indent=2, default=str), encoding="utf-8"
    )

    summary_tbl = pd.DataFrame(
        [
            {
                "family": k,
                "p_joint": v["real"]["p_joint"],
                "R": v["real"]["R"],
                "emp_placebo_p": v["emp_placebo_p"],
                "survives": v["survives_placebo"],
                "hold_p_joint": v["holdout"]["p_joint"],
            }
            for k, v in families.items()
        ]
    )
    write_frame(summary_tbl, run_dir / "artifacts" / "table_harmonic_summary.csv")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "survivors": survivors,
            "A_p": real["A_vol"]["p_joint"],
            "B_p": real["B_persist"]["p_joint"],
            "C_p": real["C_transition"]["p_joint"],
            "A_emp": families["A_vol"]["emp_placebo_p"],
            "B_emp": families["B_persist"]["emp_placebo_p"],
            "C_emp": families["C_transition"]["emp_placebo_p"],
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict} survivors={survivors}",
        f"A_vol p={real['A_vol']['p_joint']} R={real['A_vol']['R']} emp={families['A_vol']['emp_placebo_p']}",
        f"B_persist p={real['B_persist']['p_joint']} R={real['B_persist']['R']} emp={families['B_persist']['emp_placebo_p']}",
        f"C_trans p={real['C_transition']['p_joint']} R={real['C_transition']['R']} emp={families['C_transition']['emp_placebo_p']}",
        f"hold A/B/C p={hold_res['A_vol']['p_joint']}/{hold_res['B_persist']['p_joint']}/{hold_res['C_transition']['p_joint']}",
        "H5 locked. Circular-shift placebo. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("LUNAR HARMONIC H5", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
