"""LUNAR_PHASE_v1 — syzygy ±30° vs other + placebo φ+90° (LOCKED hypothesis).

See docs/HYPOTHESIS_LUNAR_PHASE_v1.md — do not change windows after results.
Phenomenon only. No strategy / PF / confluence / orb widening.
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
MATERIAL_ATR = 1.5
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_LUNAR_PHASE_v1.md"


def _in_syzygy(phi: np.ndarray) -> np.ndarray:
    """New ±30° or Full ±30° on elongation φ ∈ [0,360)."""
    phi = np.asarray(phi, dtype=float) % 360.0
    new = (phi < 30.0) | (phi >= 330.0)
    full = (phi >= 150.0) & (phi < 210.0)
    return new | full


def _boot_rate_diff(a: pd.Series, b: pd.Series, seed: int) -> dict:
    aa = pd.to_numeric(a, errors="coerce").dropna().to_numpy(float)
    bb = pd.to_numeric(b, errors="coerce").dropna().to_numpy(float)
    if len(aa) == 0 or len(bb) == 0:
        return {"diff": None, "ci_low": None, "ci_high": None, "n_a": len(aa), "n_b": len(bb)}
    rng = np.random.default_rng(seed)
    diffs = np.empty(N_BOOT)
    for i in range(N_BOOT):
        diffs[i] = rng.choice(aa, len(aa), replace=True).mean() - rng.choice(
            bb, len(bb), replace=True
        ).mean()
    return {
        "diff": float(aa.mean() - bb.mean()),
        "ci_low": float(np.quantile(diffs, 0.025)),
        "ci_high": float(np.quantile(diffs, 0.975)),
        "n_a": int(len(aa)),
        "n_b": int(len(bb)),
        "ci_excludes_0": bool(
            np.quantile(diffs, 0.025) > 0 or np.quantile(diffs, 0.975) < 0
        ),
    }


def _build_day_panel(df: pd.DataFrame) -> pd.DataFrame:
    need = ["datetime", "close", "atr", "sun_deg", "moon_deg"]
    for c in need:
        if c not in df.columns:
            raise SystemExit(f"Missing {c} — need astro-enriched gold.")

    out = df[need].copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    # signed elongation 0–360
    out["phi"] = (out["moon_deg"].to_numpy(float) - out["sun_deg"].to_numpy(float)) % 360.0
    out["phi_placebo"] = (out["phi"] + 90.0) % 360.0
    out["syzygy_bar"] = _in_syzygy(out["phi"])
    out["placebo_bar"] = _in_syzygy(out["phi_placebo"])

    day = (
        out.groupby("date", as_index=False)
        .agg(
            day_close=("close", "last"),
            atr=("atr", "mean"),
            year=("datetime", lambda s: int(pd.to_datetime(s.iloc[0], utc=True).year)),
            syzygy=("syzygy_bar", "any"),
            placebo=("placebo_bar", "any"),
            phi_mean=("phi", "mean"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    day["prev_close"] = day["day_close"].shift(1)
    day["day_move_atr"] = (day["day_close"] - day["prev_close"]).abs() / day["atr"].replace(
        0, np.nan
    )
    day["material_turn"] = (day["day_move_atr"] >= MATERIAL_ATR).astype(float)
    day.loc[day["day_move_atr"].isna(), "material_turn"] = np.nan
    # exclusive other for primary: not syzygy
    day["other"] = ~day["syzygy"]
    day["placebo_other"] = ~day["placebo"]
    return day


def _contrast(day: pd.DataFrame, flag_col: str, other_col: str, seed: int) -> dict:
    a = day.loc[day[flag_col], "material_turn"]
    b = day.loc[day[other_col], "material_turn"]
    boot = _boot_rate_diff(a, b, seed)
    return {
        "p_flag": float(a.dropna().mean()) if a.notna().any() else None,
        "p_other": float(b.dropna().mean()) if b.notna().any() else None,
        "n_flag": int(a.notna().sum()),
        "n_other": int(b.notna().sum()),
        **boot,
    }


def main() -> None:
    load_config()
    if not HYP_PATH.exists() or "LOCKED" not in HYP_PATH.read_text(encoding="utf-8"):
        raise SystemExit("Hypothesis must be LOCKED in docs/HYPOTHESIS_LUNAR_PHASE_v1.md")

    print("build lunar day panel...", flush=True)
    df = pd.read_parquet(DEFAULT_GOLD)
    day = _build_day_panel(df)
    disc = day[day["date"] <= DISCOVERY_END.floor("D")].copy()
    hold = day[day["date"] >= HOLDOUT_START.floor("D")].copy()
    print(f"  discovery days={len(disc)} hold={len(hold)}", flush=True)

    run_dir = start_run(
        tag="lunar_phase_syzygy_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_LUNAR_PHASE_v1.md",
            "claim": "syzygy ±30° vs other; placebo φ+90°",
            "material_turn_atr": MATERIAL_ATR,
            "discovery_end": str(DISCOVERY_END),
            "holdout": "2026_descriptive_only",
            "phi": "(moon_deg - sun_deg) % 360",
            "no_orb_widen": True,
            "no_strategy": True,
        },
        notes=(
            "LUNAR_PHASE_v1 locked syzygy discovery. Placebo +90°. "
            "No strategy/PF/confluence."
        ),
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(
        HYP_PATH.read_text(encoding="utf-8"), encoding="utf-8"
    )
    write_frame(disc, run_dir / "artifacts" / "day_panel_discovery.csv")

    prim = _contrast(disc, "syzygy", "other", SEED)
    plac = _contrast(disc, "placebo", "placebo_other", SEED + 1)
    prim_h = _contrast(hold, "syzygy", "other", SEED + 2) if len(hold) else {}
    plac_h = _contrast(hold, "placebo", "placebo_other", SEED + 3) if len(hold) else {}

    year_rows = []
    years = sorted(int(y) for y in disc["year"].unique() if 2014 <= int(y) <= 2025)
    for y in years:
        part = disc[disc["year"] == y]
        c = _contrast(part, "syzygy", "other", SEED + y)
        year_rows.append(
            {
                "year": y,
                "delta_p": c["diff"],
                "ci_low": c["ci_low"],
                "ci_high": c["ci_high"],
                "ci_excludes_0": c.get("ci_excludes_0"),
                "delta_positive": c["diff"] is not None and c["diff"] > 0,
                "p_syzygy": c["p_flag"],
                "p_other": c["p_other"],
                "n_syzygy": c["n_flag"],
                "n_other": c["n_other"],
            }
        )
    year_tbl = pd.DataFrame(year_rows)
    write_frame(year_tbl, run_dir / "artifacts" / "table_year_syzygy.csv")

    n_y = len(year_tbl)
    n_pos = int(year_tbl["delta_positive"].sum()) if n_y else 0
    frac_pos = n_pos / n_y if n_y else None

    # Verdict per locked rules
    ci0 = bool(prim.get("ci_excludes_0"))
    d = prim.get("diff")
    if not ci0:
        verdict = "NULL"
    elif d is not None and d < 0 and prim["ci_high"] is not None and prim["ci_high"] < 0:
        verdict = "NEGATIVE"
    elif frac_pos is not None and frac_pos < 0.5:
        verdict = "UNSTABLE"
    else:
        # CANDIDATE needs ≥2/3 years Δ>0 and placebo weaker / CI includes 0
        placebo_weaker = (
            not plac.get("ci_excludes_0")
            or (
                plac.get("diff") is not None
                and d is not None
                and abs(plac["diff"]) < abs(d)
            )
        )
        if frac_pos is not None and frac_pos >= (2 / 3) and placebo_weaker:
            verdict = "CANDIDATE"
        else:
            verdict = "UNSTABLE"

    answers = {
        "verdict": verdict,
        "primary_syzygy": prim,
        "placebo": plac,
        "years_delta_positive": f"{n_pos}/{n_y}",
        "frac_years_positive": frac_pos,
        "holdout_2026_primary": prim_h,
        "holdout_2026_placebo": plac_h,
        "rule": "LOCKED HYPOTHESIS_LUNAR_PHASE_v1 — no orb widen / no strategy",
    }

    payload = {
        "status": "EXPLORATORY",
        "answers": answers,
        "year_table": year_rows,
    }
    (run_dir / "artifacts" / "lunar_syzygy_diagnosis.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    sum_tbl = pd.DataFrame(
        [
            {"contrast": "syzygy_vs_other", **{k: prim.get(k) for k in prim}},
            {"contrast": "placebo_vs_other", **{k: plac.get(k) for k in plac}},
            {
                "contrast": "hold2026_syzygy",
                **{k: prim_h.get(k) for k in (prim_h or {})},
            },
        ]
    )
    write_frame(sum_tbl, run_dir / "artifacts" / "table_contrasts.csv")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "delta_p_syzygy": prim.get("diff"),
            "ci_syzygy": [prim.get("ci_low"), prim.get("ci_high")],
            "delta_p_placebo": plac.get("diff"),
            "years_pos": f"{n_pos}/{n_y}",
            "hold2026_delta": prim_h.get("diff") if prim_h else None,
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict}",
        f"syzygy Δp={prim.get('diff')} CI=[{prim.get('ci_low')},{prim.get('ci_high')}] "
        f"p_syz={prim.get('p_flag')} p_oth={prim.get('p_other')}",
        f"placebo Δp={plac.get('diff')} CI=[{plac.get('ci_low')},{plac.get('ci_high')}]",
        f"years Δ>0: {n_pos}/{n_y} | hold2026 Δ={prim_h.get('diff') if prim_h else None}",
        "LOCKED lunar H1. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("LUNAR PHASE SYZYGY V1", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
