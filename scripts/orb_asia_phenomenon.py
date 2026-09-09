"""ORB_ASIA_v1 — phenomenon discovery (pre-registered in docs/HYPOTHESIS_ORB_ASIA_v1.md).

Hypothesis locked BEFORE this code path was used for conclusions.
No strategy, no PF, no Asia locked-rule retune, no hour search.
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
N_BOOT = 2000

# Frozen in hypothesis doc
ORB_HOURS = {0}
ORB_PROBE = {1, 2, 3, 4, 5, 6}
CTRL_OR_HOURS = {8}
CTRL_PROBE = {9, 10, 11, 12, 13, 14}


def _day_metrics(
    g: pd.DataFrame,
    or_hours: set[int],
    probe_hours: set[int],
) -> dict | None:
    """One UTC day → break / follow-through metrics."""
    if "hour" in g.columns:
        hours = g["hour"].astype(int)
    else:
        hours = pd.to_datetime(g["datetime"], utc=True).dt.hour
    or_bars = g[hours.isin(or_hours)]
    probe = g[hours.isin(probe_hours)]
    if len(or_bars) < 2 or len(probe) < 2:
        return None

    or_high = float(or_bars["high"].max())
    or_low = float(or_bars["low"].min())
    atr_or = float(or_bars["atr"].mean())
    if not np.isfinite(atr_or) or atr_or <= 0 or or_high <= or_low:
        return None

    break_side = None  # "up" | "down" | None
    break_i = None
    for i, (_, row) in enumerate(probe.iterrows()):
        up = float(row["high"]) >= or_high
        dn = float(row["low"]) <= or_low
        if up and dn:
            return {
                "valid": False,
                "reason": "same_bar_both",
                "break_side": None,
                "any_break": np.nan,
                "ft_atr": np.nan,
            }
        if up:
            break_side, break_i = "up", i
            break
        if dn:
            break_side, break_i = "down", i
            break

    if break_side is None:
        return {
            "valid": True,
            "reason": "no_break",
            "break_side": None,
            "any_break": 0.0,
            "ft_atr": np.nan,
            "or_high": or_high,
            "or_low": or_low,
            "atr_or": atr_or,
        }

    rest = probe.iloc[break_i:]
    if break_side == "up":
        ft = (float(rest["high"].max()) - or_high) / atr_or
    else:
        ft = (or_low - float(rest["low"].min())) / atr_or

    return {
        "valid": True,
        "reason": "break",
        "break_side": break_side,
        "any_break": 1.0,
        "break_up": 1.0 if break_side == "up" else 0.0,
        "break_down": 1.0 if break_side == "down" else 0.0,
        "ft_atr": float(ft),
        "or_high": or_high,
        "or_low": or_low,
        "atr_or": atr_or,
    }


def _build_day_table(df: pd.DataFrame, or_h: set[int], probe_h: set[int], tag: str) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime")
    out["date"] = out["datetime"].dt.floor("D")
    if "hour" not in out.columns:
        out["hour"] = out["datetime"].dt.hour

    rows = []
    for date, g in out.groupby("date", sort=True):
        m = _day_metrics(g, or_h, probe_h)
        if m is None:
            continue
        rows.append(
            {
                "date": date,
                "year": int(pd.Timestamp(date).year),
                "tag": tag,
                **m,
            }
        )
    return pd.DataFrame(rows)


def _boot_mean_diff(a: np.ndarray, b: np.ndarray, seed: int) -> dict:
    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]
    if len(a) == 0 or len(b) == 0:
        return {"diff": None, "ci_low": None, "ci_high": None, "n_a": len(a), "n_b": len(b)}
    rng = np.random.default_rng(seed)
    diffs = np.empty(N_BOOT)
    for i in range(N_BOOT):
        diffs[i] = rng.choice(a, len(a), replace=True).mean() - rng.choice(
            b, len(b), replace=True
        ).mean()
    return {
        "diff": float(a.mean() - b.mean()),
        "ci_low": float(np.quantile(diffs, 0.025)),
        "ci_high": float(np.quantile(diffs, 0.975)),
        "n_a": int(len(a)),
        "n_b": int(len(b)),
    }


def _summarize(days: pd.DataFrame, label: str) -> dict:
    ok = days[days["valid"] == True] if "valid" in days.columns else days
    br = ok[ok["any_break"] == 1.0]
    n_up = int((br["break_side"] == "up").sum()) if len(br) else 0
    n_dn = int((br["break_side"] == "down").sum()) if len(br) else 0
    n_br = n_up + n_dn
    return {
        "label": label,
        "n_days": int(len(ok)),
        "p_any_break": float(ok["any_break"].mean()) if len(ok) else None,
        "n_break": n_br,
        "p_up_given_break": (n_up / n_br) if n_br else None,
        "p_down_given_break": (n_dn / n_br) if n_br else None,
        "mean_ft_atr": float(br["ft_atr"].mean()) if len(br) and br["ft_atr"].notna().any() else None,
        "mean_ft_up": float(br.loc[br["break_side"] == "up", "ft_atr"].mean())
        if n_up
        else None,
        "mean_ft_down": float(br.loc[br["break_side"] == "down", "ft_atr"].mean())
        if n_dn
        else None,
    }


def main() -> None:
    load_config()
    hyp_path = ROOT / "docs" / "HYPOTHESIS_ORB_ASIA_v1.md"
    if not hyp_path.exists():
        raise SystemExit("Missing docs/HYPOTHESIS_ORB_ASIA_v1.md — lock hypothesis first.")

    df = pd.read_parquet(DEFAULT_GOLD)
    print("build ORB + control day tables...", flush=True)
    orb_all = _build_day_table(df, ORB_HOURS, ORB_PROBE, "ORB")
    ctrl_all = _build_day_table(df, CTRL_OR_HOURS, CTRL_PROBE, "CTRL")

    orb_d = orb_all[orb_all["date"] <= DISCOVERY_END.floor("D")]
    ctrl_d = ctrl_all[ctrl_all["date"] <= DISCOVERY_END.floor("D")]
    orb_h = orb_all[orb_all["date"] >= HOLDOUT_START.floor("D")]
    ctrl_h = ctrl_all[ctrl_all["date"] >= HOLDOUT_START.floor("D")]

    run_dir = start_run(
        tag="orb_asia_phenomenon_v1",
        cfg={
            "hypothesis_doc": "docs/HYPOTHESIS_ORB_ASIA_v1.md",
            "orb_hours": sorted(ORB_HOURS),
            "orb_probe": sorted(ORB_PROBE),
            "ctrl_or_hours": sorted(CTRL_OR_HOURS),
            "ctrl_probe": sorted(CTRL_PROBE),
            "discovery_end": str(DISCOVERY_END),
            "holdout": "2026_descriptive_only",
            "no_hour_search": True,
            "no_strategy": True,
        },
        notes=(
            "ORB_ASIA_v1 phenomenon discovery per locked hypothesis doc. "
            "No PF/strategy/hour optimization."
        ),
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(
        hyp_path.read_text(encoding="utf-8"), encoding="utf-8"
    )
    write_frame(orb_d, run_dir / "artifacts" / "days_orb_discovery.csv")
    write_frame(ctrl_d, run_dir / "artifacts" / "days_ctrl_discovery.csv")

    s_orb = _summarize(orb_d, "ORB_discovery")
    s_ctrl = _summarize(ctrl_d, "CTRL_discovery")
    s_orb_h = _summarize(orb_h, "ORB_holdout2026")
    s_ctrl_h = _summarize(ctrl_h, "CTRL_holdout2026")

    # Primary contrasts
    boot_p = _boot_mean_diff(
        orb_d.loc[orb_d["valid"] == True, "any_break"].to_numpy(float),
        ctrl_d.loc[ctrl_d["valid"] == True, "any_break"].to_numpy(float),
        SEED,
    )
    boot_ft = _boot_mean_diff(
        orb_d.loc[(orb_d["valid"] == True) & (orb_d["any_break"] == 1), "ft_atr"].to_numpy(float),
        ctrl_d.loc[(ctrl_d["valid"] == True) & (ctrl_d["any_break"] == 1), "ft_atr"].to_numpy(float),
        SEED + 1,
    )

    # Directional symmetry within ORB breaks
    br = orb_d[(orb_d["valid"] == True) & (orb_d["any_break"] == 1)]
    p_up = float((br["break_side"] == "up").mean()) if len(br) else None
    # bootstrap p_up - 0.5
    if len(br):
        rng = np.random.default_rng(SEED + 2)
        x = (br["break_side"] == "up").to_numpy(float)
        diffs = np.empty(N_BOOT)
        for i in range(N_BOOT):
            diffs[i] = rng.choice(x, len(x), replace=True).mean() - 0.5
        sym = {
            "p_up_given_break": p_up,
            "diff_vs_half": float(p_up - 0.5) if p_up is not None else None,
            "ci_low": float(np.quantile(diffs, 0.025)),
            "ci_high": float(np.quantile(diffs, 0.975)),
            "ci_excludes_0": bool(np.quantile(diffs, 0.025) > 0 or np.quantile(diffs, 0.975) < 0),
        }
    else:
        sym = {"p_up_given_break": None, "ci_excludes_0": False}

    year_rows = []
    for y in sorted(orb_d["year"].unique()):
        o = orb_d[orb_d["year"] == y]
        c = ctrl_d[ctrl_d["year"] == y]
        year_rows.append(
            {
                "year": int(y),
                "orb_p_break": float(o.loc[o["valid"] == True, "any_break"].mean())
                if len(o)
                else None,
                "ctrl_p_break": float(c.loc[c["valid"] == True, "any_break"].mean())
                if len(c)
                else None,
                "delta_p_break": (
                    float(o.loc[o["valid"] == True, "any_break"].mean())
                    - float(c.loc[c["valid"] == True, "any_break"].mean())
                    if len(o) and len(c)
                    else None
                ),
            }
        )
    year_tbl = pd.DataFrame(year_rows)
    write_frame(year_tbl, run_dir / "artifacts" / "table_year_orb_vs_ctrl.csv")

    sum_tbl = pd.DataFrame([s_orb, s_ctrl, s_orb_h, s_ctrl_h])
    write_frame(sum_tbl, run_dir / "artifacts" / "table_orb_summary.csv")

    ci_p = boot_p["ci_low"] is not None and (
        boot_p["ci_low"] > 0 or boot_p["ci_high"] < 0
    )
    ci_ft = boot_ft["ci_low"] is not None and (
        boot_ft["ci_low"] > 0 or boot_ft["ci_high"] < 0
    )
    n_years_pos = int((year_tbl["delta_p_break"] > 0).sum()) if len(year_tbl) else 0
    n_years = int(len(year_tbl))

    if ci_p or ci_ft:
        if n_years_pos >= max(1, (2 * n_years) // 3):
            verdict = "CANDIDATE_PHENOMENON"
        else:
            verdict = "POSITIVE_UNSTABLE"
    else:
        verdict = "NULL"

    answers = {
        "verdict": verdict,
        "boot_delta_p_any_break": boot_p,
        "boot_delta_mean_ft_atr": boot_ft,
        "directional_symmetry": sym,
        "years_delta_p_positive": f"{n_years_pos}/{n_years}",
        "holdout_2026_orb_p_break": s_orb_h["p_any_break"],
        "holdout_2026_ctrl_p_break": s_ctrl_h["p_any_break"],
        "rule": "CANDIDATE only if discovery CI excludes 0 on primary Δ AND ≥2/3 years Δp>0; still no strategy.",
        "closed": "No hour search. No PF. No locked_rule_v2 retune.",
    }

    payload = {
        "status": "EXPLORATORY",
        "hypothesis": "docs/HYPOTHESIS_ORB_ASIA_v1.md",
        "summaries": [s_orb, s_ctrl, s_orb_h, s_ctrl_h],
        "answers": answers,
    }
    (run_dir / "artifacts" / "orb_diagnosis.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "delta_p_break": boot_p["diff"],
            "delta_p_ci": [boot_p["ci_low"], boot_p["ci_high"]],
            "delta_ft": boot_ft["diff"],
            "delta_ft_ci": [boot_ft["ci_low"], boot_ft["ci_high"]],
            "years_pos": f"{n_years_pos}/{n_years}",
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict}",
        f"ORB p_break={s_orb['p_any_break']} CTRL={s_ctrl['p_any_break']} "
        f"Δ={boot_p['diff']} CI=[{boot_p['ci_low']},{boot_p['ci_high']}]",
        f"mean_ft ORB={s_orb['mean_ft_atr']} CTRL={s_ctrl['mean_ft_atr']} "
        f"Δ={boot_ft['diff']} CI=[{boot_ft['ci_low']},{boot_ft['ci_high']}]",
        f"p_up|break={sym.get('p_up_given_break')} years_Δp>0={n_years_pos}/{n_years}",
        "Hypothesis pre-locked. No strategy/PF/hour hunt.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("ORB ASIA PHENOMENON V1", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
