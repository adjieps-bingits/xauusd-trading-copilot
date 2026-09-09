"""GOLD_TAIL_CAPTURE_EXECUTION_v1 — non-dir first-break monetization vs random signals.

docs/HYPOTHESIS_GOLD_TAIL_CAPTURE_EXECUTION_v1.md
Research only. No Challenge / live / lot sizing.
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
N_NULL = 200
ATR_PCTILE_MAX = 0.20
COMPRESS_BARS = 8
H = 16
MIN_BOX_ATR = 0.25
TP_R = 2.0
HALF_SPREAD = 0.05
ENTRY_SLIP = 0.05
EXIT_SLIP = 0.05
ALPHA = 0.01
HYP_PATH = ROOT / "docs" / "HYPOTHESIS_GOLD_TAIL_CAPTURE_EXECUTION_v1.md"


def _compress_entries(atr_pctile: np.ndarray) -> np.ndarray:
    n = len(atr_pctile)
    below = np.isfinite(atr_pctile) & (atr_pctile <= ATR_PCTILE_MAX)
    run = np.zeros(n, dtype=bool)
    if n >= COMPRESS_BARS:
        c = np.cumsum(below.astype(int))
        c = np.insert(c, 0, 0)
        for i in range(COMPRESS_BARS - 1, n):
            run[i] = (c[i + 1] - c[i + 1 - COMPRESS_BARS]) == COMPRESS_BARS
    prev = np.roll(run, 1)
    prev[0] = False
    return run & ~prev


def _simulate_one(
    i: int,
    hi: np.ndarray,
    lo: np.ndarray,
    close: np.ndarray,
    atr: np.ndarray,
) -> dict | None:
    """Return trade dict or None if no fill / skip."""
    n = len(hi)
    if i < COMPRESS_BARS - 1 or i + H >= n:
        return None
    a = float(atr[i])
    if not np.isfinite(a) or a <= 0:
        return None
    slc = slice(i - COMPRESS_BARS + 1, i + 1)
    box_hi = float(np.max(hi[slc]))
    box_lo = float(np.min(lo[slc]))
    risk = box_hi - box_lo
    if risk <= 0 or risk / a < MIN_BOX_ATR:
        return None

    side = 0
    fill_bar = None
    for k in range(i + 1, i + H + 1):
        touch_hi = hi[k] >= box_hi
        touch_lo = lo[k] <= box_lo
        if touch_hi and touch_lo:
            return None
        if touch_hi:
            side = 1
            fill_bar = k
            break
        if touch_lo:
            side = -1
            fill_bar = k
            break
    if side == 0 or fill_bar is None:
        return None

    adverse_in = HALF_SPREAD + ENTRY_SLIP
    adverse_out = HALF_SPREAD + EXIT_SLIP
    if side > 0:
        entry = box_hi + adverse_in
        sl = box_lo
        tp = box_hi + TP_R * risk
    else:
        entry = box_lo - adverse_in
        sl = box_hi
        tp = box_lo - TP_R * risk

    exit_px = None
    exit_bar = None
    reason = "time"
    for k in range(fill_bar, i + H + 1):
        if side > 0:
            hit_sl = lo[k] <= sl
            hit_tp = hi[k] >= tp
            if hit_sl and hit_tp:
                exit_px = sl - adverse_out
                reason = "sl"
                exit_bar = k
                break
            if hit_sl:
                exit_px = sl - adverse_out
                reason = "sl"
                exit_bar = k
                break
            if hit_tp:
                exit_px = tp - adverse_out
                reason = "tp"
                exit_bar = k
                break
        else:
            hit_sl = hi[k] >= sl
            hit_tp = lo[k] <= tp
            if hit_sl and hit_tp:
                exit_px = sl + adverse_out
                reason = "sl"
                exit_bar = k
                break
            if hit_sl:
                exit_px = sl + adverse_out
                reason = "sl"
                exit_bar = k
                break
            if hit_tp:
                exit_px = tp + adverse_out
                reason = "tp"
                exit_bar = k
                break

    if exit_px is None:
        exit_bar = i + H
        if side > 0:
            exit_px = float(close[exit_bar]) - adverse_out
        else:
            exit_px = float(close[exit_bar]) + adverse_out
        reason = "time"

    pnl = (exit_px - entry) * side
    r_net = pnl / risk
    return {
        "signal_i": i,
        "fill_i": fill_bar,
        "exit_i": exit_bar,
        "side": side,
        "r_net": float(r_net),
        "pnl": float(pnl),
        "risk": float(risk),
        "reason": reason,
        "box_atr": float(risk / a),
    }


def _walk(signals: np.ndarray, hi, lo, close, atr) -> list[dict]:
    trades: list[dict] = []
    busy_until = -1
    for i in sorted(int(x) for x in signals):
        if i <= busy_until:
            continue
        tr = _simulate_one(i, hi, lo, close, atr)
        if tr is None:
            continue
        trades.append(tr)
        busy_until = int(tr["exit_i"])
    return trades


def _stats(trades: list[dict]) -> dict:
    if not trades:
        return {
            "n_trades": 0,
            "mean_r": 0.0,
            "median_r": np.nan,
            "winrate": np.nan,
            "pf": np.nan,
            "max_dd_r": 0.0,
            "sum_r": 0.0,
            "exposure_bars": 0,
        }
    r = np.array([t["r_net"] for t in trades], dtype=float)
    wins = r[r > 0].sum()
    losses = r[r < 0].sum()
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(eq)
    dd = eq - peak
    exp = int(sum(int(t["exit_i"]) - int(t["fill_i"]) + 1 for t in trades))
    return {
        "n_trades": int(len(trades)),
        "mean_r": float(np.mean(r)),
        "median_r": float(np.median(r)),
        "winrate": float(np.mean(r > 0)),
        "pf": float(wins / abs(losses)) if losses < 0 else (np.inf if wins > 0 else np.nan),
        "max_dd_r": float(dd.min()) if len(dd) else 0.0,
        "sum_r": float(r.sum()),
        "exposure_bars": exp,
    }


def main() -> None:
    load_config()
    text = HYP_PATH.read_text(encoding="utf-8")
    if "LOCKED" not in text:
        raise SystemExit("Lock GOLD_TAIL_CAPTURE_EXECUTION_v1 first")

    print("load M15...", flush=True)
    df = pd.read_parquet(DEFAULT_GOLD)
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    df = df.sort_values("datetime").reset_index(drop=True)
    for col in ("atr", "atr_pctile", "high", "low", "close"):
        if col not in df.columns:
            raise SystemExit(f"missing {col}")

    hi = df["high"].to_numpy(float)
    lo = df["low"].to_numpy(float)
    close = df["close"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    dt = df["datetime"]
    disc = (dt <= DISCOVERY_END).to_numpy()
    hold = (dt >= HOLDOUT_START).to_numpy()
    elig = np.isfinite(df["atr_pctile"].to_numpy(float)) & np.isfinite(atr)
    compress = _compress_entries(df["atr_pctile"].to_numpy(float))
    sig_disc = np.where(disc & compress & elig)[0]
    sig_hold = np.where(hold & compress & elig)[0]
    pool_disc = np.where(disc & elig)[0]
    pool_hold = np.where(hold & elig)[0]

    run_dir = start_run(
        tag="gold_tail_capture_execution_v1",
        cfg={
            "hypothesis": "docs/HYPOTHESIS_GOLD_TAIL_CAPTURE_EXECUTION_v1.md",
            "inherits": "H9 compression",
            "H": H,
            "TP_R": TP_R,
            "spread_full": 0.10,
            "entry_slip": ENTRY_SLIP,
            "exit_slip": EXIT_SLIP,
            "one_position": True,
            "N_NULL": N_NULL,
            "no_challenge": True,
        },
        notes="H13 first-break execution vs random signals. Research only.",
        status="EXPLORATORY",
    )
    (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(text, encoding="utf-8")

    print(f"walk discovery signals n={len(sig_disc)}...", flush=True)
    trades = _walk(sig_disc, hi, lo, close, atr)
    st = _stats(trades)
    write_frame(pd.DataFrame(trades), run_dir / "artifacts" / "trades_discovery.csv")

    # year splits
    years = dt.dt.year.to_numpy()
    y_rows = []
    for y in (2024, 2025):
        # re-walk only signals in year but one-pos global within year slice of bars
        sy = sig_disc[years[sig_disc] == y]
        # restrict arrays? simpler: filter trades whose signal year == y from full walk
        # Full walk is correct for capacity; year mean from trades with signal in year
        yt = [t for t in trades if years[t["signal_i"]] == y]
        ys = _stats(yt)
        y_rows.append({"slice": f"y{y}", **ys})
    write_frame(pd.DataFrame(y_rows), run_dir / "artifacts" / "table_year_stats.csv")

    print("null random signal walks...", flush=True)
    rng = np.random.default_rng(SEED)
    n_sig = len(sig_disc)
    null_means = []
    for _ in range(N_NULL):
        fake = rng.choice(pool_disc, size=n_sig, replace=False)
        nt = _walk(fake, hi, lo, close, atr)
        null_means.append(_stats(nt)["mean_r"])
    null_means = np.asarray(null_means, dtype=float)
    write_frame(pd.DataFrame({"m_null_r": null_means}), run_dir / "artifacts" / "null_means.csv")
    m_real = st["mean_r"]
    emp_p = float((null_means >= m_real).mean()) if len(null_means) else np.nan

    print("holdout walk...", flush=True)
    trades_h = _walk(sig_hold, hi, lo, close, atr)
    st_h = _stats(trades_h)
    write_frame(pd.DataFrame(trades_h), run_dir / "artifacts" / "trades_holdout.csv")
    hold_emp = None
    if len(sig_hold) >= 30 and len(pool_hold) >= len(sig_hold):
        hm = []
        for _ in range(N_NULL):
            fake = rng.choice(pool_hold, size=len(sig_hold), replace=False)
            hm.append(_stats(_walk(fake, hi, lo, close, atr))["mean_r"])
        hm = np.asarray(hm, dtype=float)
        hold_emp = float((hm >= st_h["mean_r"]).mean())
        write_frame(pd.DataFrame({"m_null_r": hm}), run_dir / "artifacts" / "null_means_holdout.csv")

    m24 = y_rows[0]["mean_r"]
    m25 = y_rows[1]["mean_r"]
    if not np.isfinite(emp_p):
        verdict = "NULL"
    elif emp_p < ALPHA and m_real > 0 and m24 > 0 and m25 > 0:
        verdict = "CANDIDATE"
    elif emp_p < ALPHA and m_real > 0 and (m24 <= 0 or m25 <= 0):
        verdict = "UNSTABLE"
    else:
        verdict = "NULL"

    diag = {
        "verdict": verdict,
        "emp_p": emp_p,
        "discovery": st,
        "holdout": st_h,
        "hold_emp_p": hold_emp,
        "years": y_rows,
        "n_signals_disc": int(len(sig_disc)),
        "n_signals_hold": int(len(sig_hold)),
        "null_mean": float(np.mean(null_means)) if len(null_means) else None,
        "null_p95": float(np.quantile(null_means, 0.95)) if len(null_means) else None,
    }
    (run_dir / "artifacts" / "execution_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} emp_p={emp_p} mean_r={m_real} n_trades={st['n_trades']}",
        f"wr={st['winrate']} pf={st['pf']} max_dd_r={st['max_dd_r']} sum_r={st['sum_r']}",
        f"y2024 mean_r={m24} n={y_rows[0]['n_trades']} y2025 mean_r={m25} n={y_rows[1]['n_trades']}",
        f"hold mean_r={st_h['mean_r']} n={st_h['n_trades']} hold_emp={hold_emp}",
        "GOLD_TAIL_CAPTURE_EXECUTION_v1 locked. No challenge.",
    ]
    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "emp_p": emp_p,
            "mean_r": m_real,
            "n_trades": st["n_trades"],
            "pf": st["pf"],
            "max_dd_r": st["max_dd_r"],
            "hold_mean_r": st_h["mean_r"],
            "hold_emp_p": hold_emp,
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("GOLD TAIL CAPTURE EXECUTION V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
