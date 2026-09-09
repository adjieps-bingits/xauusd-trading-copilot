"""GOLD_EXPANSION_v1 — compression → range expansion vs random-day null.

docs/HYPOTHESIS_GOLD_EXPANSION_v1.md
Research only. No strategy / direction / challenge sizing.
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
ATR_WIN = 60
ATR_PCTILE_MAX = 0.20
COMPRESS_MIN_DAYS = 2
H = 5
K_PRIMARY = 2.0
K_SECONDARY = (1.5, 3.0)
ALPHA = 0.01
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_GOLD_EXPANSION_v1.md"


def _daily_panel(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    day = (
        out.groupby("date", as_index=False)
        .agg(
            high_d=("high", "max"),
            low_d=("low", "min"),
            close_d=("close", "last"),
            atr_d=("atr", "mean"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    atr = day["atr_d"]
    day["atr_pctile_d"] = atr.rolling(ATR_WIN, min_periods=max(20, ATR_WIN // 3)).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False
    )
    return day


def _compression_entries(day: pd.DataFrame) -> pd.Series:
    """True on first day of each contiguous compress run (min length COMPRESS_MIN_DAYS)."""
    pct = day["atr_pctile_d"]
    compress = (pct <= ATR_PCTILE_MAX).fillna(False)
    # day t qualifies if t and t-1 compressed (min 2 days ending at t)
    streak_ok = compress & compress.shift(1).fillna(False)
    if COMPRESS_MIN_DAYS > 2:
        for k in range(2, COMPRESS_MIN_DAYS):
            streak_ok = streak_ok & compress.shift(k).fillna(False)
    # first day of run: streak_ok today, not streak_ok yesterday
    entry = streak_ok & ~streak_ok.shift(1).fillna(False)
    return entry


def _fwd_range_atr(day: pd.DataFrame, i: int, h: int) -> float:
    """range over i+1..i+h divided by atr_d[i]."""
    n = len(day)
    j1, j2 = i + 1, i + h
    if j2 >= n or i < 0:
        return np.nan
    atr = float(day["atr_d"].iloc[i])
    if not np.isfinite(atr) or atr <= 0:
        return np.nan
    hi = float(day["high_d"].iloc[j1 : j2 + 1].max())
    lo = float(day["low_d"].iloc[j1 : j2 + 1].min())
    return (hi - lo) / atr


def _expansion_flags(day: pd.DataFrame, idx: np.ndarray, ks: tuple[float, ...]) -> dict[float, np.ndarray]:
    out: dict[float, list] = {k: [] for k in ks}
    for i in idx:
        r = _fwd_range_atr(day, int(i), H)
        for k in ks:
            out[k].append(bool(np.isfinite(r) and r >= k) if np.isfinite(r) else False)
    return {k: np.asarray(v, dtype=bool) for k, v in out.items()}


def _rate(flags: np.ndarray) -> float:
    if len(flags) == 0:
        return np.nan
    return float(np.mean(flags))


def _null_rates(
    day: pd.DataFrame,
    eligible_idx: np.ndarray,
    n_events: int,
    k: float,
    seed: int,
) -> np.ndarray:
    """eligible_idx = discovery indices with enough forward window + finite atr_pctile."""
    rng = np.random.default_rng(seed)
    rates = []
    pool = eligible_idx[eligible_idx <= (len(day) - H - 1)]
    if len(pool) < n_events:
        return np.array([], dtype=float)
    for _ in range(N_NULL):
        pick = rng.choice(pool, size=n_events, replace=False)
        flags = _expansion_flags(day, pick, (k,))[k]
        rates.append(_rate(flags))
    return np.asarray(rates, dtype=float)


def _eval_slice(day: pd.DataFrame, mask: pd.Series, label: str) -> dict:
    ks = (K_PRIMARY,) + K_SECONDARY
    entries = _compression_entries(day) & mask & day["atr_pctile_d"].notna()
    # need forward window
    idx = np.where(entries.to_numpy())[0]
    idx = idx[idx <= (len(day) - H - 1)]
    flags = _expansion_flags(day, idx, ks)

    # all days baseline in slice
    all_idx = np.where(mask.to_numpy() & day["atr_pctile_d"].notna())[0]
    all_idx = all_idx[all_idx <= (len(day) - H - 1)]
    flags_all = _expansion_flags(day, all_idx, (K_PRIMARY,))[K_PRIMARY]

    row = {
        "slice": label,
        "n_entries": int(len(idx)),
        "n_baseline_days": int(len(all_idx)),
        "p_all_k2": _rate(flags_all),
    }
    for k in ks:
        row[f"p_comp_k{k}"] = _rate(flags[k])
        row[f"n_exp_k{k}"] = int(flags[k].sum())
    row["delta_k2"] = row[f"p_comp_k{K_PRIMARY}"] - row["p_all_k2"]
    return row, idx


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock GOLD_EXPANSION_v1 first")

    print("daily panel + atr_pctile_d...", flush=True)
    day = _daily_panel(pd.read_parquet(DEFAULT_GOLD))
    day["date"] = pd.to_datetime(day["date"], utc=True)
    disc = day["date"] <= DISCOVERY_END
    hold = day["date"] >= HOLDOUT_START

    run_dir = start_run(
        tag="gold_expansion_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_GOLD_EXPANSION_v1.md",
            "atr_pctile_max": ATR_PCTILE_MAX,
            "compress_min_days": COMPRESS_MIN_DAYS,
            "H": H,
            "K_primary": K_PRIMARY,
            "K_secondary": list(K_SECONDARY),
            "atr_win": ATR_WIN,
            "N_NULL": N_NULL,
            "no_strategy": True,
        },
        notes="GOLD_EXPANSION_v1 compression→expansion vs random days. Research only.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    print("discovery rates...", flush=True)
    disc_row, disc_idx = _eval_slice(day, disc, "discovery")
    hold_row, hold_idx = _eval_slice(day, hold, "holdout_2026")

    # year stability inside discovery
    y2024 = disc & (day["date"].dt.year == 2024)
    y2025 = disc & (day["date"].dt.year == 2025)
    r2024, _ = _eval_slice(day, y2024, "y2024")
    r2025, _ = _eval_slice(day, y2025, "y2025")

    summary = pd.DataFrame([disc_row, r2024, r2025, hold_row])
    write_frame(summary, run_dir / "artifacts" / "table_rates.csv")

    # eligible pool for null = all discovery days with atr_pctile + forward window
    eligible = np.where(disc.to_numpy() & day["atr_pctile_d"].notna())[0]
    eligible = eligible[eligible <= (len(day) - H - 1)]
    n_ev = len(disc_idx)
    print(f"  n_entries={n_ev} null pool={len(eligible)}", flush=True)

    print("null random days...", flush=True)
    null_rates = _null_rates(day, eligible, n_ev, K_PRIMARY, SEED)
    write_frame(pd.DataFrame({"p_null_k2": null_rates}), run_dir / "artifacts" / "null_rates.csv")

    p_real = float(disc_row[f"p_comp_k{K_PRIMARY}"])
    if len(null_rates) == 0 or not np.isfinite(p_real):
        emp_p = float("nan")
    else:
        emp_p = float((null_rates >= p_real).mean())

    hold_emp = None
    if len(hold_idx) >= 20:
        helig = np.where(hold.to_numpy() & day["atr_pctile_d"].notna())[0]
        helig = helig[helig <= (len(day) - H - 1)]
        hn = _null_rates(day, helig, len(hold_idx), K_PRIMARY, SEED + 1)
        p_hold = float(hold_row[f"p_comp_k{K_PRIMARY}"])
        if len(hn) and np.isfinite(p_hold):
            hold_emp = float((hn >= p_hold).mean())
            write_frame(pd.DataFrame({"p_null_k2": hn}), run_dir / "artifacts" / "null_rates_holdout.csv")

    # entries table (discovery)
    ent_rows = []
    for i in disc_idx:
        r = _fwd_range_atr(day, int(i), H)
        ent_rows.append(
            {
                "date": day["date"].iloc[int(i)],
                "atr_d": float(day["atr_d"].iloc[int(i)]),
                "atr_pctile_d": float(day["atr_pctile_d"].iloc[int(i)]),
                "range_fwd_atr": r,
                "exp_k2": bool(np.isfinite(r) and r >= K_PRIMARY),
            }
        )
    write_frame(pd.DataFrame(ent_rows), run_dir / "artifacts" / "compression_entries_discovery.csv")

    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA:
        # soft unstable flag if years disagree on delta sign
        d24 = r2024.get("delta_k2")
        d25 = r2025.get("delta_k2")
        if (
            d24 is not None
            and d25 is not None
            and np.isfinite(d24)
            and np.isfinite(d25)
            and (d24 * d25 < 0)
        ):
            verdict = "UNSTABLE"
        else:
            verdict = "CANDIDATE"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "emp_p": emp_p,
        "hold_emp_p": hold_emp,
        "p_real_k2": p_real,
        "p_all_k2": disc_row["p_all_k2"],
        "delta_k2": disc_row["delta_k2"],
        "null_mean": float(np.mean(null_rates)) if len(null_rates) else None,
        "null_p95": float(np.quantile(null_rates, 0.95)) if len(null_rates) else None,
        "n_entries": n_ev,
        "y2024": r2024,
        "y2025": r2025,
        "holdout": hold_row,
    }
    (run_dir / "artifacts" / "expansion_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} hold_emp={hold_emp}",
        f"p_comp_k2={p_real} p_all_k2={disc_row['p_all_k2']} delta={disc_row['delta_k2']}",
        f"n_entries={n_ev} secondary k1.5={disc_row.get('p_comp_k1.5')} k3={disc_row.get('p_comp_k3.0')}",
        f"y2024 delta={r2024.get('delta_k2')} y2025 delta={r2025.get('delta_k2')}",
        "GOLD_EXPANSION_v1 locked. No strategy / challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "hold_emp_p": hold_emp,
            "p_comp_k2": p_real,
            "p_all_k2": disc_row["p_all_k2"],
            "n_entries": n_ev,
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("GOLD EXPANSION V1", lines)
    print("\n".join(lines), flush=True)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
