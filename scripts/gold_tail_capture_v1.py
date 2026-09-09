"""GOLD_TAIL_CAPTURE_v1 — non-directional R_fwd magnitude after H9 compression vs random.

docs/HYPOTHESIS_GOLD_TAIL_CAPTURE_v1.md
Research only. No strategy / Challenge.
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
F_COST = 0.50
ALPHA = 0.01
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_GOLD_TAIL_CAPTURE_v1.md"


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
    out["net"] = out["R_fwd"] - 2.0 * F_COST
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


def _first_break_ext(df: pd.DataFrame, idx: np.ndarray) -> np.ndarray:
    """Extension beyond compress box in first-break direction (ATR units); 0 if no break."""
    hi = df["high"].to_numpy(float)
    lo = df["low"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    n = len(df)
    out = np.full(len(idx), np.nan)
    for j, i in enumerate(idx):
        i = int(i)
        if i < COMPRESS_BARS - 1 or i + H >= n:
            continue
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            continue
        sl = slice(i - COMPRESS_BARS + 1, i + 1)
        box_hi = float(np.max(hi[sl]))
        box_lo = float(np.min(lo[sl]))
        ext = 0.0
        broken = False
        direction = 0
        for k in range(i + 1, i + H + 1):
            if not broken:
                if hi[k] >= box_hi:
                    broken = True
                    direction = 1
                    ext = max(ext, (hi[k] - box_hi) / a)
                elif lo[k] <= box_lo:
                    broken = True
                    direction = -1
                    ext = max(ext, (box_lo - lo[k]) / a)
            else:
                if direction > 0:
                    ext = max(ext, (hi[k] - box_hi) / a)
                else:
                    ext = max(ext, (box_lo - lo[k]) / a)
        out[j] = ext if broken else 0.0
    return out


def _null_means(R: np.ndarray, pool: np.ndarray, n_ev: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if len(pool) < n_ev or n_ev < 1:
        return np.array([])
    means = np.empty(N_NULL, dtype=float)
    for i in range(N_NULL):
        pick = rng.choice(pool, size=n_ev, replace=False)
        means[i] = float(np.mean(R[pick]))
    return means


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock GOLD_TAIL_CAPTURE_v1 first")

    print("prepare M15 + R_fwd...", flush=True)
    df = _prepare(pd.read_parquet(DEFAULT_GOLD))
    disc = (df["datetime"] <= DISCOVERY_END).to_numpy()
    hold = (df["datetime"] >= HOLDOUT_START).to_numpy()
    R = df["R_fwd"].to_numpy(float)
    elig = np.isfinite(df["atr_pctile"].to_numpy(float)) & np.isfinite(R)
    compress = _compress_entries(df["atr_pctile"].to_numpy(float))
    entry = compress & elig

    disc_entry = np.where(disc & entry)[0]
    disc_pool = np.where(disc & elig)[0]
    hold_entry = np.where(hold & entry)[0]
    hold_pool = np.where(hold & elig)[0]

    run_dir = start_run(
        tag="gold_tail_capture_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_GOLD_TAIL_CAPTURE_v1.md",
            "inherits": "GOLD_TAIL_EVENT_v1 compression/H",
            "F_cost": F_COST,
            "primary": "mean_R_fwd vs random",
            "N_NULL": N_NULL,
            "no_strategy": True,
        },
        notes="H12 non-directional R_fwd magnitude. Research only.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    m_real = float(np.mean(R[disc_entry]))
    med_real = float(np.median(R[disc_entry]))
    m_all = float(np.mean(R[disc_pool]))
    net = df["net"].to_numpy(float)
    p_net_comp = float(np.mean(net[disc_entry] > 0))
    p_net_all = float(np.mean(net[disc_pool] > 0))
    mean_net_comp = float(np.mean(net[disc_entry]))
    mean_net_all = float(np.mean(net[disc_pool]))

    print(f"  n_entry={len(disc_entry)} mean_R={m_real:.4f} baseline={m_all:.4f}", flush=True)
    print("null random means...", flush=True)
    null_means = _null_means(R, disc_pool, len(disc_entry), SEED)
    write_frame(pd.DataFrame({"m_null_R": null_means}), run_dir / "artifacts" / "null_means.csv")
    emp_p = float((null_means >= m_real).mean()) if len(null_means) else np.nan

    years = df["datetime"].dt.year.to_numpy()
    y_rows = []
    for y in (2024, 2025):
        ye = disc_entry[years[disc_entry] == y]
        yp = disc_pool[years[disc_pool] == y]
        y_rows.append(
            {
                "slice": f"y{y}",
                "n_entry": int(len(ye)),
                "mean_R_comp": float(np.mean(R[ye])) if len(ye) else np.nan,
                "mean_R_all": float(np.mean(R[yp])) if len(yp) else np.nan,
                "delta": (
                    float(np.mean(R[ye]) - np.mean(R[yp])) if len(ye) and len(yp) else np.nan
                ),
            }
        )
    write_frame(pd.DataFrame(y_rows), run_dir / "artifacts" / "table_year_means.csv")

    hold_m = float(np.mean(R[hold_entry])) if len(hold_entry) else np.nan
    hold_all = float(np.mean(R[hold_pool])) if len(hold_pool) else np.nan
    hold_emp = None
    if len(hold_entry) >= 30 and len(hold_pool) >= len(hold_entry):
        hn = _null_means(R, hold_pool, len(hold_entry), SEED + 1)
        if len(hn) and np.isfinite(hold_m):
            hold_emp = float((hn >= hold_m).mean())
            write_frame(pd.DataFrame({"m_null_R": hn}), run_dir / "artifacts" / "null_means_holdout.csv")

    # descriptive bands + first-break
    bands = {
        "p_R_ge_5_comp": float(np.mean(R[disc_entry] >= 5)),
        "p_R_ge_5_all": float(np.mean(R[disc_pool] >= 5)),
        "p_R_ge_8_comp": float(np.mean(R[disc_entry] >= 8)),
        "p_R_ge_8_all": float(np.mean(R[disc_pool] >= 8)),
    }
    print("first-break extension (descriptive)...", flush=True)
    # subsample random for speed if needed
    rng = np.random.default_rng(SEED)
    rand_idx = rng.choice(disc_pool, size=min(len(disc_entry), len(disc_pool)), replace=False)
    ext_comp = _first_break_ext(df, disc_entry)
    ext_rand = _first_break_ext(df, rand_idx)
    fb = {
        "mean_ext_comp": float(np.nanmean(ext_comp)),
        "mean_ext_rand": float(np.nanmean(ext_rand)),
        "p_break_comp": float(np.mean(ext_comp > 0)),
        "p_break_rand": float(np.mean(ext_rand > 0)),
    }
    write_frame(
        pd.DataFrame([{"metric": k, "value": v} for k, v in {**bands, **fb}.items()]),
        run_dir / "artifacts" / "table_secondary_desc.csv",
    )

    ent = pd.DataFrame(
        {
            "datetime": df["datetime"].iloc[disc_entry].to_numpy(),
            "R_fwd": R[disc_entry],
            "net": net[disc_entry],
            "ext_atr": ext_comp,
        }
    )
    write_frame(ent, run_dir / "artifacts" / "compression_entries_discovery.csv")

    d24, d25 = y_rows[0]["delta"], y_rows[1]["delta"]
    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA:
        if np.isfinite(d24) and np.isfinite(d25) and (d24 * d25 < 0):
            verdict = "UNSTABLE"
        else:
            verdict = "CANDIDATE"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "emp_p": emp_p,
        "mean_R_comp": m_real,
        "median_R_comp": med_real,
        "mean_R_all": m_all,
        "delta_mean": m_real - m_all,
        "n_entry": int(len(disc_entry)),
        "p_net_pos_comp": p_net_comp,
        "p_net_pos_all": p_net_all,
        "mean_net_comp": mean_net_comp,
        "mean_net_all": mean_net_all,
        "F_cost": F_COST,
        "hold_mean_R_comp": hold_m,
        "hold_mean_R_all": hold_all,
        "hold_emp_p": hold_emp,
        "years": y_rows,
        "secondary": {**bands, **fb},
        "null_mean": float(np.mean(null_means)) if len(null_means) else None,
        "null_p95": float(np.quantile(null_means, 0.95)) if len(null_means) else None,
    }
    (run_dir / "artifacts" / "capture_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} mean_R_comp={m_real} mean_R_all={m_all} delta={m_real - m_all}",
        f"n_entry={len(disc_entry)} median_R={med_real} p_net_pos comp/all={p_net_comp}/{p_net_all}",
        f"y2024 d={d24} y2025 d={d25} hold mean_R={hold_m}/{hold_all} hold_emp={hold_emp}",
        f"secondary ext_comp={fb['mean_ext_comp']} ext_rand={fb['mean_ext_rand']}",
        "GOLD_TAIL_CAPTURE_v1 locked. No strategy / challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "mean_R_comp": m_real,
            "mean_R_all": m_all,
            "n_entries": int(len(disc_entry)),
            "hold_emp_p": hold_emp,
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("GOLD TAIL CAPTURE V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
