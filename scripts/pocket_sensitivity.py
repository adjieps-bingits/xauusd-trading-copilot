"""VALID cost / R:R sensitivity on best gross pockets (TEST locked).

Uses pre-registered pockets from expectancy_map_v1 gross winners.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.labels.barrier import _scan_barriers
from tpie.logging_util import log, log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, PROJECT_ROOT, write_frame
from tpie.utils import load_config

# Locked from expectancy_map_v1: highest mean_r (gross) pockets
POCKETS = [
    {"side": "trend", "stratum": "session_asia", "type": "session", "col": "session_asia"},
    {"side": "trend", "stratum": "atr_pctile_low", "type": "threshold_lt", "col": "atr_pctile", "value": 0.25},
    {"side": "trend", "stratum": "hour_london_open", "type": "hour_in", "hours": [7, 8, 9]},
    {"side": "fade", "stratum": "session_london", "type": "session", "col": "session_london"},
]

RR_GRID = [
    {"sl_atr": 1.0, "tp_atr": 1.5},
    {"sl_atr": 1.0, "tp_atr": 2.0},
    {"sl_atr": 0.75, "tp_atr": 1.5},
    {"sl_atr": 0.75, "tp_atr": 2.0},
    {"sl_atr": 1.0, "tp_atr": 2.5},
]

SPREADS = [0.0, 0.10, 0.20, 0.30]


def _mask(df: pd.DataFrame, spec: dict) -> pd.Series:
    t = spec["type"]
    if t == "session":
        return df[spec["col"]].fillna(0) >= 0.5
    if t == "threshold_lt":
        return df[spec["col"]] < float(spec["value"])
    if t == "hour_in":
        if "hour" in df.columns:
            return df["hour"].astype(int).isin(set(spec["hours"]))
        return pd.to_datetime(df["datetime"], utc=True).dt.hour.isin(set(spec["hours"]))
    raise ValueError(t)


def run_pocket_sensitivity(tag: str = "pocket_sensitivity_v1") -> Path:
    cfg = load_config()
    df = pd.read_parquet(DEFAULT_GOLD)
    if "approach_dir" not in df.columns:
        raise SystemExit("gold missing approach_dir — run expectancy-map or label first")
    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    close = valid["close"].to_numpy(float)
    high = valid["high"].to_numpy(float)
    low = valid["low"].to_numpy(float)
    atr = valid["atr"].to_numpy(float)
    ad = valid["approach_dir"].to_numpy(float)
    max_hold = int((cfg.get("barrier") or {}).get("max_hold_bars", 16))

    run_dir = start_run(
        tag=tag,
        cfg={"pockets": POCKETS, "rr_grid": RR_GRID, "spreads": SPREADS},
        notes="Cost/RR sensitivity on gross-best VALID pockets; TEST locked.",
        status="EXPLORATORY",
    )

    rows = []
    for pocket in POCKETS:
        m = _mask(valid, pocket) & np.isfinite(ad) & (ad != 0)
        idx = np.where(m.to_numpy())[0]
        for rr in RR_GRID:
            y, hit, r = _scan_barriers(
                close,
                high,
                low,
                atr,
                ad,
                sl_m=float(rr["sl_atr"]),
                tp_m=float(rr["tp_atr"]),
                max_hold=max_hold,
                side_mode=pocket["side"],
            )
            r_s = pd.Series(r)
            r_p = r_s.iloc[idx].dropna()
            if r_p.empty:
                continue
            atr_p = valid["atr"].iloc[r_p.index]
            for sp in SPREADS:
                cost = sp / (float(rr["sl_atr"]) * atr_p.replace(0, np.nan))
                r_net = r_p - cost.loc[r_p.index]
                wins = r_p > 0
                gw = float(r_net[r_net > 0].sum()) if (r_net > 0).any() else 0.0
                gl = float((-r_net[r_net <= 0]).sum()) if (r_net <= 0).any() else 0.0
                pf = (gw / gl) if gl > 0 else None
                rows.append(
                    {
                        "side": pocket["side"],
                        "stratum": pocket["stratum"],
                        "sl_atr": rr["sl_atr"],
                        "tp_atr": rr["tp_atr"],
                        "spread": sp,
                        "n": int(len(r_p)),
                        "winrate": float(wins.mean()),
                        "mean_r": float(r_p.mean()),
                        "mean_r_net": float(r_net.mean()),
                        "profit_factor_r": pf,
                        "eligible": bool(len(r_p) >= 200 and r_net.mean() > 0),
                    }
                )

    results = pd.DataFrame(rows)
    write_frame(results, run_dir / "artifacts" / "pocket_sensitivity.csv")
    elig = results[results["eligible"]].sort_values("mean_r_net", ascending=False)
    # breakeven spread per pocket@default RR
    be_rows = []
    for pocket in POCKETS:
        sub = results[
            (results["side"] == pocket["side"])
            & (results["stratum"] == pocket["stratum"])
            & (results["sl_atr"] == 1.0)
            & (results["tp_atr"] == 1.5)
        ].sort_values("spread")
        be = None
        for _, row in sub.iterrows():
            if row["mean_r_net"] > 0:
                be = row["spread"]
        # max spread with mean_r_net>0
        pos = sub[sub["mean_r_net"] > 0]
        be = float(pos["spread"].max()) if not pos.empty else None
        be_rows.append(
            {
                "side": pocket["side"],
                "stratum": pocket["stratum"],
                "max_spread_still_positive": be,
                "mean_r_at_spread0": float(sub.loc[sub["spread"] == 0, "mean_r_net"].iloc[0])
                if (sub["spread"] == 0).any()
                else None,
            }
        )
    be_df = pd.DataFrame(be_rows)
    write_frame(be_df, run_dir / "artifacts" / "breakeven_spread.csv")

    decision = {
        "eligible_count": int(len(elig)),
        "best": elig.iloc[0].to_dict() if not elig.empty else None,
        "breakeven": be_rows,
        "note": "Eligible = n>=200 and mean_r_net>0 after listed spread",
    }
    (run_dir / "artifacts" / "sensitivity_decision.json").write_text(
        json.dumps(decision, indent=2, default=str), encoding="utf-8"
    )
    write_metrics(
        {
            "status": "EXPLORATORY",
            "expectancy_eligible": decision["eligible_count"],
            "best_mean_r_net": (decision.get("best") or {}).get("mean_r_net"),
        },
        run_dir,
    )
    lines = [
        f"eligible={decision['eligible_count']}",
        f"best={decision.get('best')}",
        f"breakeven={be_rows}",
    ]
    finalize_run(lines, run_dir)
    log_block("POCKET SENSITIVITY", lines)
    print(results.sort_values("mean_r_net", ascending=False).head(25).to_string(index=False))
    print("\n--- breakeven ---")
    print(be_df.to_string(index=False))
    return run_dir


if __name__ == "__main__":
    run_pocket_sensitivity()
