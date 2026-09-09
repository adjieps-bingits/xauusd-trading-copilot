"""TDF_EXECUTION_v1 — H4/H1/M15 continuation + structural SL vs SL-off & random.

docs/HYPOTHESIS_TDF_EXECUTION_v1.md
SOP: docs/TRADE_DECISION_FRAMEWORK_v1_SOP.md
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

DISC_START = pd.Timestamp("2020-01-01", tz="UTC")
DISC_END = pd.Timestamp("2024-12-31 23:59:59", tz="UTC")
VAL_START = pd.Timestamp("2025-01-01", tz="UTC")
VAL_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
Y2024_START = pd.Timestamp("2024-01-01", tz="UTC")
SEED = 42
N_NULL = 100
ALPHA = 0.01
MAX_HOLD = 16
HALF_SPREAD = 0.05
SLIP = 0.05
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_TDF_EXECUTION_v1.md"


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["h1"] = out["datetime"].dt.floor("h")
    out["h4"] = out["datetime"].dt.floor("4h")

    h4 = out.groupby("h4", as_index=False).agg(c=("close", "last")).sort_values("h4")
    h4["ema20"] = h4["c"].ewm(span=20, adjust=False).mean()
    h4["h4_bull"] = (h4["c"] > h4["ema20"]).astype(float)
    out = pd.merge_asof(
        out.sort_values("datetime"),
        h4.rename(columns={"h4": "datetime"})[["datetime", "h4_bull"]].sort_values("datetime"),
        on="datetime",
        direction="backward",
    )

    h1 = (
        out.groupby("h1", as_index=False)
        .agg(o=("open", "first"), c=("close", "last"), atr=("atr", "mean"))
        .sort_values("h1")
    )
    h1["h1_signed"] = (h1["c"] - h1["o"]) / h1["atr"].replace(0, np.nan)
    h1["signed_sum_3"] = h1["h1_signed"] + h1["h1_signed"].shift(1) + h1["h1_signed"].shift(2)
    out = pd.merge_asof(
        out.sort_values("datetime"),
        h1.rename(columns={"h1": "datetime"})[["datetime", "signed_sum_3"]].sort_values("datetime"),
        on="datetime",
        direction="backward",
    )
    return out.reset_index(drop=True)


def _signals(df: pd.DataFrame) -> list[dict]:
    o = df["open"].to_numpy(float)
    h = df["high"].to_numpy(float)
    l = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    h4b = df["h4_bull"].to_numpy(float)
    s3 = df["signed_sum_3"].to_numpy(float)
    n = len(df)
    sigs = []
    for t in range(3, n - MAX_HOLD - 2):
        if not np.isfinite(atr[t]) or atr[t] <= 0:
            continue
        if not np.isfinite(h4b[t]) or not np.isfinite(s3[t]):
            continue
        # long
        if h4b[t] == 1.0 and s3[t] > 0:
            pull = any(c[t - k] < o[t - k] for k in (1, 2, 3))
            trig = c[t] > o[t] and c[t] > h[t - 1]
            if pull and trig and (h[t] - l[t]) / atr[t] >= 0.15:
                sl = float(np.min(l[t - 2 : t + 1]))
                sigs.append({"i": t, "side": 1, "sl_raw": sl})
                continue
        # short
        if h4b[t] == 0.0 and s3[t] < 0:
            pull = any(c[t - k] > o[t - k] for k in (1, 2, 3))
            trig = c[t] < o[t] and c[t] < l[t - 1]
            if pull and trig and (h[t] - l[t]) / atr[t] >= 0.15:
                sl = float(np.max(h[t - 2 : t + 1]))
                sigs.append({"i": t, "side": -1, "sl_raw": sl})
    return sigs


def _simulate(
    df: pd.DataFrame,
    sigs: list[dict],
    sl_on: bool,
) -> list[dict]:
    o = df["open"].to_numpy(float)
    h = df["high"].to_numpy(float)
    l = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    dt = df["datetime"].to_numpy()
    trades = []
    busy = -1
    adv_in = HALF_SPREAD + SLIP
    adv_out = HALF_SPREAD + SLIP
    for s in sigs:
        t = int(s["i"])
        if t <= busy or t + 1 >= len(df):
            continue
        side = int(s["side"])
        entry_i = t + 1
        if side > 0:
            entry = float(o[entry_i]) + adv_in
            sl = float(s["sl_raw"])
            risk = entry - sl
        else:
            entry = float(o[entry_i]) - adv_in
            sl = float(s["sl_raw"])
            risk = sl - entry
        if not np.isfinite(risk) or risk <= 0:
            continue
        ra = risk / atr[t]
        if ra < 0.2 or ra > 3.0:
            continue
        tp = entry + side * 2.0 * risk
        exit_px = None
        exit_i = None
        reason = "time"
        end = min(entry_i + MAX_HOLD, len(df) - 1)
        for k in range(entry_i, end + 1):
            if sl_on:
                if side > 0:
                    hit_sl = l[k] <= sl
                    hit_tp = h[k] >= tp
                    if hit_sl and hit_tp:
                        exit_px, reason, exit_i = sl - adv_out, "sl", k
                        break
                    if hit_sl:
                        exit_px, reason, exit_i = sl - adv_out, "sl", k
                        break
                    if hit_tp:
                        exit_px, reason, exit_i = tp - adv_out, "tp", k
                        break
                else:
                    hit_sl = h[k] >= sl
                    hit_tp = l[k] <= tp
                    if hit_sl and hit_tp:
                        exit_px, reason, exit_i = sl + adv_out, "sl", k
                        break
                    if hit_sl:
                        exit_px, reason, exit_i = sl + adv_out, "sl", k
                        break
                    if hit_tp:
                        exit_px, reason, exit_i = tp + adv_out, "tp", k
                        break
            else:
                # SL off: TP only
                if side > 0 and h[k] >= tp:
                    exit_px, reason, exit_i = tp - adv_out, "tp", k
                    break
                if side < 0 and l[k] <= tp:
                    exit_px, reason, exit_i = tp + adv_out, "tp", k
                    break
        if exit_px is None:
            exit_i = end
            exit_px = float(c[exit_i]) - side * adv_out
            reason = "time"
        pnl = (exit_px - entry) * side
        r_net = pnl / risk
        trades.append(
            {
                "signal_i": t,
                "entry_i": entry_i,
                "exit_i": exit_i,
                "side": side,
                "r_net": float(r_net),
                "reason": reason,
                "sl_on": sl_on,
                "datetime": pd.Timestamp(dt[t]),
            }
        )
        busy = int(exit_i)
    return trades


def _stats(trades: list[dict]) -> dict:
    if not trades:
        return {"n": 0, "mean_r": 0.0, "sum_r": 0.0, "max_dd_r": 0.0, "wr": np.nan, "pf": np.nan}
    r = np.array([t["r_net"] for t in trades], float)
    eq = np.cumsum(r)
    dd = eq - np.maximum.accumulate(eq)
    wins, losses = r[r > 0].sum(), r[r < 0].sum()
    return {
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "sum_r": float(r.sum()),
        "max_dd_r": float(dd.min()) if len(dd) else 0.0,
        "wr": float((r > 0).mean()),
        "pf": float(wins / abs(losses)) if losses < 0 else np.nan,
    }


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock TDF_EXECUTION_v1 first")

    print("prep + signals...", flush=True)
    df = _prep(pd.read_parquet(DEFAULT_GOLD))
    all_sigs = _signals(df)
    print(f"  raw signals={len(all_sigs)}", flush=True)

    def _mask_sigs(lo, hi):
        return [s for s in all_sigs if lo <= df["datetime"].iloc[s["i"]] <= hi]

    sig_disc = _mask_sigs(DISC_START, DISC_END)
    sig_2024 = _mask_sigs(Y2024_START, DISC_END)
    sig_val = _mask_sigs(VAL_START, VAL_END)

    run_dir = start_run(
        tag="tdf_execution_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_TDF_EXECUTION_v1.md",
            "sop": "docs/TRADE_DECISION_FRAMEWORK_v1_SOP.md",
            "MAX_HOLD": MAX_HOLD,
            "N_NULL": N_NULL,
            "no_jan_tune": True,
        },
        notes="TDF H4/H1/M15 + structural SL vs SL-off & random. No Challenge.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")
    (run_dir / "artifacts" / "SOP_SNAPSHOT.md").write_text(
        (ROOT / "docs" / "TRADE_DECISION_FRAMEWORK_v1_SOP.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    print("walk SL_ON / SL_OFF...", flush=True)
    tr_on_val = _simulate(df, sig_val, True)
    tr_off_val = _simulate(df, sig_val, False)
    tr_on_2024 = _simulate(df, sig_2024, True)
    st_on = _stats(tr_on_val)
    st_off = _stats(tr_off_val)
    st_2024 = _stats(tr_on_2024)
    write_frame(pd.DataFrame(tr_on_val), run_dir / "artifacts" / "trades_sl_on_valid.csv")
    write_frame(pd.DataFrame(tr_off_val), run_dir / "artifacts" / "trades_sl_off_valid.csv")

    print("null random...", flush=True)
    rng = np.random.default_rng(SEED)
    elig = np.where(
        (df["datetime"] >= VAL_START)
        & (df["datetime"] <= VAL_END)
        & df["atr"].notna()
        & df["h4_bull"].notna()
        & df["signed_sum_3"].notna()
    )[0]
    elig = elig[(elig >= 3) & (elig < len(df) - MAX_HOLD - 2)]
    n_sig = len(sig_val)
    null_means = []
    for _ in range(N_NULL):
        pick = rng.choice(elig, size=min(n_sig, len(elig)), replace=False)
        fake = []
        for i in pick:
            # random side from H4 for fairness of SL engine
            side = 1 if df["h4_bull"].iloc[int(i)] == 1.0 else -1
            if side > 0:
                sl = float(np.min(df["low"].iloc[int(i) - 2 : int(i) + 1]))
            else:
                sl = float(np.max(df["high"].iloc[int(i) - 2 : int(i) + 1]))
            fake.append({"i": int(i), "side": side, "sl_raw": sl})
        null_means.append(_stats(_simulate(df, fake, True))["mean_r"])
    null_means = np.asarray(null_means, float)
    emp_p = float((null_means >= st_on["mean_r"]).mean()) if len(null_means) else np.nan
    write_frame(pd.DataFrame({"m_null": null_means}), run_dir / "artifacts" / "null_means.csv")

    # Jan projection
    jan_lo = pd.Timestamp("2026-01-26", tz="UTC")
    jan_hi = pd.Timestamp("2026-01-29 23:59:59", tz="UTC")
    sig_jan = _mask_sigs(jan_lo, jan_hi)
    tr_jan = _simulate(df, sig_jan, True)
    write_frame(pd.DataFrame(tr_jan), run_dir / "artifacts" / "trades_jan_projection.csv")

    if (
        st_on["mean_r"] > 0
        and st_on["mean_r"] > st_off["mean_r"]
        and emp_p < ALPHA
        and st_2024["mean_r"] > 0
    ):
        verdict = "CANDIDATE"
    elif st_on["mean_r"] > 0 and st_on["mean_r"] > st_off["mean_r"]:
        verdict = "WEAK"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "sl_on_valid": st_on,
        "sl_off_valid": st_off,
        "sl_on_2024": st_2024,
        "emp_p": emp_p,
        "null_mean": float(np.mean(null_means)) if len(null_means) else None,
        "n_signals_valid": n_sig,
        "n_jan_trades": len(tr_jan),
    }
    (run_dir / "artifacts" / "tdf_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p}",
        f"SL_ON valid mean_r={st_on['mean_r']:.4f} n={st_on['n']} maxDD={st_on['max_dd_r']:.2f} pf={st_on['pf']}",
        f"SL_OFF valid mean_r={st_off['mean_r']:.4f} n={st_off['n']} maxDD={st_off['max_dd_r']:.2f}",
        f"SL_ON 2024 mean_r={st_2024['mean_r']:.4f} n={st_2024['n']}",
        "TDF_EXECUTION_v1 locked. No Challenge compounding.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "mean_r_sl_on": st_on["mean_r"],
            "mean_r_sl_off": st_off["mean_r"],
            "mean_r_2024": st_2024["mean_r"],
            "n_sl_on": st_on["n"],
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("TDF EXECUTION V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
