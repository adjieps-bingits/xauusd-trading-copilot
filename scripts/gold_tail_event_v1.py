"""GOLD_TAIL_EVENT_v1 — compression → rare intraday forward-range tail vs random time.

docs/HYPOTHESIS_GOLD_TAIL_EVENT_v1.md
Research only. No strategy / challenge.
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
K_SECONDARY = 3.0
ALPHA = 0.01
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_GOLD_TAIL_EVENT_v1.md"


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
    if "atr_pctile" not in out.columns or out["atr_pctile"].isna().all():
        raise SystemExit("gold parquet missing atr_pctile — enrich features first")
    if "atr" not in out.columns:
        raise SystemExit("gold parquet missing atr")
    hi = out["high"].to_numpy(float)
    lo = out["low"].to_numpy(float)
    atr = out["atr"].to_numpy(float)
    # forward H-bar range starting at t+1 (vectorized via reverse rolling)
    s_hi = pd.Series(hi)
    s_lo = pd.Series(lo)
    fwd_max_hi = s_hi.iloc[::-1].rolling(H, min_periods=H).max().iloc[::-1].shift(-1)
    fwd_min_lo = s_lo.iloc[::-1].rolling(H, min_periods=H).min().iloc[::-1].shift(-1)
    span = (fwd_max_hi - fwd_min_lo).to_numpy(float)
    r = span / np.where(np.isfinite(atr) & (atr > 0), atr, np.nan)
    out["R_fwd"] = r
    # bar range / atr for secondary descriptive
    bar_ra = (hi - lo) / np.where(atr > 0, atr, np.nan)
    out["bar_range_atr"] = bar_ra
    out["bar_range_pctile"] = (
        pd.Series(bar_ra)
        .rolling(96 * 5, min_periods=96)
        .apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False)
    )
    out["hour"] = out["datetime"].dt.hour
    out["session"] = out["hour"].map(_session_bucket)
    return out


def _compress_entries(atr_pctile: np.ndarray) -> np.ndarray:
    """True at first bar of runs where last COMPRESS_BARS bars all ≤ ATR_PCTILE_MAX."""
    n = len(atr_pctile)
    ok = np.zeros(n, dtype=bool)
    # rolling all-compressed
    below = np.isfinite(atr_pctile) & (atr_pctile <= ATR_PCTILE_MAX)
    # need COMPRESS_BARS consecutive True ending at i
    run = np.zeros(n, dtype=bool)
    if n >= COMPRESS_BARS:
        # cumulative
        c = np.cumsum(below.astype(int))
        c = np.insert(c, 0, 0)
        for i in range(COMPRESS_BARS - 1, n):
            run[i] = (c[i + 1] - c[i + 1 - COMPRESS_BARS]) == COMPRESS_BARS
    # first of contiguous run
    prev = np.roll(run, 1)
    prev[0] = False
    ok = run & ~prev
    return ok


def _eligible_mask(df: pd.DataFrame) -> np.ndarray:
    return (
        np.isfinite(df["atr_pctile"].to_numpy(float))
        & np.isfinite(df["R_fwd"].to_numpy(float))
        & np.isfinite(df["atr"].to_numpy(float))
    )


def _null_rates(
    tail: np.ndarray,
    pool_idx: np.ndarray,
    n_events: int,
    seed: int,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if len(pool_idx) < n_events or n_events < 1:
        return np.array([], dtype=float)
    rates = np.empty(N_NULL, dtype=float)
    for i in range(N_NULL):
        pick = rng.choice(pool_idx, size=n_events, replace=False)
        rates[i] = float(np.mean(tail[pick]))
    return rates


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock GOLD_TAIL_EVENT_v1 first")

    print("load M15 + forward R...", flush=True)
    df = _prepare(pd.read_parquet(DEFAULT_GOLD))
    disc = (df["datetime"] <= DISCOVERY_END).to_numpy()
    hold = (df["datetime"] >= HOLDOUT_START).to_numpy()
    elig = _eligible_mask(df)
    compress = _compress_entries(df["atr_pctile"].to_numpy(float))

    R = df["R_fwd"].to_numpy(float)
    disc_elig_idx = np.where(disc & elig)[0]
    if len(disc_elig_idx) < 500:
        raise SystemExit(f"too few discovery eligible bars: {len(disc_elig_idx)}")

    q95 = float(np.quantile(R[disc_elig_idx], TAIL_Q))
    tail = R >= q95

    entry = compress & elig
    disc_entry_idx = np.where(disc & entry)[0]
    hold_entry_idx = np.where(hold & entry)[0]

    run_dir = start_run(
        tag="gold_tail_event_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_GOLD_TAIL_EVENT_v1.md",
            "atr_pctile_max": ATR_PCTILE_MAX,
            "compress_bars": COMPRESS_BARS,
            "H": H,
            "tail_q": TAIL_Q,
            "q95_discovery": q95,
            "K_secondary": K_SECONDARY,
            "N_NULL": N_NULL,
            "no_strategy": True,
        },
        notes="GOLD_TAIL_EVENT_v1 compression→top5% forward range. Research only.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    p_real = float(np.mean(tail[disc_entry_idx])) if len(disc_entry_idx) else np.nan
    p_all = float(np.mean(tail[disc_elig_idx]))
    p_k3_comp = float(np.mean(R[disc_entry_idx] >= K_SECONDARY)) if len(disc_entry_idx) else np.nan
    p_k3_all = float(np.mean(R[disc_elig_idx] >= K_SECONDARY))

    # year slices
    years = df["datetime"].dt.year.to_numpy()
    y_rows = []
    for y in (2024, 2025):
        yi = np.where(disc & elig & (years == y))[0]
        ye = np.where(disc & entry & (years == y))[0]
        y_rows.append(
            {
                "slice": f"y{y}",
                "n_entry": int(len(ye)),
                "p_comp_tail": float(np.mean(tail[ye])) if len(ye) else np.nan,
                "p_all_tail": float(np.mean(tail[yi])) if len(yi) else np.nan,
                "delta": (
                    float(np.mean(tail[ye]) - np.mean(tail[yi]))
                    if len(ye) and len(yi)
                    else np.nan
                ),
            }
        )

    hold_elig_idx = np.where(hold & elig)[0]
    p_hold_comp = float(np.mean(tail[hold_entry_idx])) if len(hold_entry_idx) else np.nan
    p_hold_all = float(np.mean(tail[hold_elig_idx])) if len(hold_elig_idx) else np.nan

    # session descriptive on discovery entries
    sess = df["session"].to_numpy()
    sess_rows = []
    for s in ("asia", "pre_london", "london", "ny", "other"):
        si = disc_entry_idx[sess[disc_entry_idx] == s]
        sess_rows.append(
            {
                "session": s,
                "n": int(len(si)),
                "p_tail": float(np.mean(tail[si])) if len(si) else np.nan,
            }
        )
    write_frame(pd.DataFrame(sess_rows), run_dir / "artifacts" / "table_session_desc.csv")
    write_frame(pd.DataFrame(y_rows), run_dir / "artifacts" / "table_year_rates.csv")

    # range-compression overlap descriptive
    brp = df["bar_range_pctile"].to_numpy(float)
    range_comp = np.isfinite(brp) & (brp <= ATR_PCTILE_MAX)
    both = disc_entry_idx[range_comp[disc_entry_idx]]
    p_both = float(np.mean(tail[both])) if len(both) else np.nan

    print(f"  q95={q95:.4f} n_entry={len(disc_entry_idx)} p_real={p_real} p_all={p_all}", flush=True)
    print("null random timestamps...", flush=True)
    null_rates = _null_rates(tail, disc_elig_idx, len(disc_entry_idx), SEED)
    write_frame(pd.DataFrame({"p_null_tail": null_rates}), run_dir / "artifacts" / "null_rates.csv")

    emp_p = float((null_rates >= p_real).mean()) if len(null_rates) and np.isfinite(p_real) else np.nan

    hold_emp = None
    if len(hold_entry_idx) >= 30 and len(hold_elig_idx) >= len(hold_entry_idx):
        hn = _null_rates(tail, hold_elig_idx, len(hold_entry_idx), SEED + 1)
        if len(hn) and np.isfinite(p_hold_comp):
            hold_emp = float((hn >= p_hold_comp).mean())
            write_frame(pd.DataFrame({"p_null_tail": hn}), run_dir / "artifacts" / "null_rates_holdout.csv")

    # sample entries
    ent = pd.DataFrame(
        {
            "datetime": df["datetime"].iloc[disc_entry_idx].to_numpy(),
            "atr_pctile": df["atr_pctile"].iloc[disc_entry_idx].to_numpy(),
            "R_fwd": R[disc_entry_idx],
            "tail": tail[disc_entry_idx],
            "session": sess[disc_entry_idx],
        }
    )
    write_frame(ent, run_dir / "artifacts" / "compression_entries_discovery.csv")

    d24 = y_rows[0]["delta"]
    d25 = y_rows[1]["delta"]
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
        "hold_emp_p": hold_emp,
        "q95_discovery": q95,
        "p_real_tail": p_real,
        "p_all_tail": p_all,
        "delta": (p_real - p_all) if np.isfinite(p_real) else None,
        "p_k3_comp": p_k3_comp,
        "p_k3_all": p_k3_all,
        "n_entry": int(len(disc_entry_idx)),
        "p_hold_comp": p_hold_comp,
        "p_hold_all": p_hold_all,
        "p_vol_and_range_comp_tail": p_both,
        "n_vol_and_range_comp": int(len(both)),
        "years": y_rows,
        "sessions": sess_rows,
        "null_mean": float(np.mean(null_rates)) if len(null_rates) else None,
        "null_p95": float(np.quantile(null_rates, 0.95)) if len(null_rates) else None,
    }
    (run_dir / "artifacts" / "tail_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} hold_emp={hold_emp}",
        f"q95={q95:.4f} p_comp={p_real} p_all={p_all} delta={p_real - p_all if np.isfinite(p_real) else None}",
        f"n_entry={len(disc_entry_idx)} secondary R>=3: comp={p_k3_comp} all={p_k3_all}",
        f"y2024 delta={d24} y2025 delta={d25} hold p_comp={p_hold_comp} p_all={p_hold_all}",
        "GOLD_TAIL_EVENT_v1 locked. No strategy / challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "hold_emp_p": hold_emp,
            "p_comp_tail": p_real,
            "p_all_tail": p_all,
            "q95": q95,
            "n_entries": int(len(disc_entry_idx)),
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("GOLD TAIL EVENT V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
