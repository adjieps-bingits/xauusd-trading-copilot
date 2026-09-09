"""MERCURY_RETRO_v1 — locked hypothesis discovery.

docs/HYPOTHESIS_MERCURY_RETRO_v1.md
Δ = P(material turn | retro day) − P(material turn | direct day)
Placebo: shift daily retro flag +14 days.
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
PLACEBO_SHIFT_DAYS = 14
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_MERCURY_RETRO_v1.md"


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


def _build_day(df: pd.DataFrame) -> pd.DataFrame:
    if "mercury_retrograde" not in df.columns:
        raise SystemExit("Need mercury_retrograde on gold (enrich-astro).")
    out = df[["datetime", "close", "atr", "mercury_retrograde"]].copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    out["retro_bar"] = out["mercury_retrograde"].fillna(0).astype(int) == 1

    day = (
        out.groupby("date", as_index=False)
        .agg(
            day_close=("close", "last"),
            atr=("atr", "mean"),
            year=("datetime", lambda s: int(pd.to_datetime(s.iloc[0], utc=True).year)),
            retro=("retro_bar", "any"),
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

    # placebo: shift retro flag +14 days along sorted dates
    retro = day["retro"].to_numpy(bool)
    shift = PLACEBO_SHIFT_DAYS % len(retro) if len(retro) else 0
    day["retro_placebo"] = np.roll(retro, shift)
    return day


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock docs/HYPOTHESIS_MERCURY_RETRO_v1.md first")

    print("build mercury retro day panel...", flush=True)
    day = _build_day(pd.read_parquet(DEFAULT_GOLD))
    disc = day[day["date"] <= DISCOVERY_END.floor("D")].copy()
    hold = day[day["date"] >= HOLDOUT_START.floor("D")].copy()
    # recompute placebo shift on discovery-only for clean discovery placebo
    r = disc["retro"].to_numpy(bool)
    disc["retro_placebo"] = np.roll(r, PLACEBO_SHIFT_DAYS % len(r))
    if len(hold):
        rh = hold["retro"].to_numpy(bool)
        hold["retro_placebo"] = np.roll(rh, PLACEBO_SHIFT_DAYS % max(len(rh), 1))

    print(f"  discovery={len(disc)} hold={len(hold)} retro_days={int(disc['retro'].sum())}", flush=True)

    run_dir = start_run(
        tag="mercury_retro_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_MERCURY_RETRO_v1.md",
            "material_atr": MATERIAL_ATR,
            "placebo_shift_days": PLACEBO_SHIFT_DAYS,
            "discovery_end": str(DISCOVERY_END),
            "no_strategy": True,
        },
        notes="MERCURY_RETRO_v1 locked discovery +14d placebo. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    write_frame(disc, run_dir / "artifacts" / "day_panel_discovery.csv")

    prim = _contrast(disc, "retro", SEED)
    plac = _contrast(disc, "retro_placebo", SEED + 1)
    prim_h = _contrast(hold, "retro", SEED + 2) if len(hold) else {}
    plac_h = _contrast(hold, "retro_placebo", SEED + 3) if len(hold) else {}

    year_rows = []
    for y in sorted(int(x) for x in disc["year"].unique() if 2014 <= int(x) <= 2025):
        c = _contrast(disc[disc["year"] == y], "retro", SEED + y)
        year_rows.append(
            {
                "year": y,
                "delta_p": c["diff"],
                "ci_low": c["ci_low"],
                "ci_high": c["ci_high"],
                "ci_excludes_0": c["ci_excludes_0"],
                "delta_positive": c["diff"] is not None and c["diff"] > 0,
                "p_retro": c["p_flag"],
                "p_direct": c["p_other"],
                "n_retro": c["n_flag"],
                "n_direct": c["n_other"],
            }
        )
    year_tbl = pd.DataFrame(year_rows)
    write_frame(year_tbl, run_dir / "artifacts" / "table_year_mercury.csv")

    n_y = len(year_tbl)
    n_pos = int(year_tbl["delta_positive"].sum()) if n_y else 0
    frac_pos = n_pos / n_y if n_y else None
    # same-sign as pool
    pool_sign = 1 if (prim.get("diff") or 0) > 0 else -1
    n_same = int(
        (
            year_tbl["delta_p"].apply(
                lambda x: x is not None and ((x > 0) == (pool_sign > 0))
            )
        ).sum()
    ) if n_y else 0

    ci0 = bool(prim.get("ci_excludes_0"))
    d = prim.get("diff")
    if not ci0:
        verdict = "NULL"
    elif d is not None and d < 0 and prim.get("ci_high") is not None and prim["ci_high"] < 0:
        # significant depression — still a real celestial contrast; classify NEGATIVE vs elevation claim
        verdict = "NEGATIVE"
    elif frac_pos is not None and n_same / n_y < 0.5:
        verdict = "UNSTABLE"
    else:
        placebo_ok = (not plac.get("ci_excludes_0")) or (
            plac.get("diff") is not None
            and d is not None
            and abs(plac["diff"]) < abs(d)
        )
        if n_y and (n_same / n_y) >= (2 / 3) and placebo_ok:
            verdict = "CANDIDATE"
        else:
            verdict = "UNSTABLE"

    answers = {
        "verdict": verdict,
        "primary": prim,
        "placebo_shift14d": plac,
        "years_delta_positive": f"{n_pos}/{n_y}",
        "years_same_sign_as_pool": f"{n_same}/{n_y}",
        "holdout_2026": prim_h,
        "holdout_2026_placebo": plac_h,
    }
    (run_dir / "artifacts" / "mercury_retro_diagnosis.json").write_text(
        json.dumps({"answers": answers, "years": year_rows}, indent=2, default=str),
        encoding="utf-8",
    )
    write_frame(
        pd.DataFrame(
            [
                {"contrast": "retro_vs_direct", **prim},
                {"contrast": "placebo_shift14", **plac},
                {"contrast": "hold2026_retro", **prim_h},
            ]
        ),
        run_dir / "artifacts" / "table_contrasts.csv",
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "delta_p": prim.get("diff"),
            "ci": [prim.get("ci_low"), prim.get("ci_high")],
            "placebo_delta": plac.get("diff"),
            "years_pos": f"{n_pos}/{n_y}",
            "hold2026_delta": prim_h.get("diff") if prim_h else None,
        },
        run_dir,
    )

    summary_lines = [
        f"verdict={verdict}",
        f"retro Δp={prim.get('diff')} CI=[{prim.get('ci_low')},{prim.get('ci_high')}] "
        f"p_retro={prim.get('p_flag')} p_dir={prim.get('p_other')}",
        f"placebo+14d Δp={plac.get('diff')} CI=[{plac.get('ci_low')},{plac.get('ci_high')}]",
        f"years Δ>0 {n_pos}/{n_y} same_sign {n_same}/{n_y} | hold2026 Δ={prim_h.get('diff') if prim_h else None}",
        "LOCKED mercury H2. No strategy.",
    ]
    finalize_run(summary_lines, run_dir)
    log_block("MERCURY RETRO V1", summary_lines)
    print(f"DONE {run_dir}")


if __name__ == "__main__":
    main()
