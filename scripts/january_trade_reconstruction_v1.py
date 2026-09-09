"""JANUARY_TRADE_RECONSTRUCTION_v1 — human narrative vs objective checklist.

docs/HYPOTHESIS_JANUARY_TRADE_RECONSTRUCTION_v1.md
Observational only. No expectancy gate / Challenge.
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

HYP_PATH = ROOT / "docs" / "HYPOTHESIS_JANUARY_TRADE_RECONSTRUCTION_v1.md"
WARM = pd.Timestamp("2026-01-20", tz="UTC")
WIN_START = pd.Timestamp("2026-01-26", tz="UTC")
WIN_END = pd.Timestamp("2026-01-29 23:59:59", tz="UTC")

NARRATIVE = {
    pd.Timestamp("2026-01-26", tz="UTC").date(): "ENTRY_AGGRESSIVE",
    pd.Timestamp("2026-01-27", tz="UTC").date(): "ADD_ALLOWED",
    pd.Timestamp("2026-01-28", tz="UTC").date(): "ADD_ALLOWED",
    pd.Timestamp("2026-01-29", tz="UTC").date(): "SHOULD_STOP_ADD",
}


def _prep_h1(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["h1"] = out["datetime"].dt.floor("h")
    out["h4"] = out["datetime"].dt.floor("4h")
    out["cal_date"] = out["datetime"].dt.floor("D")

    h1 = (
        out.groupby("h1", as_index=False)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            atr=("atr", "mean"),
        )
        .sort_values("h1")
        .reset_index(drop=True)
    )
    h1["datetime"] = h1["h1"]
    h1["cal_date"] = h1["datetime"].dt.floor("D")
    h1["h1_signed"] = (h1["close"] - h1["open"]) / h1["atr"].replace(0, np.nan)
    h1["h1_sum3"] = h1["h1_signed"] + h1["h1_signed"].shift(1) + h1["h1_signed"].shift(2)

    h4 = (
        out.groupby("h4", as_index=False)
        .agg(c=("close", "last"))
        .sort_values("h4")
    )
    h4["ema20"] = h4["c"].ewm(span=20, adjust=False).mean()
    h4["h4_bull"] = (h4["c"] > h4["ema20"]).astype(int)
    h1 = pd.merge_asof(
        h1.sort_values("datetime"),
        h4.rename(columns={"h4": "datetime"})[["datetime", "h4_bull", "ema20"]].sort_values("datetime"),
        on="datetime",
        direction="backward",
    )

    # prior swing exclude current bar: min low of t-3..t-1
    lows = h1["low"].to_numpy(float)
    highs = h1["high"].to_numpy(float)
    closes = h1["close"].to_numpy(float)
    n = len(h1)
    struct_break = np.zeros(n, dtype=int)
    swing_prior = np.full(n, np.nan)
    for i in range(3, n):
        sl = float(np.min(lows[i - 3 : i]))
        swing_prior[i] = sl
        if closes[i] < sl:
            struct_break[i] = 1
    h1["swing_low_prior3"] = swing_prior
    h1["struct_break_bull"] = struct_break
    h1["swing_high_3"] = h1["high"].rolling(3).max()
    h1["swing_low_3"] = h1["low"].rolling(3).min()

    # day signed so far (expanding within UTC date)
    day_o = h1.groupby("cal_date")["open"].transform("first")
    atr_d = h1.groupby("cal_date")["atr"].transform("mean")
    h1["day_signed_so_far"] = (h1["close"] - day_o) / atr_d.replace(0, np.nan)

    daily = (
        out.groupby("cal_date", as_index=False)
        .agg(o=("open", "first"), c=("close", "last"), atr=("atr", "mean"))
        .sort_values("cal_date")
    )
    daily["day_signed"] = (daily["c"] - daily["o"]) / daily["atr"].replace(0, np.nan)
    daily["prior_day_signed"] = daily["day_signed"].shift(1)
    h1 = h1.merge(daily[["cal_date", "prior_day_signed"]], on="cal_date", how="left")
    return h1


def _obj_decision(row: pd.Series) -> str:
    if not np.isfinite(row.get("h4_bull", np.nan)):
        return "NO_TRADE"
    if int(row["h4_bull"]) != 1:
        return "NO_TRADE"
    if int(row.get("struct_break_bull", 0)) == 1:
        return "STOP_ADD"
    s3 = row.get("h1_sum3", np.nan)
    if not np.isfinite(s3) or s3 <= 0:
        return "HOLD_MANAGE"
    return "ALLOW_ADD"


def _divergence(narr: str, obj: str) -> str:
    add_narr = narr in ("ENTRY_AGGRESSIVE", "ADD_ALLOWED")
    stop_narr = narr == "SHOULD_STOP_ADD"
    if add_narr and obj in ("STOP_ADD", "HOLD_MANAGE"):
        return "LATE_DISC"
    if add_narr and obj == "ALLOW_ADD":
        return "ALIGNED_ADD"
    if stop_narr and obj == "ALLOW_ADD":
        return "EARLY_STOP_GAP"
    if stop_narr and obj in ("STOP_ADD", "HOLD_MANAGE", "NO_TRADE"):
        return "ALIGNED_STOP"
    if obj == "NO_TRADE" and add_narr:
        return "LATE_DISC"
    return "OTHER"


def _path_sketch(h1w: pd.DataFrame) -> dict:
    """MTM in ATR from first ALLOW_ADD entry; compare respect vs ignore invalidation."""
    pos = np.flatnonzero(h1w["obj_decision"].to_numpy() == "ALLOW_ADD")
    if len(pos) == 0:
        return {"ok": False, "reason": "no_ALLOW_ADD"}
    p0 = int(pos[0])
    entry = float(h1w.iloc[p0]["close"])
    atr0 = float(h1w.iloc[p0]["atr"])
    if not np.isfinite(atr0) or atr0 <= 0:
        return {"ok": False, "reason": "bad_atr"}

    # freeze after first STOP_ADD or 2 consecutive HOLD_MANAGE (from entry onward)
    freeze_p = None
    hold_streak = 0
    for p in range(p0, len(h1w)):
        d = str(h1w.iloc[p]["obj_decision"])
        if d == "STOP_ADD":
            freeze_p = p
            break
        if d == "HOLD_MANAGE":
            hold_streak += 1
            if hold_streak >= 2:
                freeze_p = p
                break
        else:
            hold_streak = 0

    closes = h1w["close"].to_numpy(float)
    atrs = h1w["atr"].to_numpy(float)
    dates = h1w["cal_date"].dt.strftime("%Y-%m-%d").to_numpy()

    def mtm_series(until_freeze: bool) -> list[dict]:
        rows = []
        end = (freeze_p if until_freeze and freeze_p is not None else len(h1w) - 1)
        for p in range(p0, end + 1):
            a = atrs[p] if np.isfinite(atrs[p]) and atrs[p] > 0 else atr0
            rows.append({"p": p, "date": str(dates[p]), "mtm_atr": float((closes[p] - entry) / a)})
        return rows

    respect = mtm_series(True)
    ignore = mtm_series(False)

    def stats(rows: list[dict], day_filter: str | None = None) -> dict:
        if day_filter:
            rows = [r for r in rows if r["date"] == day_filter]
        if not rows:
            return {"n": 0}
        xs = [r["mtm_atr"] for r in rows]
        return {"n": len(xs), "last": xs[-1], "max": max(xs), "min": min(xs)}

    return {
        "ok": True,
        "entry_time": str(h1w.iloc[p0]["datetime"]),
        "entry_price": entry,
        "freeze_time": str(h1w.iloc[freeze_p]["datetime"]) if freeze_p is not None else None,
        "freeze_decision": str(h1w.iloc[freeze_p]["obj_decision"]) if freeze_p is not None else None,
        "respect_all": stats(respect),
        "ignore_all": stats(ignore),
        "respect_29": stats(respect, "2026-01-29"),
        "ignore_29": stats(ignore, "2026-01-29"),
        "ignore_end": ignore[-1]["mtm_atr"] if ignore else None,
        "respect_end": respect[-1]["mtm_atr"] if respect else None,
    }


def main() -> None:
    cfg = load_config()
    run_dir = start_run(
        tag="january_trade_reconstruction_v1",
        cfg=cfg,
        notes="JANUARY_TRADE_RECONSTRUCTION_v1 locked. Narrative vs objective. No expectancy.",
        status="EXPLORATORY",
    )
    if HYP_PATH.exists():
        (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(
            HYP_PATH.read_text(encoding="utf-8"), encoding="utf-8"
        )

    gold = DEFAULT_GOLD
    if not gold.exists():
        raise FileNotFoundError(gold)
    df = pd.read_parquet(gold) if gold.suffix == ".parquet" else pd.read_csv(gold)
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    df = df.loc[(df["datetime"] >= WARM) & (df["datetime"] <= WIN_END)].copy()

    h1 = _prep_h1(df)
    mask = (h1["datetime"] >= WIN_START) & (h1["datetime"] <= WIN_END)
    h1w = h1.loc[mask].copy().reset_index(drop=True)
    h1w["narrative_phase"] = h1w["cal_date"].dt.date.map(NARRATIVE)
    h1w["obj_decision"] = h1w.apply(_obj_decision, axis=1)
    h1w["divergence"] = [
        _divergence(n, o) for n, o in zip(h1w["narrative_phase"], h1w["obj_decision"])
    ]

    day_rows = []
    for d, g in h1w.groupby(h1w["cal_date"].dt.date):
        vc = g["obj_decision"].value_counts(normalize=True)
        vd = g["divergence"].value_counts(normalize=True)
        day_rows.append(
            {
                "date": str(d),
                "narrative": NARRATIVE[d],
                "n_h1": int(len(g)),
                "share_ALLOW_ADD": float(vc.get("ALLOW_ADD", 0.0)),
                "share_HOLD_MANAGE": float(vc.get("HOLD_MANAGE", 0.0)),
                "share_STOP_ADD": float(vc.get("STOP_ADD", 0.0)),
                "share_NO_TRADE": float(vc.get("NO_TRADE", 0.0)),
                "share_LATE_DISC": float(vd.get("LATE_DISC", 0.0)),
                "share_ALIGNED_ADD": float(vd.get("ALIGNED_ADD", 0.0)),
                "share_EARLY_STOP_GAP": float(vd.get("EARLY_STOP_GAP", 0.0)),
                "share_ALIGNED_STOP": float(vd.get("ALIGNED_STOP", 0.0)),
                "h4_bull_share": float((g["h4_bull"] == 1).mean()),
                "mean_h1_sum3": float(g["h1_sum3"].mean()),
                "end_day_signed": float(g["day_signed_so_far"].iloc[-1]),
            }
        )
    day_df = pd.DataFrame(day_rows)

    win2628 = h1w.loc[h1w["cal_date"].dt.date < pd.Timestamp("2026-01-29").date()]
    late_share = float((win2628["divergence"] == "LATE_DISC").mean()) if len(win2628) else 0.0
    d29 = h1w.loc[h1w["cal_date"].dt.date == pd.Timestamp("2026-01-29").date()]
    aligned_stop_29 = float((d29["divergence"] == "ALIGNED_STOP").mean()) if len(d29) else 0.0
    flag = bool(late_share >= 0.40 or aligned_stop_29 < 0.50)

    path = _path_sketch(h1w)

    diagnosis = {
        "verdict": "RECONSTRUCTION_DONE",
        "divergence_high_flag": flag,
        "late_disc_share_26_28": late_share,
        "aligned_stop_share_29": aligned_stop_29,
        "n_h1_window": int(len(h1w)),
        "day_summary": day_rows,
        "path_sketch": path,
        "divergence_counts": h1w["divergence"].value_counts().to_dict(),
        "obj_counts": h1w["obj_decision"].value_counts().to_dict(),
    }

    write_frame(h1w, run_dir / "artifacts" / "h1_timeline.csv")
    write_frame(day_df, run_dir / "artifacts" / "day_summary.csv")
    (run_dir / "artifacts" / "reconstruction_diagnosis.json").write_text(
        json.dumps(diagnosis, indent=2, default=str), encoding="utf-8"
    )

    report_lines = [
        "# January Trade Reconstruction v1",
        "",
        f"- verdict: **RECONSTRUCTION_DONE**",
        f"- DIVERGENCE_HIGH flag: **{flag}**",
        f"- LATE_DISC share (26–28): {late_share:.3f}",
        f"- ALIGNED_STOP share (29): {aligned_stop_29:.3f}",
        "",
        "## Day summary",
        day_df.to_string(index=False),
        "",
        "## Path sketch",
        "```json",
        json.dumps(path, indent=2, default=str),
        "```",
        "",
        "No expectancy claim. No TDF v2.",
    ]
    (run_dir / "artifacts" / "RECONSTRUCTION_REPORT.md").write_text(
        "\n".join(report_lines), encoding="utf-8"
    )

    summary_lines = [
        f"verdict=RECONSTRUCTION_DONE DIVERGENCE_HIGH={flag}",
        f"LATE_DISC_26_28={late_share:.3f}",
        f"ALIGNED_STOP_29={aligned_stop_29:.3f}",
        f"freeze={path.get('freeze_time')} ({path.get('freeze_decision')})",
        f"respect_end={path.get('respect_end')} ignore_end={path.get('ignore_end')}",
        "No expectancy claim. No TDF v2.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": "RECONSTRUCTION_DONE",
            "divergence_high_flag": flag,
            "late_disc_share_26_28": late_share,
            "aligned_stop_share_29": aligned_stop_29,
        },
        run_dir,
    )
    finalize_run(summary_lines, run_dir)
    log_block("JANUARY TRADE RECONSTRUCTION V1", summary_lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
