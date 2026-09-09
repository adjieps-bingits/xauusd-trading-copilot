"""MOMENTUM_CONTROL_STATE_v1 — CONTINUE/DECAY/FLIP given ENV_ON at H1.

docs/HYPOTHESIS_MOMENTUM_CONTROL_STATE_v1.md
Jan 26-29 must NOT set thresholds. Research only.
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
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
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
H = 3
CLASSES = ("CONTINUE", "DECAY", "FLIP")
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_MOMENTUM_CONTROL_STATE_v1.md"
JAN_DATES = {
    pd.Timestamp("2026-01-26", tz="UTC"),
    pd.Timestamp("2026-01-27", tz="UTC"),
    pd.Timestamp("2026-01-28", tz="UTC"),
    pd.Timestamp("2026-01-29", tz="UTC"),
}


def _build_h1(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["h1"] = out["datetime"].dt.floor("h")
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
    atr = h1["atr"].replace(0, np.nan)
    hl = (h1["high"] - h1["low"]).clip(lower=1e-12)
    h1["h1_signed"] = (h1["close"] - h1["open"]) / atr
    h1["h1_eff"] = (h1["close"] - h1["open"]).abs() / hl
    h1["atr_pctile"] = atr.rolling(60, min_periods=20).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False
    )
    # H4 context
    out["h4"] = out["datetime"].dt.floor("4h")
    h4 = (
        out.groupby("h4", as_index=False)
        .agg(close=("close", "last"))
        .sort_values("h4")
    )
    h4["ema20"] = h4["close"].ewm(span=20, adjust=False).mean()
    h4["h4_trend"] = np.where(h4["close"] > h4["ema20"], 1.0, -1.0)
    # map each h1 to last completed h4 (h4 start <= h1)
    h1 = pd.merge_asof(
        h1.sort_values("h1"),
        h4.rename(columns={"h4": "h1"}).sort_values("h1")[["h1", "h4_trend"]],
        on="h1",
        direction="backward",
    )
    # prior UTC day high/low
    out["cal"] = out["datetime"].dt.floor("D")
    daily = out.groupby("cal", as_index=False).agg(pdh=("high", "max"), pdl=("low", "min"))
    daily["pdh_prev"] = daily["pdh"].shift(1)
    daily["pdl_prev"] = daily["pdl"].shift(1)
    h1["cal"] = h1["h1"].dt.floor("D")
    h1 = h1.merge(daily[["cal", "pdh_prev", "pdl_prev"]], on="cal", how="left")
    h1["above_pdh"] = (h1["close"] > h1["pdh_prev"]).astype(float)
    h1["below_pdl"] = (h1["close"] < h1["pdl_prev"]).astype(float)
    h1["hour_utc"] = h1["h1"].dt.hour.astype(float)
    return h1


def _attach_env_target(h1: pd.DataFrame, p70_atr: float | None) -> tuple[pd.DataFrame, float]:
    d = h1.copy()
    s = d["h1_signed"]
    d["signed_sum_3"] = s + s.shift(1) + s.shift(2)
    d["eff_mean_3"] = (d["h1_eff"] + d["h1_eff"].shift(1) + d["h1_eff"].shift(2)) / 3.0
    d["bull_share_3"] = (
        (d["close"] > d["open"]).astype(float)
        + (d["close"].shift(1) > d["open"].shift(1)).astype(float)
        + (d["close"].shift(2) > d["open"].shift(2)).astype(float)
    ) / 3.0

    if p70_atr is None:
        disc_m = (d["h1"] >= DISC_START) & (d["h1"] <= DISC_END) & d["atr_pctile"].notna()
        p70_atr = float(d.loc[disc_m, "atr_pctile"].quantile(0.70))

    d["ENV_BULL"] = (
        (d["atr_pctile"] >= p70_atr) & (d["h4_trend"] == 1.0) & (d["signed_sum_3"] > 0)
    )
    d["ENV_BEAR"] = (
        (d["atr_pctile"] >= p70_atr) & (d["h4_trend"] == -1.0) & (d["signed_sum_3"] < 0)
    )
    d["ENV_ON"] = d["ENV_BULL"] | d["ENV_BEAR"]
    d["env_dir"] = np.where(d["ENV_BULL"], 1.0, np.where(d["ENV_BEAR"], -1.0, np.nan))

    # forward
    c = d["close"].to_numpy(float)
    atr = d["atr"].to_numpy(float)
    n = len(d)
    fwd_signed = np.full(n, np.nan)
    path = np.full(n, np.nan)
    for i in range(n - H):
        if not np.isfinite(atr[i]) or atr[i] <= 0:
            continue
        fwd_signed[i] = (c[i + H] - c[i]) / atr[i]
        path[i] = np.sum(np.abs(np.diff(c[i : i + H + 1]))) / atr[i]
    d["fwd_signed"] = fwd_signed
    d["fwd_path"] = path
    d["fwd_eff"] = np.abs(fwd_signed) / np.maximum(path, 1e-12)
    d["aligned"] = d["fwd_signed"] * d["env_dir"]
    d["align_now"] = d["h1_signed"] * d["env_dir"]

    label = np.array(["DECAY"] * n, dtype=object)
    cont = (d["aligned"] >= 0.50) & (d["fwd_eff"] >= 0.35)
    flip = (d["aligned"] <= -0.50) & (d["fwd_eff"] >= 0.35)
    label[cont.to_numpy()] = "CONTINUE"
    label[flip.to_numpy()] = "FLIP"
    d["control"] = label
    finite = d["ENV_ON"] & d["aligned"].notna() & d["fwd_eff"].notna()
    d["usable"] = finite
    return d, p70_atr


def _persistence_pred(align_now: np.ndarray) -> np.ndarray:
    out = np.array(["DECAY"] * len(align_now), dtype=object)
    out[align_now >= 0.25] = "CONTINUE"
    out[align_now <= -0.25] = "FLIP"
    return out


def _xy(df: pd.DataFrame):
    cols = [
        "h1_signed",
        "h1_eff",
        "signed_sum_3",
        "eff_mean_3",
        "bull_share_3",
        "align_now",
        "atr_pctile",
        "h4_trend",
        "above_pdh",
        "below_pdl",
        "hour_utc",
    ]
    sub = df.loc[df["usable"]].copy()
    m = sub[cols].notna().all(axis=1) & sub["control"].isin(CLASSES)
    sub = sub.loc[m]
    X = sub[cols].to_numpy(float)
    y = sub["control"].to_numpy()
    return X, y, sub, cols


def _fit_predict(Xtr, ytr, Xte, seed=SEED):
    scaler = StandardScaler()
    Xtr_s = scaler.fit_transform(Xtr)
    Xte_s = scaler.transform(Xte)
    clf = LogisticRegression(
        C=1.0, max_iter=2000, class_weight="balanced", solver="lbfgs", random_state=seed
    )
    clf.fit(Xtr_s, ytr)
    return clf.predict(Xte_s), clf, scaler


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock MOMENTUM_CONTROL_STATE_v1 first")

    print("build H1 panel...", flush=True)
    h1 = _build_h1(pd.read_parquet(DEFAULT_GOLD))
    # discovery P70 first
    h1_tmp, p70 = _attach_env_target(h1, None)
    print(f"  frozen P70_ATR={p70:.6f}", flush=True)
    h1, _ = _attach_env_target(h1, p70)

    disc = h1[(h1["h1"] >= DISC_START) & (h1["h1"] <= DISC_END)]
    val = h1[(h1["h1"] >= VAL_START) & (h1["h1"] <= VAL_END)]
    hold = h1[h1["h1"] >= HOLD_START]

    run_dir = start_run(
        tag="momentum_control_state_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_MOMENTUM_CONTROL_STATE_v1.md",
            "P70_ATR": p70,
            "H": H,
            "N_NULL": N_NULL,
            "no_jan_tuning": True,
        },
        notes="Momentum control CONTINUE/DECAY/FLIP. Jan not used for thresholds.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    (run_dir / "artifacts" / "WORKLOG_SNAPSHOT.md").write_text(
        (ROOT / "docs" / "MRIE_AGENT_WORKLOG.md").read_text(encoding="utf-8"), encoding="utf-8"
    )

    env_rate_disc = float(disc["ENV_ON"].mean())
    print(f"  discovery ENV_ON rate={env_rate_disc:.4f}", flush=True)

    def _class_shares(df):
        u = df.loc[df["usable"], "control"]
        vc = u.value_counts(normalize=True)
        return {k: float(vc.get(k, 0.0)) for k in CLASSES}, int(len(u))

    shares_d, n_d = _class_shares(disc)
    shares_v, n_v = _class_shares(val)
    write_frame(
        pd.DataFrame(
            [{"slice": "discovery", **shares_d, "n": n_d}, {"slice": "valid", **shares_v, "n": n_v}]
        ),
        run_dir / "artifacts" / "table_class_shares.csv",
    )

    pathology = False
    reasons = []
    if env_rate_disc < 0.05 or env_rate_disc > 0.80:
        pathology = True
        reasons.append(f"ENV_ON rate {env_rate_disc:.3f} outside [0.05,0.80]")
    for k, v in shares_d.items():
        if n_d > 0 and (v < 0.05 or v > 0.85):
            pathology = True
            reasons.append(f"discovery {k} share {v:.3f} outside [0.05,0.85]")

    if pathology:
        verdict = "NULL_PATHOLOGY"
        lines = [f"verdict={verdict}", *reasons, "Stopped. No silent redefine."]
        write_metrics({"status": "EXPLORATORY", "verdict": verdict, "P70_ATR": p70}, run_dir)
        (run_dir / "artifacts" / "pathology.json").write_text(
            json.dumps({"reasons": reasons, "shares": shares_d, "env_rate": env_rate_disc}, indent=2),
            encoding="utf-8",
        )
        finalize_run(lines, run_dir)
        log_block("MOMENTUM CONTROL STATE V1", lines)
        print(f"run_dir={run_dir}", flush=True)
        return

    Xtr, ytr, disc_sub, feat_cols = _xy(disc)
    Xva, yva, val_sub, _ = _xy(val)
    print(f"  train ENV n={len(ytr)} valid ENV n={len(yva)}", flush=True)

    maj = pd.Series(ytr).mode().iloc[0]
    maj_pred = np.array([maj] * len(yva), dtype=object)
    maj_acc = float(accuracy_score(yva, maj_pred))

    pers_pred = _persistence_pred(val_sub["align_now"].to_numpy(float))
    pers_acc = float(accuracy_score(yva, pers_pred))

    pred, clf, scaler = _fit_predict(Xtr, ytr, Xva)
    acc = float(accuracy_score(yva, pred))
    bacc = float(balanced_accuracy_score(yva, pred))
    cm = confusion_matrix(yva, pred, labels=list(CLASSES))
    write_frame(
        pd.DataFrame(cm, index=CLASSES, columns=CLASSES).reset_index().rename(columns={"index": "true"}),
        run_dir / "artifacts" / "confusion_valid.csv",
    )
    pr, rc, f1, sup = precision_recall_fscore_support(
        yva, pred, labels=list(CLASSES), zero_division=0
    )
    cls_tbl = pd.DataFrame(
        {"control": CLASSES, "precision": pr, "recall": rc, "f1": f1, "support": sup}
    )
    write_frame(cls_tbl, run_dir / "artifacts" / "table_precision_recall_valid.csv")

    # conditional probs
    p_cont = float(np.mean(yva[pred == "CONTINUE"] == "CONTINUE")) if np.any(pred == "CONTINUE") else np.nan
    p_flip = float(np.mean(yva[pred == "FLIP"] == "FLIP")) if np.any(pred == "FLIP") else np.nan

    print("null shuffle...", flush=True)
    rng = np.random.default_rng(SEED)
    null_acc = []
    for i in range(N_NULL):
        p_n, _, _ = _fit_predict(Xtr, rng.permutation(ytr), Xva, seed=SEED + i)
        null_acc.append(float(accuracy_score(yva, p_n)))
    null_acc = np.asarray(null_acc, float)
    emp_p = float((null_acc >= acc).mean())
    write_frame(pd.DataFrame({"acc_null": null_acc}), run_dir / "artifacts" / "null_acc_valid.csv")

    # year stability soft: leave-one-year on discovery
    year_rows = []
    years = disc_sub["h1"].dt.year
    for y in sorted(years.unique()):
        te = years == y
        if int(te.sum()) < 50:
            continue
        tr = ~te
        if int(tr.sum()) < 100:
            continue
        py, _, _ = _fit_predict(Xtr[tr], ytr[tr], Xtr[te])
        year_rows.append(
            {
                "year": int(y),
                "n": int(te.sum()),
                "acc": float(accuracy_score(ytr[te], py)),
                "bacc": float(balanced_accuracy_score(ytr[te], py)),
                "maj": float(np.mean(ytr[te] == pd.Series(ytr[tr]).mode().iloc[0])),
            }
        )
    write_frame(pd.DataFrame(year_rows), run_dir / "artifacts" / "table_year_loo_discovery.csv")
    year_ok = True
    if year_rows:
        year_ok = all(r["bacc"] >= r["maj"] - 1e-9 for r in year_rows)

    # Jan projection AFTER eval
    jan = h1[h1["h1"].dt.floor("D").isin(JAN_DATES) & h1["usable"]].copy()
    jan_out = []
    if len(jan):
        Xj = jan[feat_cols].to_numpy(float)
        m = np.isfinite(Xj).all(axis=1)
        jan = jan.loc[m]
        Xj = Xj[m]
        if len(jan):
            Xs = scaler.transform(Xj)
            pj = clf.predict(Xs)
            jan_out = jan.assign(pred_control=pj)[
                ["h1", "env_dir", "align_now", "aligned", "fwd_eff", "control", "pred_control"]
            ]
            write_frame(jan_out, run_dir / "artifacts" / "jan_2026_projection.csv")

    if acc > maj_acc and acc > pers_acc and emp_p < ALPHA and year_ok:
        verdict = "CANDIDATE"
    elif acc > maj_acc and emp_p < ALPHA:
        verdict = "WEAK"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "P70_ATR": p70,
        "env_rate_discovery": env_rate_disc,
        "class_shares_discovery": shares_d,
        "class_shares_valid": shares_v,
        "n_train": int(len(ytr)),
        "n_valid": int(len(yva)),
        "acc_valid": acc,
        "bacc_valid": bacc,
        "majority_acc": maj_acc,
        "majority_class": maj,
        "persistence_acc": pers_acc,
        "emp_p": emp_p,
        "null_mean": float(np.mean(null_acc)),
        "P_true_CONTINUE_given_pred_CONTINUE": p_cont,
        "P_true_FLIP_given_pred_FLIP": p_flip,
        "year_loo": year_rows,
        "year_ok": year_ok,
        "jan_projection_rows": int(len(jan_out)) if hasattr(jan_out, "__len__") else 0,
    }
    (run_dir / "artifacts" / "control_state_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} acc={acc:.4f} bacc={bacc:.4f}",
        f"maj_acc={maj_acc:.4f} ({maj}) pers_acc={pers_acc:.4f} P70_ATR={p70:.4f}",
        f"P(CONTINUE|predC)={p_cont} P(FLIP|predF)={p_flip}",
        f"shares_disc={shares_d} n_train={len(ytr)} n_valid={len(yva)} year_ok={year_ok}",
        "MOMENTUM_CONTROL_STATE_v1 locked. No entry. Jan not used for thresholds.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "acc_valid": acc,
            "majority_acc": maj_acc,
            "persistence_acc": pers_acc,
            "P_continue_precision": p_cont,
            "P_flip_precision": p_flip,
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("MOMENTUM CONTROL STATE V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
