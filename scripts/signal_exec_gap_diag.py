"""Diagnose SIGNAL -> EXECUTION gap on FIXED locked mask (VALID only).

Diagnostic only: no cooldown/threshold/rule/spread/TEST changes.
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
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, write_frame
from tpie.utils import load_config

from locked_rule_backtest import load_locked_rule, _signal_mask  # noqa: E402

SPREAD = 0.10
WINDOWS_MIN = [30, 60, 120, 240, 480]


def _r_stats(r: pd.Series, r_net: pd.Series) -> dict:
    rr = r.dropna()
    if rr.empty:
        return {"n": 0, "wr": None, "mean_r_gross": None, "mean_r_net": None, "pf_r": None}
    rn = r_net.loc[rr.index]
    gw = float(rn[rn > 0].sum()) if (rn > 0).any() else 0.0
    gl = float((-rn[rn <= 0]).sum()) if (rn <= 0).any() else 0.0
    return {
        "n": int(len(rr)),
        "wr": float((rr > 0).mean()),
        "mean_r_gross": float(rr.mean()),
        "mean_r_net": float(rn.mean()),
        "pf_r": (gw / gl) if gl > 0 else None,
    }


def _simulate_with_trace(
    df: pd.DataFrame, rule: dict
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    r = rule["rule"]
    sl_atr = float(r["sl_atr"])
    tp_atr = float(r["tp_atr"])
    max_hold = int(r["max_hold_bars"])
    spread = float(r["spread_price"])
    cool = int(r.get("cooldown_bars", 0))
    one_pos = bool(r.get("one_position", True))
    side_mode = str(r.get("side_mode", "trend")).lower()

    close = df["close"].to_numpy(float)
    high = df["high"].to_numpy(float)
    low = df["low"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    approach = df["approach_dir"].to_numpy(float)
    times = pd.to_datetime(df["datetime"], utc=True)
    sig_set = set(int(x) for x in np.where(_signal_mask(df, rule).to_numpy())[0])
    barrier_r = df["barrier_trend_r"].to_numpy(float)
    cost_r = spread / (sl_atr * np.where(atr > 0, atr, np.nan))

    signal_rows: list[dict] = []
    trades: list[dict] = []
    equity = 10_000.0
    peak = equity
    max_dd = 0.0
    busy_until = -1
    trade_id = 0
    n = len(df)

    # Iterate ALL mask signals in time order (do NOT jump the bar index —
    # jumping skips overlap signals and falsely reports 0 missed).
    for i in sorted(sig_set):
        if i >= n - 1:
            continue

        ad = approach[i]
        a = atr[i]
        year = int(times.iloc[i].year)
        if side_mode == "trend":
            direction = "LONG" if ad > 0 else "SHORT"
        else:
            direction = "SHORT" if ad > 0 else "LONG"

        occupied = one_pos and i <= busy_until
        br = barrier_r[i]
        br_net = br - cost_r[i] if np.isfinite(br) and np.isfinite(cost_r[i]) else np.nan

        if occupied:
            signal_rows.append(
                {
                    "signal_idx": i,
                    "signal_time": str(times.iloc[i]),
                    "year": year,
                    "direction": direction,
                    "executed": False,
                    "miss_reason": "existing_position",
                    "trade_id": None,
                    "barrier_r": br,
                    "barrier_r_net": br_net,
                    "hold_bars": None,
                    "entry_time": None,
                    "exit_time": None,
                    "exec_r": None,
                    "pnl": None,
                }
            )
            continue

        if not np.isfinite(a) or a <= 0 or ad == 0 or i + 1 >= n:
            signal_rows.append(
                {
                    "signal_idx": i,
                    "signal_time": str(times.iloc[i]),
                    "year": year,
                    "direction": direction,
                    "executed": False,
                    "miss_reason": "other",
                    "trade_id": None,
                    "barrier_r": br,
                    "barrier_r_net": br_net,
                    "hold_bars": None,
                    "entry_time": None,
                    "exit_time": None,
                    "exec_r": None,
                    "pnl": None,
                }
            )
            continue

        side = 1 if direction == "LONG" else -1
        entry = float(df["open"].iloc[i + 1]) if "open" in df.columns else float(close[i + 1])
        entry_fill = entry + (spread / 2.0) * side
        sl_dist = sl_atr * a
        tp_dist = tp_atr * a
        if side > 0:
            sl, tp = entry_fill - sl_dist, entry_fill + tp_dist
        else:
            sl, tp = entry_fill + sl_dist, entry_fill - tp_dist
        risk_cash = equity * 0.01
        qty = risk_cash / sl_dist if sl_dist > 0 else 0.0
        if qty <= 0:
            signal_rows.append(
                {
                    "signal_idx": i,
                    "signal_time": str(times.iloc[i]),
                    "year": year,
                    "direction": direction,
                    "executed": False,
                    "miss_reason": "other",
                    "trade_id": None,
                    "barrier_r": br,
                    "barrier_r_net": br_net,
                    "hold_bars": None,
                    "entry_time": None,
                    "exit_time": None,
                    "exec_r": None,
                    "pnl": None,
                }
            )
            continue

        exit_price = None
        exit_i = None
        reason = "time"
        last = min(i + 1 + max_hold, n - 1)
        for j in range(i + 2, last + 1):
            if side > 0:
                hit_sl, hit_tp = low[j] <= sl, high[j] >= tp
            else:
                hit_sl, hit_tp = high[j] >= sl, low[j] <= tp
            if hit_sl and hit_tp:
                exit_price, exit_i, reason = sl, j, "sl_both"
                break
            if hit_sl:
                exit_price, exit_i, reason = sl, j, "sl"
                break
            if hit_tp:
                exit_price, exit_i, reason = tp, j, "tp"
                break
        if exit_price is None:
            exit_i = last
            exit_price = close[exit_i]
            reason = "time"

        exit_fill = exit_price - (spread / 2.0) * side
        pnl_price = (exit_fill - entry_fill) * side
        pnl = float(pnl_price * qty)
        r_mult = float(pnl_price / sl_dist) if sl_dist else 0.0
        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        trade_id += 1
        hold_bars = int(exit_i - (i + 1))
        signal_rows.append(
            {
                "signal_idx": i,
                "signal_time": str(times.iloc[i]),
                "year": year,
                "direction": direction,
                "executed": True,
                "miss_reason": None,
                "trade_id": trade_id,
                "barrier_r": br,
                "barrier_r_net": br_net,
                "hold_bars": hold_bars,
                "entry_time": str(times.iloc[i + 1]),
                "exit_time": str(times.iloc[exit_i]),
                "exec_r": r_mult,
                "pnl": pnl,
            }
        )
        trades.append(
            {
                "trade_id": trade_id,
                "signal_idx": i,
                "signal_time": str(times.iloc[i]),
                "entry_time": str(times.iloc[i + 1]),
                "exit_time": str(times.iloc[exit_i]),
                "year": year,
                "side": direction,
                "hold_bars": hold_bars,
                "pnl": pnl,
                "r_multiple": r_mult,
                "reason": reason,
                "equity": float(equity),
            }
        )
        busy_until = exit_i + cool

    sig_df = pd.DataFrame(signal_rows)
    tr_df = pd.DataFrame(trades)
    summary = {
        "n_signals": int(len(sig_df)),
        "n_executed": int(sig_df["executed"].sum()) if not sig_df.empty else 0,
        "n_missed": int((~sig_df["executed"]).sum()) if not sig_df.empty else 0,
        "max_dd_pct": float(max_dd * 100),
        "end_equity": float(equity),
    }
    return sig_df, tr_df, summary


def _add_cluster_ranks(sig_df: pd.DataFrame, bar_minutes: int = 15) -> pd.DataFrame:
    if sig_df.empty:
        return sig_df
    out = sig_df.sort_values("signal_idx").reset_index(drop=True)
    times = pd.to_datetime(out["signal_time"], utc=True)
    ranks = []
    cluster_ids = []
    cluster_id = 0
    rank = 0
    prev_t = None
    gap_bars_break = int(4 * 60 / bar_minutes)
    for t in times:
        if prev_t is None:
            cluster_id = 1
            rank = 1
        else:
            gap = (t - prev_t).total_seconds() / 60.0 / bar_minutes
            if gap > gap_bars_break:
                cluster_id += 1
                rank = 1
            else:
                rank += 1
        ranks.append(rank)
        cluster_ids.append(cluster_id)
        prev_t = t
    out["cluster_rank"] = ranks
    out["cluster_id"] = cluster_ids
    return out


def _cluster_window_counts(sig_df: pd.DataFrame, windows_min: list[int]) -> dict:
    if sig_df.empty:
        return {}
    times = pd.to_datetime(sig_df["signal_time"], utc=True).sort_values().to_numpy()
    out = {}
    for w in windows_min:
        sizes = []
        for i, t in enumerate(times):
            end = t + np.timedelta64(w, "m")
            k = i
            while k < len(times) and times[k] <= end:
                k += 1
            sizes.append(k - i)
        s = pd.Series(sizes)
        out[f"window_{w}m"] = {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "max": int(s.max()),
            "p90": float(s.quantile(0.9)),
        }
    return out


def main() -> None:
    cfg = load_config()
    rule = load_locked_rule()
    rule["rule"]["spread_price"] = SPREAD
    r0 = rule["rule"]
    assert float(r0["atr_pctile_max"]) == 0.25
    assert list(r0["hours_utc"]) == [3, 4, 5, 6]

    df = pd.read_parquet(DEFAULT_GOLD)
    if "barrier_trend_r" not in df.columns:
        raise SystemExit("Need barrier_v2 gold (barrier_trend_r).")

    valid = chronological_split(df, cfg)["valid"].reset_index(drop=True)
    sig_df, tr_df, _summary = _simulate_with_trace(valid, rule)
    sig_df = _add_cluster_ranks(sig_df)

    if not tr_df.empty and not sig_df.empty:
        st = pd.to_datetime(sig_df["signal_time"], utc=True)
        missed_counts = []
        for _, tr in tr_df.iterrows():
            t0 = pd.to_datetime(tr["signal_time"], utc=True)
            t1 = pd.to_datetime(tr["exit_time"], utc=True)
            n_miss = int(
                (
                    (~sig_df["executed"])
                    & (st > t0)
                    & (st <= t1)
                    & (sig_df["miss_reason"] == "existing_position")
                ).sum()
            )
            missed_counts.append(n_miss)
        tr_df = tr_df.copy()
        tr_df["n_missed_during_trade"] = missed_counts

    run_dir = start_run(
        tag="signal_exec_gap_diag_v2",
        cfg={"locked_rule": rule, "spread": SPREAD, "purpose": "diagnostic_only", "split": "valid",
             "fix": "v2_fix_overlap_skip_bug"},
        notes="Signal vs execution gap diagnosis v2 (fixed overlap counting); TEST locked.",
        status="EXPLORATORY",
    )
    write_frame(sig_df, run_dir / "artifacts" / "signals_classified.csv")
    write_frame(tr_df, run_dir / "artifacts" / "trades_trace.csv")

    all_s = _r_stats(sig_df["barrier_r"], sig_df["barrier_r_net"])
    ex_s = _r_stats(
        sig_df.loc[sig_df["executed"], "barrier_r"],
        sig_df.loc[sig_df["executed"], "barrier_r_net"],
    )
    miss_s = _r_stats(
        sig_df.loc[~sig_df["executed"], "barrier_r"],
        sig_df.loc[~sig_df["executed"], "barrier_r_net"],
    )
    miss_occ = _r_stats(
        sig_df.loc[sig_df["miss_reason"] == "existing_position", "barrier_r"],
        sig_df.loc[sig_df["miss_reason"] == "existing_position", "barrier_r_net"],
    )

    rank_stats = {}
    for rank, part in sig_df.groupby(sig_df["cluster_rank"].clip(upper=5)):
        st = _r_stats(part["barrier_r"], part["barrier_r_net"])
        st["execution_rate"] = float(part["executed"].mean())
        rank_stats[f"rank_{int(rank)}"] = st

    first = sig_df[sig_df["cluster_rank"] == 1]
    later = sig_df[sig_df["cluster_rank"] > 1]
    seq_stats = {
        "first_after_flat": {
            **_r_stats(first["barrier_r"], first["barrier_r_net"]),
            "execution_rate": float(first["executed"].mean()) if len(first) else None,
        },
        "later_in_cluster": {
            **_r_stats(later["barrier_r"], later["barrier_r_net"]),
            "execution_rate": float(later["executed"].mean()) if len(later) else None,
        },
    }

    yearly = {}
    for y in [2024, 2025]:
        part = sig_df[sig_df["year"] == y]
        yearly[str(y)] = {
            "all": _r_stats(part["barrier_r"], part["barrier_r_net"]),
            "executed": _r_stats(
                part.loc[part["executed"], "barrier_r"],
                part.loc[part["executed"], "barrier_r_net"],
            ),
            "missed": _r_stats(
                part.loc[~part["executed"], "barrier_r"],
                part.loc[~part["executed"], "barrier_r_net"],
            ),
            "execution_rate": float(part["executed"].mean()) if len(part) else None,
            "n": int(len(part)),
        }

    hold = tr_df["hold_bars"] if not tr_df.empty else pd.Series(dtype=float)
    occupancy = {
        "total_signals": int(len(sig_df)),
        "executed": int(sig_df["executed"].sum()),
        "missed": int((~sig_df["executed"]).sum()),
        "execution_rate": float(sig_df["executed"].mean()) if len(sig_df) else None,
        "miss_reasons": {str(k): int(v) for k, v in sig_df["miss_reason"].value_counts(dropna=False).items()},
        "hold_bars_mean": float(hold.mean()) if len(hold) else None,
        "hold_bars_median": float(hold.median()) if len(hold) else None,
        "hold_bars_max": int(hold.max()) if len(hold) else None,
        "hold_bars_p90": float(hold.quantile(0.9)) if len(hold) else None,
    }

    clusters = _cluster_window_counts(sig_df, WINDOWS_MIN)
    sizes = sig_df.groupby("cluster_id").size()
    clusters["gap4h_cluster_size"] = {
        "mean": float(sizes.mean()),
        "median": float(sizes.median()),
        "max": int(sizes.max()),
        "n_clusters": int(len(sizes)),
    }

    top_occ = []
    if not tr_df.empty:
        cols = ["trade_id", "signal_time", "entry_time", "exit_time", "hold_bars", "side", "year"]
        if "n_missed_during_trade" in tr_df.columns:
            cols.append("n_missed_during_trade")
        top_occ = tr_df.sort_values("hold_bars", ascending=False).head(10)[cols].to_dict(orient="records")

    ex_net = ex_s.get("mean_r_net")
    miss_net = miss_s.get("mean_r_net")
    if ex_net is None or miss_net is None:
        bias = "UNKNOWN"
    elif ex_net > miss_net + 0.02:
        bias = "A_EXECUTED_BETTER"
    elif abs(ex_net - miss_net) <= 0.02:
        bias = "B_SIMILAR"
    else:
        bias = "C_EXECUTED_WORSE"

    answers = {
        "q1_one_position_selection_bias": bias,
        "q2_missed_vs_executed": {
            "executed_mean_r_net": ex_net,
            "missed_mean_r_net": miss_net,
            "delta_exec_minus_missed": None
            if ex_net is None or miss_net is None
            else float(ex_net - miss_net),
        },
        "q3_clustering": {
            "execution_rate": occupancy["execution_rate"],
            "first_exec_rate": seq_stats["first_after_flat"].get("execution_rate"),
            "later_exec_rate": seq_stats["later_in_cluster"].get("execution_rate"),
            "first_mean_r_net": seq_stats["first_after_flat"].get("mean_r_net"),
            "later_mean_r_net": seq_stats["later_in_cluster"].get("mean_r_net"),
        },
        "q4_2025_vs_2024": yearly,
        "q5_main_problem": (
            "EXECUTION_CAPACITY"
            if (all_s.get("mean_r_net") or 0) > 0.05
            and (ex_net or 0) < (all_s.get("mean_r_net") or 0) * 0.6
            else (
                "SIGNAL_QUALITY"
                if (ex_net or 0) <= 0 and (all_s.get("mean_r_net") or 0) <= 0
                else "MIXED_OR_CAPACITY"
            )
        ),
    }

    report = {
        "spread": SPREAD,
        "occupancy": occupancy,
        "expectancy": {
            "ALL": all_s,
            "EXECUTED": ex_s,
            "MISSED": miss_s,
            "MISSED_EXISTING_POSITION": miss_occ,
        },
        "sequence": seq_stats,
        "rank_stats": rank_stats,
        "yearly": yearly,
        "clusters": clusters,
        "top_longest_occupancy": top_occ,
        "selection_bias_scenario": bias,
        "answers": answers,
        "note": "Diagnostic only. No optimization. TEST locked.",
    }
    (run_dir / "artifacts" / "gap_diagnosis.json").write_text(
        json.dumps(report, indent=2, default=str), encoding="utf-8"
    )

    cat_table = pd.DataFrame(
        [
            {"category": "ALL", **all_s, "execution_rate": occupancy["execution_rate"]},
            {"category": "EXECUTED", **ex_s, "execution_rate": 1.0},
            {"category": "MISSED", **miss_s, "execution_rate": 0.0},
        ]
    )
    write_frame(cat_table, run_dir / "artifacts" / "table_category.csv")
    year_table = pd.DataFrame(
        [
            {
                "year": y,
                "execution_rate": yearly[y]["execution_rate"],
                "executed_meanR_net": yearly[y]["executed"].get("mean_r_net"),
                "missed_meanR_net": yearly[y]["missed"].get("mean_r_net"),
                "all_meanR_net": yearly[y]["all"].get("mean_r_net"),
                "n": yearly[y]["n"],
            }
            for y in ["2024", "2025"]
        ]
    )
    write_frame(year_table, run_dir / "artifacts" / "table_year.csv")

    write_metrics(
        {
            "status": "EXPLORATORY",
            "selection_bias_scenario": bias,
            "execution_rate": occupancy["execution_rate"],
            "executed_mean_r_net": ex_net,
            "missed_mean_r_net": miss_net,
            "main_problem": answers["q5_main_problem"],
        },
        run_dir,
    )
    lines = [
        f"signals={occupancy['total_signals']} executed={occupancy['executed']} "
        f"missed={occupancy['missed']} rate={occupancy['execution_rate']}",
        f"ALL meanR_net={all_s.get('mean_r_net')} EXEC={ex_net} MISS={miss_net} scenario={bias}",
        f"hold mean/med/max={occupancy['hold_bars_mean']}/"
        f"{occupancy['hold_bars_median']}/{occupancy['hold_bars_max']}",
        f"main_problem={answers['q5_main_problem']}",
        "No optimization. TEST locked. Locked rule unchanged.",
    ]
    finalize_run(lines, run_dir)
    log_block("SIGNAL-EXEC GAP DIAGNOSIS", lines)
    print("=== CATEGORY ===")
    print(cat_table.to_string(index=False))
    print("\n=== YEAR ===")
    print(year_table.to_string(index=False))
    print("\n=== SEQUENCE ===")
    print(json.dumps(seq_stats, indent=2, default=str))
    print("\n=== ANSWERS ===")
    print(json.dumps(answers, indent=2, default=str))
    print(f"\nexperiment -> {run_dir}")


if __name__ == "__main__":
    main()
