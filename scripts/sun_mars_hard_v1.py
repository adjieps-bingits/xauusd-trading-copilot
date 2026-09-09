"""SUN_MARS_HARD_v1 — locked angular-aspect discovery.

docs/HYPOTHESIS_SUN_MARS_HARD_v1.md
Hard = min(dist_0, dist_90, dist_180) ≤ 8° for Sun-Mars.
Placebo = same for Sun-Jupiter.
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
ORB = 8.0
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_SUN_MARS_HARD_v1.md"


def _boot_rate_diff(a: pd.Series, b: pd.Series, seed: int) -> dict:
    aa = pd.to_numeric(a, errors="coerce").dropna().to_numpy(float)
    bb = pd.to_numeric(b, errors="coerce").dropna().to_numpy(float)
    if len(aa) == 0 or len(bb) == 0:
        return {
            "diff": None,
            "ci_low": None,
            "ci_high": None,
            "n_a": len(aa),
            "n_b": len(bb),
            "ci_excludes_0": False,
        }
    rng = np.random.default_rng(seed)
    diffs = np.empty(N_BOOT)
    for i in range(N_BOOT):
        diffs[i] = rng.choice(aa, len(aa), replace=True).mean() - rng.choice(
            bb, len(bb), replace=True
        ).mean()
    lo, hi = float(np.quantile(diffs, 0.025)), float(np.quantile(diffs, 0.975))
    return {
        "diff": float(aa.mean() - bb.mean()),
        "ci_low": lo,
        "ci_high": hi,
        "n_a": int(len(aa)),
        "n_b": int(len(bb)),
        "ci_excludes_0": bool(lo > 0 or hi < 0),
    }


def _contrast(day: pd.DataFrame, flag: str, seed: int) -> dict:
    a = day.loc[day[flag], "material_turn"]
    b = day.loc[~day[flag], "material_turn"]
    boot = _boot_rate_diff(a, b, seed)
    return {
        "p_flag": float(a.dropna().mean()) if a.notna().any() else None,
        "p_other": float(b.dropna().mean()) if b.notna().any() else None,
        "n_flag": int(a.notna().sum()),
        "n_other": int(b.notna().sum()),
        **boot,
    }


def _hard_bar(df: pd.DataFrame, prefix: str) -> pd.Series:
    cols = [f"{prefix}_dist_0", f"{prefix}_dist_90", f"{prefix}_dist_180"]
    for c in cols:
        if c not in df.columns:
            raise SystemExit(f"Missing {c}")
    m = np.minimum(
        np.minimum(df[cols[0]].to_numpy(float), df[cols[1]].to_numpy(float)),
        df[cols[2]].to_numpy(float),
    )
    return pd.Series(m <= ORB, index=df.index)


def _build_day(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    out["mars_hard_bar"] = _hard_bar(out, "sun_mars")
    out["jup_hard_bar"] = _hard_bar(out, "sun_jupiter")

    day = (
        out.groupby("date", as_index=False)
        .agg(
            day_close=("close", "last"),
            atr=("atr", "mean"),
            year=("datetime", lambda s: int(pd.to_datetime(s.iloc[0], utc=True).year)),
            mars_hard=("mars_hard_bar", "any"),
            jup_hard=("jup_hard_bar", "any"),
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
    return day


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock hypothesis doc first")

    print("build Sun-Mars hard day panel...", flush=True)
    day = _build_day(pd.read_parquet(DEFAULT_GOLD))
    disc = day[day["date"] <= DISCOVERY_END.floor("D")].copy()
    hold = day[day["date"] >= HOLDOUT_START.floor("D")].copy()
    print(
        f"  disc={len(disc)} mars_hard_days={int(disc['mars_hard'].sum())} "
        f"jup_hard_days={int(disc['jup_hard'].sum())}",
        flush=True,
    )

    run_dir = start_run(
        tag="sun_mars_hard_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_SUN_MARS_HARD_v1.md",
            "orb_deg": ORB,
            "aspects": [0, 90, 180],
            "placebo": "sun_jupiter_same",
            "material_atr": MATERIAL_ATR,
            "no_strategy": True,
        },
        notes="SUN_MARS_HARD_v1 locked. Jupiter hard = placebo. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    write_frame(disc, run_dir / "artifacts" / "day_panel_discovery.csv")

    prim = _contrast(disc, "mars_hard", SEED)
    plac = _contrast(disc, "jup_hard", SEED + 1)
    prim_h = _contrast(hold, "mars_hard", SEED + 2) if len(hold) else {}
    plac_h = _contrast(hold, "jup_hard", SEED + 3) if len(hold) else {}

    year_rows = []
    for y in sorted(int(x) for x in disc["year"].unique() if 2014 <= int(x) <= 2025):
        c = _contrast(disc[disc["year"] == y], "mars_hard", SEED + y)
        year_rows.append(
            {
                "year": y,
                "delta_p": c["diff"],
                "ci_low": c["ci_low"],
                "ci_high": c["ci_high"],
                "ci_excludes_0": c["ci_excludes_0"],
                "delta_positive": c["diff"] is not None and c["diff"] > 0,
                "p_hard": c["p_flag"],
                "p_other": c["p_other"],
                "n_hard": c["n_flag"],
                "n_other": c["n_other"],
            }
        )
    year_tbl = pd.DataFrame(year_rows)
    write_frame(year_tbl, run_dir / "artifacts" / "table_year_sun_mars.csv")

    n_y = len(year_tbl)
    pool_pos = (prim.get("diff") or 0) > 0
    n_same = int(
        year_tbl["delta_p"].apply(
            lambda x: x is not None and ((x > 0) == pool_pos)
        ).sum()
    ) if n_y else 0
    frac_same = n_same / n_y if n_y else None

    ci0 = bool(prim.get("ci_excludes_0"))
    d = prim.get("diff")
    if not ci0:
        verdict = "NULL"
    elif d is not None and d < 0 and prim.get("ci_high") is not None and prim["ci_high"] < 0:
        verdict = "NEGATIVE"
    elif frac_same is not None and frac_same < 0.5:
        verdict = "UNSTABLE"
    else:
        placebo_weaker = (not plac.get("ci_excludes_0")) or (
            plac.get("diff") is not None
            and d is not None
            and abs(plac["diff"]) < abs(d)
        )
        if frac_same is not None and frac_same >= (2 / 3) and placebo_weaker:
            verdict = "CANDIDATE"
        else:
            verdict = "UNSTABLE"

    answers = {
        "verdict": verdict,
        "sun_mars": prim,
        "sun_jupiter_placebo": plac,
        "years_same_sign": f"{n_same}/{n_y}",
        "holdout_2026_mars": prim_h,
        "holdout_2026_jup": plac_h,
    }
    (run_dir / "artifacts" / "sun_mars_diagnosis.json").write_text(
        json.dumps({"answers": answers, "years": year_rows}, indent=2, default=str),
        encoding="utf-8",
    )
    write_frame(
        pd.DataFrame(
            [
                {"contrast": "sun_mars_hard", **prim},
                {"contrast": "sun_jupiter_placebo", **plac},
                {"contrast": "hold2026_mars", **prim_h},
            ]
        ),
        run_dir / "artifacts" / "table_contrasts.csv",
    )
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "delta_p_mars": prim.get("diff"),
            "ci_mars": [prim.get("ci_low"), prim.get("ci_high")],
            "delta_p_jup": plac.get("diff"),
            "years_same": f"{n_same}/{n_y}",
            "hold2026_delta": prim_h.get("diff") if prim_h else None,
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict}",
        f"Mars hard Δp={prim.get('diff')} CI=[{prim.get('ci_low')},{prim.get('ci_high')}] "
        f"p_h={prim.get('p_flag')} p_o={prim.get('p_other')}",
        f"Jupiter placebo Δp={plac.get('diff')} CI=[{plac.get('ci_low')},{plac.get('ci_high')}]",
        f"years same_sign {n_same}/{n_y} | hold2026 Δ={prim_h.get('diff') if prim_h else None}",
        "LOCKED Sun-Mars H3. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("SUN MARS HARD V1", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
