"""MAJOR_TURN_INTERVAL_v1 (H7) — major zigzag gaps vs random event placement.

docs/HYPOTHESIS_MAJOR_TURN_INTERVAL_v1.md
ZigZag 2% daily close; KS emp_p vs N_NULL random date placements.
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
ZIGZAG_PCT = 0.02
ALPHA = 0.01
BINS = [(1, 7), (8, 14), (15, 21), (22, 28), (29, 42), (43, 63), (64, 126), (127, 365)]
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_MAJOR_TURN_INTERVAL_v1.md"


def _daily_closes(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime")
    out["date"] = out["datetime"].dt.floor("D")
    day = (
        out.groupby("date", as_index=False)
        .agg(close=("close", "last"))
        .sort_values("date")
        .reset_index(drop=True)
    )
    return day


def _zigzag_swings(dates: np.ndarray, closes: np.ndarray, pct: float) -> pd.DataFrame:
    """Percent zigzag; returns swing rows with date, price, kind (H/L)."""
    n = len(closes)
    if n < 3:
        return pd.DataFrame(columns=["date", "price", "kind", "idx"])

    swings: list[dict] = []
    # start with direction unknown — track candidate high and low
    last_kind = None
    ext_i = 0
    ext_p = closes[0]

    for i in range(1, n):
        p = closes[i]
        if last_kind is None:
            # establish first swing when move from start >= pct
            if p >= ext_p * (1 + pct):
                # rising → first swing low at start, then seeking high
                swings.append({"date": dates[0], "price": float(closes[0]), "kind": "L", "idx": 0})
                last_kind = "L"
                ext_i, ext_p = i, p
            elif p <= ext_p * (1 - pct):
                swings.append({"date": dates[0], "price": float(closes[0]), "kind": "H", "idx": 0})
                last_kind = "H"
                ext_i, ext_p = i, p
            else:
                if p > ext_p:
                    ext_i, ext_p = i, p
                elif p < ext_p:
                    ext_i, ext_p = i, p
            continue

        if last_kind == "L":
            # seeking high; update high extreme; confirm on reverse pct
            if p >= ext_p:
                ext_i, ext_p = i, p
            elif p <= ext_p * (1 - pct):
                swings.append({"date": dates[ext_i], "price": float(ext_p), "kind": "H", "idx": int(ext_i)})
                last_kind = "H"
                ext_i, ext_p = i, p
        else:
            # last H, seeking low
            if p <= ext_p:
                ext_i, ext_p = i, p
            elif p >= ext_p * (1 + pct):
                swings.append({"date": dates[ext_i], "price": float(ext_p), "kind": "L", "idx": int(ext_i)})
                last_kind = "L"
                ext_i, ext_p = i, p

    return pd.DataFrame(swings)


def _gaps_days(swings: pd.DataFrame) -> np.ndarray:
    if len(swings) < 2:
        return np.array([], dtype=float)
    d = pd.to_datetime(swings["date"], utc=True).sort_values()
    gaps = d.diff().dt.days.dropna().to_numpy(float)
    return gaps[gaps > 0]


def _gaps_ll_hh(swings: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    lo = swings[swings["kind"] == "L"].sort_values("date")
    hi = swings[swings["kind"] == "H"].sort_values("date")
    return _gaps_days(lo), _gaps_days(hi)


def _bin_counts(gaps: np.ndarray) -> dict:
    out = {}
    for a, b in BINS:
        out[f"{a}_{b}"] = int(((gaps >= a) & (gaps <= b)).sum())
    return out


def _ks_emp(real_gaps: np.ndarray, calendar: np.ndarray, n_events: int, seed: int) -> tuple[float, float, pd.DataFrame]:
    """KS of real gaps vs null gaps from random event dates on calendar."""
    if len(real_gaps) < 5 or n_events < 3:
        return np.nan, np.nan, pd.DataFrame()
    rng = np.random.default_rng(seed)
    # real KS vs pooled exponential? Primary: compare to each null sample via KS(real, null_gaps)
    # Aggregate: mean KS or KS vs average null CDF — use emp_p = fraction null where KS(real,null) ...
    # Better: D_real = KS distance of real gaps to Exp(mean=real mean) as descriptive;
    # Primary per hyp: place n_events random dates, compute gaps, KS two-sample real vs null.
    # emp_p = fraction of nulls with two-sample KS stat >= real's median? 
    # Spec: emp_p = fraction of nulls with KS(real_gaps, null_gaps) — that's always comparing;
    # Use: statistic S = variance/mean of gaps (overdispersion) OR
    # KS distance of real ECDF to the mean null ECDF.
    #
    # Implement: for each null, two-sample KS(real, null_gaps). 
    # Under true randomness, real should look like a typical null.
    # Reference: pick one "canonical" — distance of real gap CDF to Exp fitted to real,
    # and compare that D to D from null gap samples vs their own Exp — messy.
    #
    # Cleaner primary matching hyp text:
    # S_real = KS one-sample vs Exponential(scale=mean(real_gaps))
    # For each null: S_null = KS(null_gaps, Exp(scale=mean(null_gaps)))
    # emp_p = fraction S_null >= S_real  (is real more non-exponential than nulls?)
    # Hyp said: vs randomly placed events — so two-sample vibe:
    # S_real = energy distance or KS between real gaps and a pooled null reference.
    #
    # Final: 
    # For each null k: gaps_k from random dates
    # KS_k = ks_2samp(real_gaps, gaps_k).statistic
    # Under H0 real ~ same as random, KS_k should be typical.
    # But KS(real, null_k) is always comparing real to one random — distribution of KS under H0
    # can be estimated by KS(null_i, null_j).
    # emp_p = fraction of pairs? Too heavy.
    #
    # Use hyp's intent: destroy interval structure by random placement.
    # Statistic: chi2 of bin counts vs expected from null mean.
    # D = sum (C_b - mean_null_b)^2 / (var_null_b + 1)
    # emp_p = fraction of null replicates whose D_self (leave-one-out) ... 
    # Simplest valid: 
    # D_real = chi2 of real bin counts against average null proportions * N_gaps
    # For each null: D_null = chi2 of that null's counts vs same average (or vs grand mean excluding self)
    # emp_p = (# null D >= D_real) / N_NULL

    real_bins = _bin_counts(real_gaps)
    null_bin_rows = []
    ks_rows = []
    for _ in range(N_NULL):
        pick = np.sort(rng.choice(calendar, size=n_events, replace=False))
        # gaps from sorted dates
        g = np.diff(pick).astype("timedelta64[D]").astype(float)
        g = g[g > 0]
        null_bin_rows.append(_bin_counts(g))
        if len(g) >= 2:
            ks = stats.ks_2samp(real_gaps, g, alternative="two-sided").statistic
        else:
            ks = np.nan
        ks_rows.append({"ks_2samp": ks})

    null_bins = pd.DataFrame(null_bin_rows)
    keys = list(real_bins.keys())
    E = null_bins[keys].mean().to_numpy(float)
    V = null_bins[keys].var().to_numpy(float)
    C = np.array([real_bins[k] for k in keys], dtype=float)
    D_real = float(np.sum((C - E) ** 2 / np.maximum(V, 1.0)))

    D_nulls = []
    for i in range(len(null_bins)):
        Ci = null_bins.iloc[i][keys].to_numpy(float)
        D_nulls.append(float(np.sum((Ci - E) ** 2 / np.maximum(V, 1.0))))
    D_nulls = np.asarray(D_nulls)
    emp_p = float((D_nulls >= D_real).mean()) if len(D_nulls) else np.nan

    # also median two-sample KS
    ks_df = pd.DataFrame(ks_rows)
    return D_real, emp_p, pd.concat([null_bins, ks_df], axis=1)


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock H7 first")

    print("daily closes + zigzag...", flush=True)
    day = _daily_closes(pd.read_parquet(DEFAULT_GOLD))
    dates = day["date"].to_numpy()
    closes = day["close"].to_numpy(float)
    swings_all = _zigzag_swings(dates, closes, ZIGZAG_PCT)
    if swings_all.empty:
        raise SystemExit("No swings found")

    swings_all["date"] = pd.to_datetime(swings_all["date"], utc=True)
    disc_sw = swings_all[swings_all["date"] <= DISCOVERY_END].copy()
    hold_sw = swings_all[swings_all["date"] >= HOLDOUT_START].copy()
    print(f"  swings_all={len(swings_all)} disc={len(disc_sw)} hold={len(hold_sw)}", flush=True)

    run_dir = start_run(
        tag="major_turn_interval_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_MAJOR_TURN_INTERVAL_v1.md",
            "zigzag_pct": ZIGZAG_PCT,
            "N_NULL": N_NULL,
            "bins": BINS,
            "primary": "chi2_bin_distance_vs_random_event_dates",
            "no_strategy": True,
        },
        notes="H7 major zigzag 2% intervals vs random event placement. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    write_frame(disc_sw, run_dir / "artifacts" / "swings_discovery.csv")
    write_frame(hold_sw, run_dir / "artifacts" / "swings_holdout.csv")

    gaps = _gaps_days(disc_sw)
    gap_ll, gap_hh = _gaps_ll_hh(disc_sw)
    cal = day.loc[day["date"] <= DISCOVERY_END.floor("D"), "date"].to_numpy()

    print("null random event placements...", flush=True)
    D_real, emp_p, null_df = _ks_emp(gaps, cal, len(disc_sw), SEED)
    write_frame(null_df, run_dir / "artifacts" / "null_bin_counts.csv")

    bin_real = _bin_counts(gaps)
    bin_tbl = pd.DataFrame(
        [{"bin": k, "count": v, "share": v / max(len(gaps), 1)} for k, v in bin_real.items()]
    )
    # null exceedance per bin
    for k in bin_real:
        if k in null_df.columns:
            thr = float(null_df[k].quantile(0.975))
            bin_tbl.loc[bin_tbl["bin"] == k, "null_p975"] = thr
            bin_tbl.loc[bin_tbl["bin"] == k, "exceeds_null_p975"] = bin_real[k] > thr
    write_frame(bin_tbl, run_dir / "artifacts" / "table_gap_bins.csv")

    hold_emp = None
    if len(hold_sw) >= 30:
        hg = _gaps_days(hold_sw)
        hcal = day.loc[day["date"] >= HOLDOUT_START.floor("D"), "date"].to_numpy()
        if len(hcal) > len(hold_sw) and len(hg) >= 5:
            _, hold_emp, hold_null = _ks_emp(hg, hcal, len(hold_sw), SEED + 1)
            write_frame(hold_null, run_dir / "artifacts" / "null_bin_counts_holdout.csv")

    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA:
        if hold_emp is not None and hold_emp >= ALPHA:
            verdict = "UNSTABLE"
        else:
            verdict = "CANDIDATE"
    else:
        verdict = "NULL"

    summary = {
        "n_swings_disc": int(len(disc_sw)),
        "n_gaps": int(len(gaps)),
        "mean_gap": float(np.mean(gaps)) if len(gaps) else None,
        "median_gap": float(np.median(gaps)) if len(gaps) else None,
        "p90_gap": float(np.quantile(gaps, 0.9)) if len(gaps) else None,
        "mean_gap_LL": float(np.mean(gap_ll)) if len(gap_ll) else None,
        "mean_gap_HH": float(np.mean(gap_hh)) if len(gap_hh) else None,
        "D_real": D_real,
        "emp_p": emp_p,
        "hold_emp_p": hold_emp,
        "zigzag_pct": ZIGZAG_PCT,
    }
    answers = {
        "verdict": verdict,
        "summary": summary,
        "bin_counts": bin_real,
        "note": "2% zigzag locked. Random date null. No strategy.",
    }
    (run_dir / "artifacts" / "major_turn_diagnosis.json").write_text(
        json.dumps(answers, indent=2, default=str), encoding="utf-8"
    )
    write_frame(pd.DataFrame([summary]), run_dir / "artifacts" / "table_gap_summary.csv")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "n_swings": len(disc_sw),
            "mean_gap": summary["mean_gap"],
            "median_gap": summary["median_gap"],
            "hold_emp_p": hold_emp,
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict} emp_p={emp_p} D_real={D_real}",
        f"swings_disc={len(disc_sw)} gaps={len(gaps)} mean={summary['mean_gap']} "
        f"med={summary['median_gap']} p90={summary['p90_gap']}",
        f"LL_mean={summary['mean_gap_LL']} HH_mean={summary['mean_gap_HH']} hold_emp={hold_emp}",
        f"bins={bin_real}",
        "H7 2% zigzag locked. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("MAJOR TURN INTERVAL H7", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
