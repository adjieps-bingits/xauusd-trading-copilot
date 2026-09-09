"""JANUARY_26_CASE_STUDY_v1 — portrait of 2026-01-26..28 vs random control days.

docs/HYPOTHESIS_JANUARY_26_CASE_STUDY_v1.md
Observational only. No strategy / Challenge.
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

CASE_WIN = [
    pd.Timestamp("2026-01-26", tz="UTC"),
    pd.Timestamp("2026-01-27", tz="UTC"),
    pd.Timestamp("2026-01-28", tz="UTC"),
]
CASE_FAIL = pd.Timestamp("2026-01-29", tz="UTC")
CTRL_START = pd.Timestamp("2020-01-01", tz="UTC")
CTRL_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
N_CTRL = 100
SEED = 42
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_JANUARY_26_CASE_STUDY_v1.md"

FEATURE_COLS = [
    "rng",
    "signed",
    "eff",
    "atr_pctile",
    "close_loc_20",
    "dist_pdh_atr",
    "dist_pdl_atr",
    "morn_rng",
    "morn_signed",
    "morn_eff",
    "morn_bull_share",
    "break_pdh",
    "break_pdl",
    "h1_signed_sum",
    "h1_bull_hours",
    "h1_eff_mean",
    "h4_signed_sum",
    "h4_trend_proxy",
    "h4_hhhl",
]


def _window_ohlc(g: pd.DataFrame) -> dict | None:
    if g.empty or len(g) < 3:
        return None
    o, h, l, c = float(g["open"].iloc[0]), float(g["high"].max()), float(g["low"].min()), float(g["close"].iloc[-1])
    atr = float(g["atr"].mean())
    if not np.isfinite(atr) or atr <= 0:
        return None
    hl = max(h - l, 1e-12)
    return {
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "atr": atr,
        "rng": (h - l) / atr,
        "signed": (c - o) / atr,
        "eff": abs(c - o) / hl,
        "bull_share": float((g["close"] > g["open"]).mean()),
    }


def _features_for_day(day_bars: pd.DataFrame, hist_daily: pd.DataFrame, sdate: pd.Timestamp) -> dict | None:
    """day_bars = all M15 on session UTC date; hist_daily indexed by cal_date with prior info."""
    if day_bars.empty:
        return None
    full = _window_ohlc(day_bars)
    if full is None:
        return None

    hour = day_bars["datetime"].dt.hour + day_bars["datetime"].dt.minute / 60.0
    morn = _window_ohlc(day_bars.loc[(hour >= 0) & (hour < 3)])
    if morn is None:
        return None

    # prior day from hist
    prev = hist_daily.loc[hist_daily["cal_date"] == sdate]
    if prev.empty:
        return None
    prev = prev.iloc[0]
    atr_d = full["atr"]
    pdh, pdl = prev["pdh_prev"], prev["pdl_prev"]
    break_pdh = 1.0 if np.isfinite(pdh) and morn["h"] >= float(pdh) else 0.0
    break_pdl = 1.0 if np.isfinite(pdl) and morn["l"] <= float(pdl) else 0.0
    dist_pdh = (full["c"] - float(pdh)) / atr_d if np.isfinite(pdh) else np.nan
    dist_pdl = (full["c"] - float(pdl)) / atr_d if np.isfinite(pdl) else np.nan

    # 20d location using prior 20 days highs/lows
    loc20 = prev.get("close_loc_20", np.nan)

    # H1 aggregates 0-14 UTC
    db = day_bars.copy()
    db["h1"] = db["datetime"].dt.floor("h")
    h1 = (
        db.loc[(hour >= 0) & (hour < 14)]
        .groupby("h1")
        .agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"), atr=("atr", "mean"))
    )
    if len(h1) < 3:
        return None
    h1_signed = (h1["c"] - h1["o"]) / h1["atr"].replace(0, np.nan)
    h1_eff = (h1["c"] - h1["o"]).abs() / (h1["h"] - h1["l"]).clip(lower=1e-12)

    # H4
    db["h4"] = db["datetime"].dt.floor("4h")
    h4 = (
        db.loc[(hour >= 0) & (hour < 14)]
        .groupby("h4")
        .agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"), atr=("atr", "mean"))
    )
    if len(h4) < 2:
        return None
    h4_signed = (h4["c"] - h4["o"]) / h4["atr"].replace(0, np.nan)
    # EMA20 on broader H4 history: use hist from full series passed via prev row's h4_ema state
    h4_trend = float(prev.get("h4_trend_proxy", np.nan))
    # HHHL on last up to 3 H4 bars of the day
    hhhl = 0.0
    if len(h4) >= 3:
        hs, ls = h4["h"].to_numpy(), h4["l"].to_numpy()
        if hs[-1] > hs[-2] > hs[-3] and ls[-1] > ls[-2] > ls[-3]:
            hhhl = 1.0

    return {
        "session_date": sdate,
        "rng": full["rng"],
        "signed": full["signed"],
        "eff": full["eff"],
        "atr_pctile": float(prev["atr_pctile"]),
        "close_loc_20": float(loc20) if np.isfinite(loc20) else np.nan,
        "dist_pdh_atr": float(dist_pdh) if np.isfinite(dist_pdh) else np.nan,
        "dist_pdl_atr": float(dist_pdl) if np.isfinite(dist_pdl) else np.nan,
        "morn_rng": morn["rng"],
        "morn_signed": morn["signed"],
        "morn_eff": morn["eff"],
        "morn_bull_share": morn["bull_share"],
        "break_pdh": break_pdh,
        "break_pdl": break_pdl,
        "h1_signed_sum": float(h1_signed.sum()),
        "h1_bull_hours": float((h1["c"] > h1["o"]).sum()),
        "h1_eff_mean": float(h1_eff.mean()),
        "h4_signed_sum": float(h4_signed.sum()),
        "h4_trend_proxy": h4_trend,
        "h4_hhhl": hhhl,
    }


def _prep_history(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["cal_date"] = out["datetime"].dt.floor("D")

    daily = (
        out.groupby("cal_date", as_index=False)
        .agg(pdo=("open", "first"), pdh=("high", "max"), pdl=("low", "min"), pdc=("close", "last"), atr_d=("atr", "mean"))
        .sort_values("cal_date")
        .reset_index(drop=True)
    )
    atr = daily["atr_d"].replace(0, np.nan)
    daily["atr_pctile"] = atr.rolling(60, min_periods=20).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False
    )
    daily["pdh_prev"] = daily["pdh"].shift(1)
    daily["pdl_prev"] = daily["pdl"].shift(1)
    # close location vs prior 20d high/low (known at day open: use shift)
    roll_hi = daily["pdh"].shift(1).rolling(20, min_periods=10).max()
    roll_lo = daily["pdl"].shift(1).rolling(20, min_periods=10).min()
    # end-of-day location using today's close vs that band
    daily["close_loc_20"] = (daily["pdc"] - roll_lo) / (roll_hi - roll_lo).replace(0, np.nan)

    # H4 EMA trend proxy at end of each calendar day
    out["h4"] = out["datetime"].dt.floor("4h")
    h4 = (
        out.groupby("h4", as_index=False)
        .agg(c=("close", "last"))
        .sort_values("h4")
    )
    h4["ema20"] = h4["c"].ewm(span=20, adjust=False).mean()
    h4["trend"] = np.where(h4["c"] > h4["ema20"], 1.0, -1.0)
    h4["cal_date"] = h4["h4"].dt.floor("D")
    last_trend = h4.groupby("cal_date")["trend"].last().rename("h4_trend_proxy")
    daily = daily.merge(last_trend, on="cal_date", how="left")

    return out, daily


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock JANUARY_26_CASE_STUDY_v1 first")

    print("prep M15 + daily history...", flush=True)
    raw, daily = _prep_history(pd.read_parquet(DEFAULT_GOLD))

    run_dir = start_run(
        tag="january_26_case_study_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_JANUARY_26_CASE_STUDY_v1.md",
            "case_win": [d.isoformat() for d in CASE_WIN],
            "case_fail": CASE_FAIL.isoformat(),
            "N_CTRL": N_CTRL,
            "seed": SEED,
            "observational": True,
        },
        notes="Jan 26-28 2026 case portrait vs random controls. No strategy.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    # control pool
    pool = daily.loc[
        (daily["cal_date"] >= CTRL_START) & (daily["cal_date"] <= CTRL_END), "cal_date"
    ].to_numpy()
    exclude = set(CASE_WIN + [CASE_FAIL])
    pool = [pd.Timestamp(x) for x in pool if pd.Timestamp(x) not in exclude]
    rng = np.random.default_rng(SEED)
    pick = rng.choice(pool, size=min(N_CTRL, len(pool)), replace=False)

    def _row(sdate: pd.Timestamp) -> dict | None:
        bars = raw.loc[raw["cal_date"] == sdate]
        return _features_for_day(bars, daily, sdate)

    print("features case + control...", flush=True)
    case_rows = []
    for d in CASE_WIN + [CASE_FAIL]:
        r = _row(d)
        if r is None:
            print(f"  WARN missing features {d.date()}", flush=True)
            continue
        r["set"] = "FAIL_CONTRAST" if d == CASE_FAIL else "WIN_CASE"
        case_rows.append(r)

    ctrl_rows = []
    for d in pick:
        r = _row(pd.Timestamp(d))
        if r is None:
            continue
        r["set"] = "CONTROL"
        ctrl_rows.append(r)

    case_df = pd.DataFrame(case_rows)
    ctrl_df = pd.DataFrame(ctrl_rows)
    write_frame(case_df, run_dir / "artifacts" / "case_days_features.csv")
    write_frame(ctrl_df, run_dir / "artifacts" / "control_days_features.csv")
    print(f"  case_n={len(case_df)} ctrl_n={len(ctrl_df)}", flush=True)

    # percentile ranks
    rank_rows = []
    extreme_hits = []
    for feat in FEATURE_COLS:
        if feat not in ctrl_df.columns or ctrl_df[feat].notna().sum() < 20:
            continue
        cref = ctrl_df[feat].dropna().to_numpy(float)
        cmed = float(np.median(cref))
        for _, row in case_df.iterrows():
            v = row[feat]
            if not np.isfinite(v):
                continue
            pct = float((cref <= v).mean() * 100.0)
            rank_rows.append(
                {
                    "session_date": row["session_date"],
                    "set": row["set"],
                    "feature": feat,
                    "value": float(v),
                    "control_median": cmed,
                    "pct_rank_in_control": pct,
                }
            )

    ranks = pd.DataFrame(rank_rows)
    write_frame(ranks, run_dir / "artifacts" / "feature_percentile_ranks.csv")

    # all-three win days extreme same side
    win_dates = {d for d in CASE_WIN}
    agree = []
    for feat in FEATURE_COLS:
        sub = ranks[(ranks["feature"] == feat) & (ranks["set"] == "WIN_CASE")]
        if len(sub) < 3:
            continue
        hi = (sub["pct_rank_in_control"] >= 80).all()
        lo = (sub["pct_rank_in_control"] <= 20).all()
        if hi or lo:
            agree.append(
                {
                    "feature": feat,
                    "side": "HIGH_p80" if hi else "LOW_p20",
                    "mean_pct": float(sub["pct_rank_in_control"].mean()),
                    "values": ";".join(f"{x:.4g}" for x in sub["value"]),
                }
            )
    agree_df = pd.DataFrame(agree)
    write_frame(agree_df, run_dir / "artifacts" / "all_three_extreme_features.csv")

    portrait = "PORTRAIT_FLAG" if len(agree) >= 3 else "PORTRAIT_MIXED"

    # compact summary for win days
    pivot = (
        ranks[ranks["set"] == "WIN_CASE"]
        .pivot_table(index="feature", columns="session_date", values="pct_rank_in_control")
        .reset_index()
    )
    write_frame(pivot, run_dir / "artifacts" / "win_days_pct_rank_pivot.csv")

    diag = {
        "portrait": portrait,
        "n_control": int(len(ctrl_df)),
        "n_extreme_agree_features": int(len(agree)),
        "extreme_features": agree,
        "case_dates_present": [str(x) for x in case_df["session_date"].tolist()],
        "note": "Observational only. Not a trading system.",
    }
    (run_dir / "artifacts" / "case_study_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"portrait={portrait} n_ctrl={len(ctrl_df)} extreme_agree_features={len(agree)}",
        "extreme: " + (", ".join(f"{a['feature']}({a['side']})" for a in agree) if agree else "(none)"),
        f"win days: {[str(d.date()) for d in CASE_WIN]} fail_contrast={CASE_FAIL.date()}",
        "JANUARY_26_CASE_STUDY_v1 observational. No strategy/Challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": portrait,
            "n_control": len(ctrl_df),
            "n_extreme_agree": len(agree),
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("JANUARY 26 CASE STUDY V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
