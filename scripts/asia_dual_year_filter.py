"""VALID Asia-trend filter scan with DUAL-YEAR gate (2024 AND 2025).

Eligible only if mean_r_net > 0 at target spread in BOTH years (and pooled).
TEST sealed. Pre-registered filter grid (same family as asia_trend_filter_v1).
"""

from __future__ import annotations

import json
from itertools import product

import numpy as np
import pandas as pd

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.labels.barrier import _scan_barriers
from tpie.logging_util import log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

SIDE = "trend"
SL = 1.0
TP = 2.0
DEFAULT_SPREAD = 0.10
MIN_N_YEAR = 80  # per-year minimum
MIN_N_POOL = 200


def _asia_mask(df: pd.DataFrame) -> pd.Series:
    if "session_asia" in df.columns:
        return df["session_asia"].fillna(0) >= 0.5
    hours = pd.to_datetime(df["datetime"], utc=True).dt.hour
    return hours.isin([0, 1, 2, 3, 4, 5, 6])


def _stats(r: pd.Series, r_net: pd.Series) -> dict:
    r = r.dropna()
    if r.empty:
        return {"n": 0, "winrate": None, "mean_r": None, "mean_r_net": None, "profit_factor_r": None}
    r_net = r_net.loc[r.index]
    gw = float(r_net[r_net > 0].sum()) if (r_net > 0).any() else 0.0
    gl = float((-r_net[r_net <= 0]).sum()) if (r_net <= 0).any() else 0.0
    pf = (gw / gl) if gl > 0 else None
    return {
        "n": int(len(r)),
        "winrate": float((r > 0).mean()),
        "mean_r": float(r.mean()),
        "mean_r_net": float(r_net.mean()),
        "profit_factor_r": pf,
    }


