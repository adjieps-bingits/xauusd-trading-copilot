"""VALID scarce-filter scan inside trend + Asia (spread 0.30 target).

Pre-registered filters only. TEST sealed.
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
SPREAD = 0.30
SPREADS_CHECK = [0.10, 0.20, 0.30]
MIN_N = 150  # scarcer than full asia; still enough for signal


def _asia_mask(df: pd.DataFrame) -> pd.Series:
    if "session_asia" in df.columns:
        return df["session_asia"].fillna(0) >= 0.5
    hours = pd.to_datetime(df["datetime"], utc=True).dt.hour
    return hours.isin([0, 1, 2, 3, 4, 5, 6])


def _summarize(r: pd.Series, r_net: pd.Series) -> dict:
    r = r.dropna()
    r_net = r_net.loc[r.index]
    if r.empty:
        return {"n": 0}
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
    cfg = load_config()
    df = pd.read_parquet(DEFAULT_GOLD)
    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    close = valid["close"].to_numpy(float)
    high = valid["high"].to_numpy(float)
    low = valid["low"].to_numpy(float)
    atr = valid["atr"].to_numpy(float)
    ad = valid["approach_dir"].to_numpy(float)
    max_hold = int((cfg.get("barrier") or {}).get("max_hold_bars", 16))

    y, hit, r_all = _scan_barriers(
        close, high, low, atr, ad, sl_m=SL, tp_m=TP, max_hold=max_hold, side_mode=SIDE
    )
    r_s = pd.Series(r_all)
    asia = _asia_mask(valid) & r_s.notna() & (valid["approach_dir"] != 0)

    # Pre-registered filter grid
    adx_cuts = [None, 20, 25, 30]
    atr_pct_max = [None, 0.50, 0.35, 0.25]  # low vol
    atr_pct_min = [None, 0.50, 0.65]  # high vol
    hour_sets = [
        None,
        [0, 1, 2],
        [3, 4, 5, 6],
        [1, 2, 3, 4],
    ]
    approach_min = [None, 0.5, 1.0]  # |approach move| / atr if columns allow

    # approach strength proxy: abs close change over approach_bars from config
    approach_bars = int(cfg.get("label", {}).get("approach_bars", 12))
    approach_atr = (valid["close"] - valid["close"].shift(approach_bars)).abs() / valid["atr"]

    run_dir = start_run(
        tag="asia_trend_filter_v1",
        cfg={
            "side": SIDE,
            "sl": SL,
            "tp": TP,
            "target_spread": SPREAD,
            "min_n": MIN_N,
        },
        notes="Scarce filters inside trend+Asia; hunt mean_r_net>0 at spread 0.30 VALID.",
        status="EXPLORATORY",
    )

    rows = []
    for adx_c, atr_hi, atr_lo, hours, ap_min in product(
        adx_cuts, atr_pct_max, atr_pct_min, hour_sets, approach_min
    ):
        # skip contradictory atr hi+lo both set tightly
        if atr_hi is not None and atr_lo is not None and atr_lo >= atr_hi:
            continue
        m = asia.copy()
        name_parts = ["asia", "trend"]
        if adx_c is not None:
            m &= valid["adx"] >= adx_c
            name_parts.append(f"adx>={adx_c}")
        if atr_hi is not None:
            m &= valid["atr_pctile"] <= atr_hi
            name_parts.append(f"atr<={atr_hi}")
        if atr_lo is not None:
            m &= valid["atr_pctile"] >= atr_lo
            name_parts.append(f"atr>={atr_lo}")
        if hours is not None:
            h = valid["hour"] if "hour" in valid.columns else pd.to_datetime(valid["datetime"], utc=True).dt.hour
            m &= h.astype(int).isin(hours)
            name_parts.append("h" + "".join(str(x) for x in hours))
        if ap_min is not None:
            m &= approach_atr >= ap_min
            name_parts.append(f"ap>={ap_min}")

        idx = np.where(m.to_numpy())[0]
        r_p = r_s.iloc[idx].dropna()
        if len(r_p) < MIN_N:
            continue
        atr_p = valid["atr"].iloc[r_p.index]
        for sp in SPREADS_CHECK:
            cost = sp / (SL * atr_p.replace(0, np.nan))
            r_net = r_p - cost.loc[r_p.index]
            stats = _summarize(r_p, r_net)
            rows.append(
                {
                    "filter": "+".join(name_parts),
                    "adx_ge": adx_c,
                    "atr_pctile_le": atr_hi,
                    "atr_pctile_ge": atr_lo,
                    "hours": None if hours is None else ",".join(map(str, hours)),
                    "approach_atr_ge": ap_min,
                    "spread": sp,
                    **stats,
                    "eligible": bool(stats["n"] >= MIN_N and stats["mean_r_net"] > 0),
                }
            )

    results = pd.DataFrame(rows)
    write_frame(results, run_dir / "artifacts" / "asia_filter_results.csv")

    at30 = results[results["spread"] == SPREAD]
    elig30 = at30[at30["eligible"]].sort_values("mean_r_net", ascending=False)
    elig10 = results[(results["spread"] == 0.10) & results["eligible"]].sort_values(
        "mean_r_net", ascending=False
    )

    # baseline asia-only at 0.30
    base = at30[at30["filter"] == "asia+trend"]
    decision = {
        "target_spread": SPREAD,
        "eligible_at_0_30": int(len(elig30)),
        "best_at_0_30": elig30.iloc[0].to_dict() if not elig30.empty else None,
        "top5_at_0_30": elig30.head(5).to_dict(orient="records"),
        "best_at_0_10": elig10.iloc[0].to_dict() if not elig10.empty else None,
        "baseline_asia_trend_0_30": base.iloc[0].to_dict() if not base.empty else None,
        "least_bad_0_30": at30.sort_values("mean_r_net", ascending=False).head(5).to_dict(
            orient="records"
        ),
    }
    (run_dir / "artifacts" / "asia_filter_decision.json").write_text(
        json.dumps(decision, indent=2, default=str), encoding="utf-8"
    )
    write_metrics(
        {
            "status": "EXPLORATORY",
            "expectancy_eligible": decision["eligible_at_0_30"],
            "best_mean_r_net": (decision.get("best_at_0_30") or {}).get("mean_r_net"),
            "bt_profit_factor": (decision.get("best_at_0_30") or {}).get("profit_factor_r"),
        },
        run_dir,
    )
    lines = [
        f"cells={len(results)} eligible@0.30={decision['eligible_at_0_30']}",
        f"best@0.30={decision.get('best_at_0_30')}",
        f"best@0.10={decision.get('best_at_0_10')}",
        f"least_bad@0.30={decision.get('least_bad_0_30')[:3]}",
    ]
    finalize_run(lines, run_dir)
    log_block("ASIA TREND FILTER", lines)
    print("=== TOP @ spread 0.30 ===")
    show = elig30 if not elig30.empty else at30.sort_values("mean_r_net", ascending=False)
    print(show.head(15).to_string(index=False))
    print("\n=== TOP @ spread 0.10 ===")
    print(elig10.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
