"""REGIME_DISCOVERY_v1 — MRIE Phase 1: ex-ante regime classification vs label-shuffle null.

docs/HYPOTHESIS_REGIME_DISCOVERY_v1.md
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
PRIMARY = ("CHAOS", "REVERSAL", "TREND_BULL", "TREND_BEAR", "RANGE")
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_REGIME_DISCOVERY_v1.md"


def _daily_panel(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["date"] = out["datetime"].dt.floor("D")
    day = (
        out.groupby("date", as_index=False)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            atr_d=("atr", "mean"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    eps = 1e-12
    hl = (day["high"] - day["low"]).clip(lower=eps)
    atr = day["atr_d"].replace(0, np.nan)
    day["rng"] = (day["high"] - day["low"]) / atr
    day["signed"] = (day["close"] - day["open"]) / atr
    day["eff"] = (day["close"] - day["open"]).abs() / hl
    day["atr_pctile"] = (
        day["atr_d"]
        .rolling(60, min_periods=20)
        .apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False)
    )
    ema20 = day["close"].ewm(span=20, adjust=False).mean()
    ema50 = day["close"].ewm(span=50, adjust=False).mean()
    day["trend_ema"] = np.where(ema20 > ema50, 1.0, -1.0)
    return day


def _label_row(rng, signed, eff, signed_prev) -> str:
    if np.isfinite(rng) and np.isfinite(eff) and rng >= 2.5 and eff < 0.30:
        return "CHAOS"
    if (
        np.isfinite(signed)
        and np.isfinite(signed_prev)
        and np.sign(signed) != np.sign(signed_prev)
        and abs(signed) >= 1.0
        and abs(signed_prev) >= 0.8
        and np.sign(signed) != 0
        and np.sign(signed_prev) != 0
    ):
        return "REVERSAL"
    if np.isfinite(signed) and np.isfinite(eff) and signed >= 1.0 and eff >= 0.50:
        return "TREND_BULL"
    if np.isfinite(signed) and np.isfinite(eff) and signed <= -1.0 and eff >= 0.50:
        return "TREND_BEAR"
    if np.isfinite(rng) and np.isfinite(signed) and rng < 1.25 and abs(signed) < 0.60:
        return "RANGE"
    return "MIXED"


def _attach_labels(day: pd.DataFrame) -> pd.DataFrame:
    d = day.copy()
    sp = d["signed"].shift(1)
    labels = [
        _label_row(r, s, e, spv)
        for r, s, e, spv in zip(d["rng"], d["signed"], d["eff"], sp)
    ]
    d["regime"] = labels
    # ex-ante features = prior day
    d["prev_rng"] = d["rng"].shift(1)
    d["prev_signed"] = d["signed"].shift(1)
    d["prev_eff"] = d["eff"].shift(1)
    d["prev_atr_pctile"] = d["atr_pctile"].shift(1)
    d["prev5_signed_sum"] = d["signed"].shift(1).rolling(5).sum()
    d["prev_trend_ema"] = d["trend_ema"].shift(1)
    d["dow"] = d["date"].dt.dayofweek
    return d


def _xy(df: pd.DataFrame):
    cols = [
        "prev_rng",
        "prev_signed",
        "prev_eff",
        "prev_atr_pctile",
        "prev5_signed_sum",
        "prev_trend_ema",
        "dow",
    ]
    m = df["regime"].isin(PRIMARY) & df[cols].notna().all(axis=1)
    sub = df.loc[m].copy()
    X = sub[cols].to_numpy(float)
    # one-hot dow 0-6
    dow = sub["dow"].to_numpy(int)
    oh = np.zeros((len(sub), 7), dtype=float)
    oh[np.arange(len(sub)), dow] = 1.0
    # drop raw dow col from continuous — rebuild
    cont = sub[
        ["prev_rng", "prev_signed", "prev_eff", "prev_atr_pctile", "prev5_signed_sum", "prev_trend_ema"]
    ].to_numpy(float)
    X = np.hstack([cont, oh])
    y = sub["regime"].to_numpy()
    return X, y, sub


def _fit_predict(Xtr, ytr, Xte, seed: int = SEED):
    scaler = StandardScaler()
    Xtr_s = scaler.fit_transform(Xtr)
    Xte_s = scaler.transform(Xte)
    # sklearn>=1.8: multi_class removed; multinomial is default for multiclass + lbfgs
    clf = LogisticRegression(
        C=1.0,
        max_iter=2000,
        class_weight="balanced",
        solver="lbfgs",
        random_state=seed,
    )
    clf.fit(Xtr_s, ytr)
    pred = clf.predict(Xte_s)
    return pred, clf


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock REGIME_DISCOVERY_v1 first")

    print("daily panel + labels...", flush=True)
    day = _attach_labels(_daily_panel(pd.read_parquet(DEFAULT_GOLD)))
    day["date"] = pd.to_datetime(day["date"], utc=True)

    disc = day[(day["date"] >= DISC_START) & (day["date"] <= DISC_END)].copy()
    val = day[(day["date"] >= VAL_START) & (day["date"] <= VAL_END)].copy()
    hold = day[day["date"] >= HOLD_START].copy()

    run_dir = start_run(
        tag="regime_discovery_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_REGIME_DISCOVERY_v1.md",
            "charter": "docs/MRIE_v1_CHARTER.md",
            "splits": "disc2020-24 / val2025 / hold2026",
            "classifier": "LogReg C=1 balanced",
            "N_NULL": N_NULL,
            "no_entry": True,
        },
        notes="MRIE Phase1 regime discovery. No entry/Challenge.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    # base rates
    def _rates(df, name):
        vc = df["regime"].value_counts(dropna=False)
        rows = [{"slice": name, "regime": k, "n": int(v), "share": float(v / len(df))} for k, v in vc.items()]
        return rows

    rates = _rates(disc, "discovery") + _rates(val, "valid_2025") + _rates(hold, "holdout_2026")
    write_frame(pd.DataFrame(rates), run_dir / "artifacts" / "table_regime_rates.csv")
    write_frame(day, run_dir / "artifacts" / "daily_regimes_all.csv")

    Xtr, ytr, disc_sub = _xy(disc)
    Xva, yva, val_sub = _xy(val)
    Xho, yho, hold_sub = _xy(hold)
    print(f"  train n={len(ytr)} valid n={len(yva)} hold n={len(yho)}", flush=True)

    if len(ytr) < 100 or len(yva) < 50:
        raise SystemExit(f"too few labeled rows train={len(ytr)} valid={len(yva)}")

    maj = pd.Series(ytr).mode().iloc[0]
    maj_acc = float(np.mean(yva == maj))

    pred, _ = _fit_predict(Xtr, ytr, Xva)
    acc = float(accuracy_score(yva, pred))
    bacc = float(balanced_accuracy_score(yva, pred))
    labels_sorted = sorted(PRIMARY)
    cm = confusion_matrix(yva, pred, labels=labels_sorted)
    cm_df = pd.DataFrame(cm, index=labels_sorted, columns=labels_sorted)
    write_frame(cm_df.reset_index().rename(columns={"index": "true"}), run_dir / "artifacts" / "confusion_valid.csv")

    print("null shuffle train labels...", flush=True)
    rng = np.random.default_rng(SEED)
    null_acc = []
    for i in range(N_NULL):
        y_shuf = rng.permutation(ytr)
        p_n, _ = _fit_predict(Xtr, y_shuf, Xva, seed=SEED + i)
        null_acc.append(float(accuracy_score(yva, p_n)))
    null_acc = np.asarray(null_acc, dtype=float)
    emp_p = float((null_acc >= acc).mean())
    write_frame(pd.DataFrame({"acc_null": null_acc}), run_dir / "artifacts" / "null_acc_valid.csv")

    hold_acc = hold_bacc = None
    if len(yho) >= 20:
        pred_h, _ = _fit_predict(Xtr, ytr, Xho)
        hold_acc = float(accuracy_score(yho, pred_h))
        hold_bacc = float(balanced_accuracy_score(yho, pred_h))

    # sanity means by regime (discovery)
    sanity = (
        disc[disc["regime"].isin(PRIMARY)]
        .groupby("regime")[["rng", "signed", "eff"]]
        .mean()
        .reset_index()
    )
    write_frame(sanity, run_dir / "artifacts" / "table_label_sanity_means.csv")

    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA and acc > maj_acc:
        # weak if balanced acc not clearly above chance-ish 1/5
        if bacc <= max(maj_acc, 0.25):
            verdict = "WEAK"
        else:
            verdict = "CANDIDATE"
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
    }
    (run_dir / "artifacts" / "regime_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} acc_valid={acc:.4f} bacc={bacc:.4f} maj_base={maj_acc:.4f}",
        f"n_train={len(ytr)} n_valid={len(yva)} hold_acc={hold_acc} hold_bacc={hold_bacc}",
        f"null_mean_acc={float(np.mean(null_acc)):.4f} null_p95={float(np.quantile(null_acc, 0.95)):.4f}",
        "MRIE Phase1 locked. No entry / Challenge.",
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
    log_block("REGIME DISCOVERY V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
