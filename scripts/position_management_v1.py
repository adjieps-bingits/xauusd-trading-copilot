"""POSITION_MANAGEMENT_v1 — manage open momentum longs: A/B/C/D arms.

docs/HYPOTHESIS_POSITION_MANAGEMENT_v1.md
SOP: docs/TRADE_MANAGEMENT_ENGINE_v1_SOP.md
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

HYP_PATH = ROOT / "docs" / "HYPOTHESIS_POSITION_MANAGEMENT_v1.md"
DISC_START = pd.Timestamp("2020-01-01", tz="UTC")
VAL_START = pd.Timestamp("2025-01-01", tz="UTC")
VAL_END = pd.Timestamp("2025-12-31 23:59:59", tz="UTC")
Y2024_START = pd.Timestamp("2024-01-01", tz="UTC")
Y2024_END = pd.Timestamp("2024-12-31 23:59:59", tz="UTC")
JAN_START = pd.Timestamp("2026-01-26", tz="UTC")
JAN_END = pd.Timestamp("2026-01-29 23:59:59", tz="UTC")
MAX_HOLD = 72
HALF_SPREAD = 0.05
SLIP = 0.05
ADV = HALF_SPREAD + SLIP
ARMS = ("A", "B", "C", "D")


def _prep_h1(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True)
    out = out.sort_values("datetime").reset_index(drop=True)
    out["h1"] = out["datetime"].dt.floor("h")
    out["h4"] = out["datetime"].dt.floor("4h")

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
    h1["h1_signed"] = (h1["close"] - h1["open"]) / h1["atr"].replace(0, np.nan)
    h1["h1_sum3"] = h1["h1_signed"] + h1["h1_signed"].shift(1) + h1["h1_signed"].shift(2)

    h4 = out.groupby("h4", as_index=False).agg(c=("close", "last")).sort_values("h4")
    h4["ema20"] = h4["c"].ewm(span=20, adjust=False).mean()
    h4["h4_bull"] = (h4["c"] > h4["ema20"]).astype(int)
    h1 = pd.merge_asof(
        h1.sort_values("datetime"),
        h4.rename(columns={"h4": "datetime"})[["datetime", "h4_bull"]].sort_values("datetime"),
        on="datetime",
        direction="backward",
    )
    return h1.reset_index(drop=True)


def _episode_starts(h1: pd.DataFrame) -> list[dict]:
    s3 = h1["h1_sum3"].to_numpy(float)
    h4b = h1["h4_bull"].to_numpy(float)
    lows = h1["low"].to_numpy(float)
    atr = h1["atr"].to_numpy(float)
    n = len(h1)
    starts = []
    for i in range(3, n - 2):
        if not np.isfinite(s3[i]) or not np.isfinite(s3[i - 1]):
            continue
        if h4b[i] != 1.0:
            continue
        if not (s3[i] > 0 and s3[i - 1] <= 0):
            continue
        sl = float(np.min(lows[i - 2 : i + 1]))
        starts.append({"signal_i": i, "sl_raw": sl, "atr": float(atr[i])})
    return starts


def _simulate_arm(h1: pd.DataFrame, starts: list[dict], arm: str) -> list[dict]:
    o = h1["open"].to_numpy(float)
    h = h1["high"].to_numpy(float)
    l = h1["low"].to_numpy(float)
    c = h1["close"].to_numpy(float)
    h4b = h1["h4_bull"].to_numpy(float)
    dt = h1["datetime"].to_numpy()
    n = len(h1)
    trades: list[dict] = []
    busy = -1

    for s in starts:
        si = int(s["signal_i"])
        entry_i = si + 1
        if entry_i <= busy or entry_i >= n:
            continue
        entry = float(o[entry_i]) + ADV
        sl0 = float(s["sl_raw"])
        risk = entry - sl0
        atr = float(s["atr"])
        if not np.isfinite(risk) or risk <= 0 or not np.isfinite(atr) or atr <= 0:
            continue
        if risk / atr < 0.2 or risk / atr > 3.0:
            continue

        end = min(entry_i + MAX_HOLD, n - 1)
        sl = sl0
        trail_on = False
        partial_done = False
        partial_r = 0.0
        exit_px = None
        exit_i = None
        reason = "time"

        for k in range(entry_i, end + 1):
            if l[k] <= sl:
                exit_px, exit_i, reason = sl - ADV, k, "sl"
                break

            if arm == "B":
                tp = entry + 2.0 * risk
                if h[k] >= tp:
                    exit_px, exit_i, reason = tp - ADV, k, "tp"
                    break

            if arm == "D" and (not partial_done) and c[k] >= entry + 3.0 * risk:
                partial_r = ((c[k] - ADV) - entry) / risk
                partial_done = True
                trail_on = True
                if k >= 3:
                    sl = max(sl, float(np.min(l[k - 3 : k])))

            if arm == "C" and (not trail_on) and c[k] >= entry + 1.0 * risk:
                trail_on = True

            if arm in ("C", "D") and trail_on and k >= 3:
                new_sl = float(np.min(l[k - 3 : k]))
                if new_sl > sl:
                    sl = new_sl

            # A/C/D: H4 flip; B keeps chasing TP until max hold / SL
            if arm in ("A", "C", "D") and h4b[k] == 0.0:
                exit_px, exit_i, reason = float(c[k]) - ADV, k, "h4_flip"
                break

        if exit_px is None:
            exit_i = end
            exit_px = float(c[end]) - ADV
            reason = "time"

        rem_r = (float(exit_px) - entry) / risk
        if arm == "D" and partial_done:
            r_net = 0.5 * partial_r + 0.5 * rem_r
        else:
            r_net = rem_r

        busy = int(exit_i)
        trades.append(
            {
                "arm": arm,
                "signal_i": si,
                "entry_i": entry_i,
                "exit_i": int(exit_i),
                "entry": entry,
                "exit": float(exit_px),
                "risk": risk,
                "r_net": float(r_net),
                "reason": reason,
                "partial": bool(partial_done) if arm == "D" else False,
                "datetime": str(dt[entry_i]),
            }
        )
    return trades


def _stats(trades: list[dict]) -> dict:
    if not trades:
        return {
            "n": 0,
            "mean_r": float("nan"),
            "median_r": float("nan"),
            "p90_r": float("nan"),
            "max_dd_r": float("nan"),
            "wr": float("nan"),
            "share_ge5": float("nan"),
            "sum_r": 0.0,
        }
    rs = np.array([t["r_net"] for t in trades], dtype=float)
    eq = np.cumsum(rs)
    peak = np.maximum.accumulate(eq)
    dd = eq - peak
    return {
        "n": int(len(rs)),
        "mean_r": float(np.mean(rs)),
        "median_r": float(np.median(rs)),
        "p90_r": float(np.quantile(rs, 0.90)),
        "max_dd_r": float(dd.min()) if len(dd) else float("nan"),
        "wr": float(np.mean(rs > 0)),
        "share_ge5": float(np.mean(rs >= 5.0)),
        "sum_r": float(np.sum(rs)),
    }


def _pick_best_cd(st: dict[str, dict]) -> str | None:
    best = None
    best_mean = -1e18
    for arm in ("C", "D"):
        s = st[arm]
        if s["n"] == 0 or not np.isfinite(s["mean_r"]):
            continue
        if s["mean_r"] > best_mean:
            best_mean = s["mean_r"]
            best = arm
    return best


def _verdict(st_val: dict[str, dict], st_24: dict[str, dict]) -> tuple[str, str | None]:
    a = st_val["A"]
    best = _pick_best_cd(st_val)
    if best is None:
        return "NULL", None
    w = st_val[best]
    if not (np.isfinite(w["mean_r"]) and w["mean_r"] > 0 and w["mean_r"] > a["mean_r"]):
        return "NULL", best
    p90_ok = (
        np.isfinite(w["p90_r"])
        and np.isfinite(a["p90_r"])
        and w["p90_r"] >= 0.8 * a["p90_r"]
    )
    y24_ok = np.isfinite(st_24[best]["mean_r"]) and st_24[best]["mean_r"] > 0
    if p90_ok and y24_ok:
        return "CANDIDATE", best
    if y24_ok or p90_ok:
        return "WEAK", best
    return "NULL", best


def main() -> None:
    cfg = load_config()
    run_dir = start_run(
        tag="position_management_v1",
        cfg=cfg,
        notes="POSITION_MANAGEMENT_v1 locked. Arms A/B/C/D. No entry fishing.",
        status="EXPLORATORY",
    )
    if HYP_PATH.exists():
        (run_dir / "artifacts" / "HYPOTHESIS_SNAPSHOT.md").write_text(
            HYP_PATH.read_text(encoding="utf-8"), encoding="utf-8"
        )
    sop = ROOT / "docs" / "TRADE_MANAGEMENT_ENGINE_v1_SOP.md"
    if sop.exists():
        (run_dir / "artifacts" / "SOP_SNAPSHOT.md").write_text(
            sop.read_text(encoding="utf-8"), encoding="utf-8"
        )

    gold = DEFAULT_GOLD
    if not gold.exists():
        raise FileNotFoundError(gold)
    raw = pd.read_parquet(gold) if gold.suffix == ".parquet" else pd.read_csv(gold)
    raw["datetime"] = pd.to_datetime(raw["datetime"], utc=True)
    h1 = _prep_h1(raw)
    starts_all = _episode_starts(h1)

    def slice_starts(t0, t1):
        out = []
        for s in starts_all:
            ts = h1.iloc[s["signal_i"]]["datetime"]
            if t0 <= ts <= t1:
                out.append(s)
        return out

    val_starts = slice_starts(VAL_START, VAL_END)
    y24_starts = slice_starts(Y2024_START, Y2024_END)
    jan_starts = slice_starts(JAN_START, JAN_END)

    results_val: dict[str, list] = {}
    results_24: dict[str, list] = {}
    for arm in ARMS:
        results_val[arm] = _simulate_arm(h1, val_starts, arm)
        results_24[arm] = _simulate_arm(h1, y24_starts, arm)

    st_val = {a: _stats(results_val[a]) for a in ARMS}
    st_24 = {a: _stats(results_24[a]) for a in ARMS}

    verdict, best = _verdict(st_val, st_24)

    jan_detail = {}
    if jan_starts:
        for arm in ARMS:
            tr = _simulate_arm(h1, [jan_starts[0]], arm)
            jan_detail[arm] = tr[0] if tr else None

    diag = {
        "verdict": verdict,
        "best_arm_gate": best,
        "valid_2025": st_val,
        "year_2024": st_24,
        "n_starts_valid": len(val_starts),
        "n_starts_2024": len(y24_starts),
        "jan_first_episode": jan_detail,
    }

    for arm in ARMS:
        write_frame(pd.DataFrame(results_val[arm]), run_dir / "artifacts" / f"trades_valid_{arm}.csv")
    write_frame(
        pd.DataFrame([{**{"arm": a}, **st_val[a]} for a in ARMS]),
        run_dir / "artifacts" / "summary_valid.csv",
    )
    write_frame(
        pd.DataFrame([{**{"arm": a}, **st_24[a]} for a in ARMS]),
        run_dir / "artifacts" / "summary_2024.csv",
    )
    (run_dir / "artifacts" / "pm_diagnosis.json").write_text(
        json.dumps(diag, indent=2, default=str), encoding="utf-8"
    )

    lines = [
        f"verdict={verdict} best={best}",
        f"valid starts={len(val_starts)}",
    ]
    for a in ARMS:
        s = st_val[a]
        lines.append(
            f"{a}: n={s['n']} mean_r={s['mean_r']:.4f} p90={s['p90_r']:.3f} "
            f"maxDD={s['max_dd_r']:.2f} ge5={s['share_ge5']:.3f}"
        )
    if jan_detail.get("A"):
        lines.append(
            "Jan first ep: "
            + ", ".join(
                f"{a}={jan_detail[a]['r_net']:.2f}/{jan_detail[a]['reason']}"
                for a in ARMS
                if jan_detail.get(a)
            )
        )
    lines.append("POSITION_MANAGEMENT_v1 locked. No entry fishing.")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "verdict": verdict,
            "best_arm": best,
            "mean_r_A": st_val["A"]["mean_r"],
            "mean_r_B": st_val["B"]["mean_r"],
            "mean_r_C": st_val["C"]["mean_r"],
            "mean_r_D": st_val["D"]["mean_r"],
        },
        run_dir,
    )
    finalize_run(lines, run_dir)
    log_block("POSITION MANAGEMENT V1", lines)
    print(f"run_dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
