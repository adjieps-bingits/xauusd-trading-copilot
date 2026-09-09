"""VALID-only expectancy map: find regimes with positive mean R BEFORE ML.

Null ranking/barrier-ML closed one door. This opens the next: hunt structural
pockets (session/vol/ADX/hour × fade|trend) with pre-registered strata.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.labels import add_barrier_labels, add_reversal_labels
from tpie.logging_util import log, log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, DEFAULT_SILVER, PROJECT_ROOT, write_frame
from tpie.utils import load_config

DEFAULT_MAP = PROJECT_ROOT / "config" / "expectancy_map.yaml"


def load_expectancy_config(path: str | Path | None = None) -> dict:
    with open(path or DEFAULT_MAP, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _mask_stratum(df: pd.DataFrame, spec: dict) -> pd.Series:
    t = spec["type"]
    if t == "all":
        return pd.Series(True, index=df.index)
    if t == "session":
        return df[spec["col"]].fillna(0) >= 0.5
    if t == "threshold_ge":
        return df[spec["col"]] >= float(spec["value"])
    if t == "threshold_lt":
        return df[spec["col"]] < float(spec["value"])
    if t == "hour_in":
        hours = set(int(h) for h in spec["hours"])
        if "hour" in df.columns:
            return df["hour"].astype(int).isin(hours)
        dt = pd.to_datetime(df["datetime"], utc=True)
        return dt.dt.hour.isin(hours)
    raise ValueError(f"unknown stratum type {t}")


def _summarize_r(r: pd.Series, r_net: pd.Series) -> dict[str, Any]:
    r = r.dropna()
    r_net = r_net.loc[r.index]
    if r.empty:
        return {"n": 0}
    wins = r > 0
    gross_win = float(r_net[r_net > 0].sum()) if (r_net > 0).any() else 0.0
    gross_loss = float((-r_net[r_net <= 0]).sum()) if (r_net <= 0).any() else 0.0
    pf = (gross_win / gross_loss) if gross_loss > 0 else (float("inf") if gross_win > 0 else 0.0)
    return {
        "n": int(len(r)),
        "winrate": float(wins.mean()),
        "mean_r": float(r.mean()),
        "mean_r_net": float(r_net.mean()),
        "median_r_net": float(r_net.median()),
        "profit_factor_r": float(pf) if np.isfinite(pf) else None,
        "sum_r_net": float(r_net.sum()),
    }


def run_expectancy_map(
    cfg: dict,
    map_cfg: dict | None = None,
    *,
    tag: str = "expectancy_map",
    relabel: bool = True,
) -> tuple[pd.DataFrame, dict, Path]:
    map_cfg = map_cfg or load_expectancy_config()
    if map_cfg.get("selection", {}).get("use_test", False):
        raise ValueError("TEST must stay sealed")
    if map_cfg.get("selection", {}).get("split", "valid") != "valid":
        raise ValueError("expectancy map is VALID-only")

    # Ensure barrier fade+trend columns exist
    if relabel:
        silver = pd.read_parquet(DEFAULT_SILVER)
        drop = [
            c
            for c in silver.columns
            if c.startswith("y_")
            or c.startswith("barrier_")
            or c
            in {
                "approach_dir",
                "fwd_max_up_atr",
                "fwd_max_down_atr",
                "first_hit_dir",
                "label_ambiguous",
            }
        ]
        base = silver.drop(columns=drop, errors="ignore")
        bcfg = {
            **(cfg.get("barrier") or {}),
            "enabled": True,
            "compute_both": True,
            "side_mode": "fade",
            "sl_atr": float(map_cfg.get("sl_atr", 1.0)),
            "tp_atr": float(map_cfg.get("tp_atr", 1.5)),
        }
        cfg2 = {**cfg, "barrier": bcfg}
        labeled = add_reversal_labels(base, cfg2)
        labeled = add_barrier_labels(labeled, cfg2)
        write_frame(labeled, DEFAULT_GOLD)
        df = labeled
    else:
        df = pd.read_parquet(DEFAULT_GOLD)

    splits = chronological_split(df, cfg)
    valid = splits["valid"].copy()
    spread = float(map_cfg.get("spread_price", cfg.get("backtest", {}).get("spread_price", 0.30)))
    sl_m = float(map_cfg.get("sl_atr", 1.0))

    run_dir = start_run(
        tag=tag,
        cfg={**cfg, "expectancy_map": map_cfg},
        notes="VALID expectancy map fade|trend × strata; no ML; TEST locked.",
        status="EXPLORATORY",
    )

    rows = []
    for side in map_cfg.get("sides", ["fade", "trend"]):
        r_col = f"barrier_{side}_r"
        if r_col not in valid.columns:
            log(f"missing {r_col} — skip side={side}")
            continue
        # Cost in R: round-trip spread / (sl distance)
        atr = valid["atr"].replace(0, np.nan)
        cost_r = spread / (sl_m * atr)
        r = valid[r_col]
        r_net = r - cost_r

        for spec in map_cfg.get("strata", []):
            m = _mask_stratum(valid, spec) & r.notna()
            stats = _summarize_r(r[m], r_net[m])
            rows.append(
                {
                    "side": side,
                    "stratum": spec["name"],
                    "split": "valid",
                    "test_touched": False,
                    **stats,
                }
            )

    results = pd.DataFrame(rows)
    sel = map_cfg["selection"]
    min_n = int(sel.get("min_n", 200))
    min_mean = float(sel.get("min_mean_r", 0.0))
    if not results.empty:
        results["eligible"] = (results["n"] >= min_n) & (results["mean_r_net"] > min_mean)
        rank_by = str(sel.get("rank_by", "mean_r_net"))
        elig = results[results["eligible"]].sort_values(rank_by, ascending=False)
    else:
        elig = results

    write_frame(results, run_dir / "artifacts" / "expectancy_map.csv")
    top = elig.head(15).to_dict(orient="records") if not elig.empty else []
    decision = {
        "eligible_count": int(len(elig)) if elig is not None else 0,
        "top": top,
        "best": top[0] if top else None,
        "reason": (
            f"VALID strata with n>={min_n} and mean_r_net>{min_mean}; "
            "rank by mean_r_net. Candidates for next focused ML/policy."
        ),
    }
    (run_dir / "artifacts" / "expectancy_decision.json").write_text(
        json.dumps(decision, indent=2, default=str), encoding="utf-8"
    )

    # Side-level headline
    headline = []
    for side in map_cfg.get("sides", []):
        sub = results[(results["side"] == side) & (results["stratum"] == "all")]
        if not sub.empty:
            headline.append(
                f"{side}/all n={int(sub.iloc[0]['n'])} "
                f"mean_r_net={sub.iloc[0]['mean_r_net']:.4f} "
                f"WR={sub.iloc[0]['winrate']:.3f}"
            )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "expectancy_eligible": decision["eligible_count"],
            "best_stratum": (decision.get("best") or {}).get("stratum"),
            "best_side": (decision.get("best") or {}).get("side"),
            "best_mean_r_net": (decision.get("best") or {}).get("mean_r_net"),
        },
        run_dir,
    )
    lines = [
        *headline,
        f"eligible_strata={decision['eligible_count']}",
        f"best={decision.get('best')}",
        "TEST locked. Next: focus ML only on best eligible pocket(s).",
    ]
    finalize_run(lines, run_dir)
    log_block("EXPECTANCY MAP", lines)
    if not elig.empty:
        print(elig.head(20).to_string(index=False))
    else:
        print(results.sort_values("mean_r_net", ascending=False).head(20).to_string(index=False))
    return results, decision, run_dir