def main() -> None:
    import argparse

    p = argparse.ArgumentParser(description="Asia-trend dual-year filter scan (VALID only)")
    p.add_argument("--spread", type=float, default=DEFAULT_SPREAD, help="round-trip spread price")
    p.add_argument("--tag", default=None, help="experiment tag")
    args = p.parse_args()
    spread = float(args.spread)
    tag = args.tag or f"asia_dual_year_s{str(spread).replace('.', 'p')}"

    cfg = load_config()
    df = pd.read_parquet(DEFAULT_GOLD)
    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    dt = pd.to_datetime(valid["datetime"], utc=True)
    y2024 = dt.dt.year == 2024
    y2025 = dt.dt.year == 2025

    close = valid["close"].to_numpy(float)
    high = valid["high"].to_numpy(float)
    low = valid["low"].to_numpy(float)
    atr = valid["atr"].to_numpy(float)
    ad = valid["approach_dir"].to_numpy(float)
    max_hold = int((cfg.get("barrier") or {}).get("max_hold_bars", 16))

    _, _, r_all = _scan_barriers(
        close, high, low, atr, ad, sl_m=SL, tp_m=TP, max_hold=max_hold, side_mode=SIDE
    )
    r_s = pd.Series(r_all)
    cost = spread / (SL * valid["atr"].replace(0, np.nan))
    r_net_all = r_s - cost

    asia = _asia_mask(valid) & r_s.notna() & (valid["approach_dir"] != 0)
    approach_bars = int(cfg.get("label", {}).get("approach_bars", 12))
    approach_atr = (valid["close"] - valid["close"].shift(approach_bars)).abs() / valid["atr"]
    hour = valid["hour"] if "hour" in valid.columns else dt.dt.hour

    adx_cuts = [None, 20, 25, 30]
    atr_pct_max = [None, 0.50, 0.35, 0.25]
    atr_pct_min = [None, 0.50, 0.65]
    hour_sets = [None, [0, 1, 2], [3, 4, 5, 6], [1, 2, 3, 4]]
    approach_min = [None, 0.5, 1.0]

    run_dir = start_run(
        tag=tag,
        cfg={
            "side": SIDE,
            "sl": SL,
            "tp": TP,
            "spread": spread,
            "min_n_year": MIN_N_YEAR,
            "min_n_pool": MIN_N_POOL,
            "gate": "mean_r_net>0 in 2024 AND 2025 AND pool",
        },
        notes=f"Dual-year gate Asia-trend @ spread={spread}; TEST locked.",
        status="EXPLORATORY",
    )

    rows = []
    for adx_c, atr_hi, atr_lo, hours, ap_min in product(
        adx_cuts, atr_pct_max, atr_pct_min, hour_sets, approach_min
    ):
        if atr_hi is not None and atr_lo is not None and atr_lo >= atr_hi:
            continue
        m = asia.copy()
        parts = ["asia", "trend"]
        if adx_c is not None:
            m &= valid["adx"] >= adx_c
            parts.append(f"adx>={adx_c}")
        if atr_hi is not None:
            m &= valid["atr_pctile"] <= atr_hi
            parts.append(f"atr<={atr_hi}")
        if atr_lo is not None:
            m &= valid["atr_pctile"] >= atr_lo
            parts.append(f"atr>={atr_lo}")
        if hours is not None:
            m &= hour.astype(int).isin(hours)
            parts.append("h" + "".join(str(x) for x in hours))
        if ap_min is not None:
            m &= approach_atr >= ap_min
            parts.append(f"ap>={ap_min}")

        s24 = _stats(r_s[m & y2024], r_net_all[m & y2024])
        s25 = _stats(r_s[m & y2025], r_net_all[m & y2025])
        sp = _stats(r_s[m], r_net_all[m])

        if sp["n"] < MIN_N_POOL:
            continue
        if s24["n"] < MIN_N_YEAR or s25["n"] < MIN_N_YEAR:
            continue

        dual_ok = (
            s24["mean_r_net"] is not None
            and s25["mean_r_net"] is not None
            and s24["mean_r_net"] > 0
            and s25["mean_r_net"] > 0
            and sp["mean_r_net"] is not None
            and sp["mean_r_net"] > 0
        )
        worst = min(s24["mean_r_net"], s25["mean_r_net"])
        rows.append(
            {
                "filter": "+".join(parts),
                "adx_ge": adx_c,
                "atr_pctile_le": atr_hi,
                "atr_pctile_ge": atr_lo,
                "hours": None if hours is None else ",".join(map(str, hours)),
                "approach_atr_ge": ap_min,
                "spread": spread,
                "n_pool": sp["n"],
                "wr_pool": sp["winrate"],
                "mean_r_net_pool": sp["mean_r_net"],
                "pf_pool": sp["profit_factor_r"],
                "n_2024": s24["n"],
                "mean_r_net_2024": s24["mean_r_net"],
                "wr_2024": s24["winrate"],
                "n_2025": s25["n"],
                "mean_r_net_2025": s25["mean_r_net"],
                "wr_2025": s25["winrate"],
                "worst_year_mean_r_net": worst,
                "eligible_dual_year": bool(dual_ok),
            }
        )

    results = pd.DataFrame(rows)
    write_frame(results, run_dir / "artifacts" / "dual_year_results.csv")

    elig = (
        results[results["eligible_dual_year"]].sort_values(
            "worst_year_mean_r_net", ascending=False
        )
        if not results.empty
        else results
    )
    least_bad = results.sort_values("worst_year_mean_r_net", ascending=False).head(10)

    decision = {
        "spread": spread,
        "eligible_dual_year": int(len(elig)),
        "best": elig.iloc[0].to_dict() if not elig.empty else None,
        "top5": elig.head(5).to_dict(orient="records") if not elig.empty else [],
        "least_bad_by_worst_year": least_bad.to_dict(orient="records"),
        "gate": "mean_r_net>0 in 2024 AND 2025 AND pool; rank by worst-year mean_r_net",
    }
    (run_dir / "artifacts" / "dual_year_decision.json").write_text(
        json.dumps(decision, indent=2, default=str), encoding="utf-8"
    )
    write_metrics(
        {
            "status": "EXPLORATORY",
            "expectancy_eligible": decision["eligible_dual_year"],
            "best_mean_r_net": (decision.get("best") or {}).get("worst_year_mean_r_net"),
            "gate": "PASS" if decision["eligible_dual_year"] else "FAIL",
            "spread": spread,
        },
        run_dir,
    )
    lines = [
        f"spread={spread} scanned_rows={len(results)} eligible_dual_year={decision['eligible_dual_year']}",
        f"best={decision.get('best')}",
        f"gate={decision['gate']}",
    ]
    finalize_run(lines, run_dir)
    log_block("ASIA DUAL-YEAR FILTER", lines)

    print(f"=== ELIGIBLE @ spread={spread} (2024 AND 2025 AND pool > 0) ===")
    if elig.empty:
        print("(none)")
    else:
        cols = [
            "filter",
            "n_pool",
            "mean_r_net_pool",
            "mean_r_net_2024",
            "mean_r_net_2025",
            "worst_year_mean_r_net",
            "wr_pool",
            "pf_pool",
        ]
        print(elig[cols].head(15).to_string(index=False))

    print("\n=== LEAST-BAD by worst-year ===")
    cols2 = [
        "filter",
        "n_pool",
        "mean_r_net_pool",
        "mean_r_net_2024",
        "mean_r_net_2025",
        "worst_year_mean_r_net",
        "eligible_dual_year",
    ]
    print(least_bad[cols2].to_string(index=False))


if __name__ == "__main__":
    main()
