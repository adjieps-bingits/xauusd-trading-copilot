"""REGIME_INTRADAY_TRANSITION_v1 — MRIE v2: morning 3h → remainder-day regime.

docs/HYPOTHESIS_REGIME_INTRADAY_TRANSITION_v1.md
No entry / Challenge.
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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
from sklearn.preprocessing import StandardScaler

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log_block
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

DISC_START = pd.Timestamp("2020-01-01", tz="UTC")
DISC_END = pd.Timestamp("2024-12-31 23:59:59", tz="UTC")
VAL_START = pd.Timestamp("2025-01-01", tz="UTC")
VAL_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
HOLD_START = pd.Timestamp("2026-01-01", tz="UTC")
SEED = 42
N_NULL = 100
ALPHA = 0.01
PRIMARY = ("CHAOS", "REVERSAL", "TREND_BULL", "TREND_BEAR", "QUIET")
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_REGIME_INTRADAY_TRANSITION_v1.md"
MIN_MORN_BARS = 10
MIN_REM_BARS = 20


def _window_stats(g: pd.DataFrame) -> dict:
    if g.empty:
        return {}
    o = float(g["open"].iloc[0])
    h = float(g["high"].max())
    l = float(g["low"].min())
    c = float(g["close"].iloc[-1])
    atr = float(g["atr"].mean())
    if not np.isfinite(atr) or atr <= 0:
        return {}
    hl = max(h - l, 1e-12)
    body = (g["close"] - g["open"]).abs()
    rng_bar = (g["high"] - g["low"]).clip(lower=1e-12)
    return {
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "atr": atr,
        "n": int(len(g)),
        "rng": (h - l) / atr,
        "signed": (c - o) / atr,
        "eff": abs(c - o) / hl,
        "bull_share": float((g["close"] > g["open"]).mean()),
        "body_ratio": float((body / rng_bar).mean()),
    }


def _label_remainder(rng, signed, eff, morn_signed) -> str:
    if np.isfinite(rng) and np.isfinite(eff) and rng >= 2.0 and eff < 0.30:
        return "CHAOS"
    if (
        np.isfinite(signed)
        and np.isfinite(morn_signed)
        and np.sign(signed) != 0
        and np.sign(morn_signed) != 0
        and np.sign(signed) != np.sign(morn_signed)
        and abs(signed) >= 0.80
        and abs(morn_signed) >= 0.50
    ):
        return "REVERSAL"
    if np.isfinite(signed) and np.isfinite(eff) and signed >= 0.80 and eff >= 0.45:
        return "TREND_BULL"
    if np.isfinite(signed) and np.isfinite(eff) and signed <= -0.80 and eff >= 0.45:
        return "TREND_BEAR"
    if np.isfinite(rng) and np.isfinite(signed) and rng < 1.50 and abs(signed) < 0.50:
        return "QUIET"
    return "MIXED"


def _build_days(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    # prior UTC calendar day high/low for break flags
    out["cal_date"] = out["datetime"].dt.floor("D")
    daily = (
        out.groupby("cal_date", as_index=False)
        .agg(pdh=("high", "max"), pdl=("low", "min"), pdo=("open", "first"), pdc=("close", "last"), atr_d=("atr", "mean"))
        .sort_values("cal_date")
    )
    atr = daily["atr_d"]
    hl = (daily["pdh"] - daily["pdl"]).clip(lower=1e-12)
    daily["prev_rng"] = ((daily["pdh"] - daily["pdl"]) / atr.replace(0, np.nan)).shift(1)
    daily["prev_signed"] = ((daily["pdc"] - daily["pdo"]) / atr.replace(0, np.nan)).shift(1)
    daily["prev_eff"] = ((daily["pdc"] - daily["pdo"]).abs() / hl).shift(1)
    daily["prev_atr_pctile"] = (
        atr.rolling(60, min_periods=20)
        .apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False)
        .shift(1)
    )
    ema20 = daily["pdc"].ewm(span=20, adjust=False).mean()
    ema50 = daily["pdc"].ewm(span=50, adjust=False).mean()
    daily["prev_trend_ema"] = np.where(ema20 > ema50, 1.0, -1.0)
    daily["prev_trend_ema"] = daily["prev_trend_ema"].shift(1)
    daily["pdh_prev"] = daily["pdh"].shift(1)
    daily["pdl_prev"] = daily["pdl"].shift(1)

    # trading day key = UTC date of the session (00:00 UTC start)
    out["session_date"] = out["datetime"].dt.floor("D")
    hour = out["datetime"].dt.hour + out["datetime"].dt.minute / 60.0
    out["in_morn"] = (hour >= 0.0) & (hour < 3.0)
    out["in_rem"] = (hour >= 3.0) & (hour < 14.0)

    rows = []
    for sdate, g in out.groupby("session_date"):
        gm = g.loc[g["in_morn"]]
        gr = g.loc[g["in_rem"]]
        if len(gm) < MIN_MORN_BARS or len(gr) < MIN_REM_BARS:
            continue
        ms = _window_stats(gm)
        rs = _window_stats(gr)
        if not ms or not rs:
            continue
        meta = daily.loc[daily["cal_date"] == sdate]
        if meta.empty:
            continue
        meta = meta.iloc[0]
        pdh_p, pdl_p = meta["pdh_prev"], meta["pdl_prev"]
        break_pdh = 1.0 if np.isfinite(pdh_p) and ms["h"] >= float(pdh_p) else 0.0
        break_pdl = 1.0 if np.isfinite(pdl_p) and ms["l"] <= float(pdl_p) else 0.0
        regime = _label_remainder(rs["rng"], rs["signed"], rs["eff"], ms["signed"])
        rows.append(
            {
                "session_date": sdate,
                "regime": regime,
                "morn_rng": ms["rng"],
                "morn_signed": ms["signed"],
                "morn_eff": ms["eff"],
                "morn_bull_share": ms["bull_share"],
                "morn_body_ratio": ms["body_ratio"],
                "morn_n": ms["n"],
                "rem_rng": rs["rng"],
                "rem_signed": rs["signed"],
                "rem_eff": rs["eff"],
                "rem_n": rs["n"],
                "break_pdh": break_pdh,
                "break_pdl": break_pdl,
                "prev_rng": meta["prev_rng"],
                "prev_signed": meta["prev_signed"],
                "prev_eff": meta["prev_eff"],
                "prev_atr_pctile": meta["prev_atr_pctile"],
                "prev_trend_ema": meta["prev_trend_ema"],
                "dow": int(pd.Timestamp(sdate).dayofweek),
            }
        )
    return pd.DataFrame(rows)


def _xy(df: pd.DataFrame):
    cols_cont = [
        "morn_rng",
        "morn_signed",
        "morn_eff",
        "morn_bull_share",
        "morn_body_ratio",
        "break_pdh",
        "break_pdl",
        "prev_rng",
        "prev_signed",
        "prev_eff",
        "prev_atr_pctile",
        "prev_trend_ema",
    ]
    m = df["regime"].isin(PRIMARY) & df[cols_cont + ["dow"]].notna().all(axis=1)
    sub = df.loc[m].copy()
    cont = sub[cols_cont].to_numpy(float)
    dow = sub["dow"].to_numpy(int)
    oh = np.zeros((len(sub), 7), dtype=float)
    oh[np.arange(len(sub)), dow] = 1.0
    X = np.hstack([cont, oh])
    y = sub["regime"].to_numpy()
    return X, y, sub


def _fit_predict(Xtr, ytr, Xte, seed: int = SEED):
    scaler = StandardScaler()
    Xtr_s = scaler.fit_transform(Xtr)
    Xte_s = scaler.transform(Xte)
    clf = LogisticRegression(
        C=1.0,
        max_iter=2000,
        class_weight="balanced",
        solver="lbfgs",
        random_state=seed,
    )
    clf.fit(Xtr_s, ytr)
    return clf.predict(Xte_s), clf


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock REGIME_INTRADAY_TRANSITION_v1 first")

    print("build morning/remainder day panel...", flush=True)
    days = _build_days(pd.read_parquet(DEFAULT_GOLD))
    days["session_date"] = pd.to_datetime(days["session_date"], utc=True)

    disc = days[(days["session_date"] >= DISC_START) & (days["session_date"] <= DISC_END)].copy()
    val = days[(days["session_date"] >= VAL_START) & (days["session_date"] <= VAL_END)].copy()
    hold = days[days["session_date"] >= HOLD_START].copy()

    run_dir = start_run(
        tag="regime_intraday_transition_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_REGIME_INTRADAY_TRANSITION_v1.md",
            "worklog": "docs/MRIE_AGENT_WORKLOG.md",
            "morning_utc": "00:00-03:00",
            "remainder_utc": "03:00-14:00",
            "N_NULL": N_NULL,
            "no_entry": True,
        },
        notes="MRIE v2 morning→remainder regime. No entry/Challenge.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    (run_dir / "artifacts" / "WORKLOG_SNAPSHOT.md").write_text(
        (ROOT / "docs" / "MRIE_AGENT_WORKLOG.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    def _rates(df, name):
        vc = df["regime"].value_counts()
        return [{"slice": name, "regime": k, "n": int(v), "share": float(v / len(df))} for k, v in vc.items()]

    write_frame(
        pd.DataFrame(_rates(disc, "discovery") + _rates(val, "valid_2025") + _rates(hold, "holdout_2026")),
        run_dir / "artifacts" / "table_regime_rates.csv",
    )
    write_frame(days, run_dir / "artifacts" / "session_days.csv")

    Xtr, ytr, _ = _xy(disc)
    Xva, yva, val_sub = _xy(val)
    Xho, yho, _ = _xy(hold)
    print(f"  train n={len(ytr)} valid n={len(yva)} hold n={len(yho)}", flush=True)
    if len(ytr) < 100 or len(yva) < 40:
        raise SystemExit(f"too few rows train={len(ytr)} valid={len(yva)}")

    maj = pd.Series(ytr).mode().iloc[0]
    maj_acc = float(np.mean(yva == maj))
    pred, _ = _fit_predict(Xtr, ytr, Xva)
    acc = float(accuracy_score(yva, pred))
    bacc = float(balanced_accuracy_score(yva, pred))
    labels_sorted = [c for c in PRIMARY if c in set(yva) | set(pred)]
    cm = confusion_matrix(yva, pred, labels=list(PRIMARY))
    write_frame(
        pd.DataFrame(cm, index=PRIMARY, columns=PRIMARY).reset_index().rename(columns={"index": "true"}),
        run_dir / "artifacts" / "confusion_valid.csv",
    )

    print("null shuffle...", flush=True)
    rng = np.random.default_rng(SEED)
    null_acc = []
    for i in range(N_NULL):
        p_n, _ = _fit_predict(Xtr, rng.permutation(ytr), Xva, seed=SEED + i)
        null_acc.append(float(accuracy_score(yva, p_n)))
    null_acc = np.asarray(null_acc, float)
    emp_p = float((null_acc >= acc).mean())
    write_frame(pd.DataFrame({"acc_null": null_acc}), run_dir / "artifacts" / "null_acc_valid.csv")

    hold_acc = hold_bacc = None
    if len(yho) >= 20:
        ph, _ = _fit_predict(Xtr, ytr, Xho)
        hold_acc = float(accuracy_score(yho, ph))
        hold_bacc = float(balanced_accuracy_score(yho, ph))

    sanity = (
        disc[disc["regime"].isin(PRIMARY)]
        .groupby("regime")[["rem_rng", "rem_signed", "rem_eff", "morn_signed"]]
        .mean()
        .reset_index()
    )
    write_frame(sanity, run_dir / "artifacts" / "table_label_sanity_means.csv")

    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA and acc > maj_acc:
        verdict = "WEAK" if bacc <= max(maj_acc, 0.25) else "CANDIDATE"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "emp_p": emp_p,
        "acc_valid": acc,
        "balanced_acc_valid": bacc,
        "majority_baseline_valid": maj_acc,
        "majority_class": maj,
        "n_train": int(len(ytr)),
        "n_valid": int(len(yva)),
        "n_hold": int(len(yho)),
        "hold_acc": hold_acc,
        "hold_balanced_acc": hold_bacc,
        "null_mean_acc": float(np.mean(null_acc)),
        "null_p95_acc": float(np.quantile(null_acc, 0.95)),
        "base_rates_valid": val_sub["regime"].value_counts(normalize=True).to_dict(),
        "note": "MRIE v2 intradaday transition; not v1 retune",
    }
    (run_dir / "artifacts" / "regime_intraday_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} acc_valid={acc:.4f} bacc={bacc:.4f} maj_base={maj_acc:.4f}",
        f"n_train={len(ytr)} n_valid={len(yva)} hold_acc={hold_acc} hold_bacc={hold_bacc}",
        f"null_mean={float(np.mean(null_acc)):.4f} null_p95={float(np.quantile(null_acc, 0.95)):.4f}",
        "MRIE v2 morning→remainder locked. No entry/Challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "acc_valid": acc,
            "balanced_acc_valid": bacc,
            "majority_baseline": maj_acc,
            "hold_acc": hold_acc,
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("REGIME INTRADAY TRANSITION V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
