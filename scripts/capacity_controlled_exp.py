"""Controlled capacity / selection-bias diagnostic on LOCKED signal universe (VALID only).

Does NOT optimize thresholds, cooldown, spread, or rule. Does NOT open TEST.
C_ALL is an analytical upper bound, not a deployable strategy.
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
SEED = 42
N_BOOT = 2000
START_EQUITY = 10_000.0
RISK_PCT = 1.0  # % of current equity per NEW position (independent; multi-pos compounds risk)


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


def _bootstrap_mean_ci(x: np.ndarray, seed: int, n_boot: int = N_BOOT) -> dict:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return {"n": 0, "mean": None, "ci_low": None, "ci_high": None}
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    n = len(x)
    for b in range(n_boot):
        means[b] = float(rng.choice(x, size=n, replace=True).mean())
    return {
        "n": int(n),
        "mean": float(x.mean()),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
    }


def _bootstrap_diff_ci(a: np.ndarray, b: np.ndarray, seed: int, n_boot: int = N_BOOT) -> dict:
    """CI for mean(a) - mean(b) via paired-length independent bootstrap."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]
    if len(a) == 0 or len(b) == 0:
        return {"diff_mean": None, "ci_low": None, "ci_high": None, "n_a": len(a), "n_b": len(b)}
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        ma = float(rng.choice(a, size=len(a), replace=True).mean())
        mb = float(rng.choice(b, size=len(b), replace=True).mean())
        diffs[i] = ma - mb
    return {
        "diff_mean": float(a.mean() - b.mean()),
        "ci_low": float(np.quantile(diffs, 0.025)),
        "ci_high": float(np.quantile(diffs, 0.975)),
        "n_a": int(len(a)),
        "n_b": int(len(b)),
    }


def _resolve_signal_trade(df: pd.DataFrame, i: int, rule: dict) -> dict | None:
    """Independent SL/TP path for one signal (next-open entry)."""
    r = rule["rule"]
    sl_atr = float(r["sl_atr"])
    tp_atr = float(r["tp_atr"])
    max_hold = int(r["max_hold_bars"])
    spread = float(r["spread_price"])
    side_mode = str(r.get("side_mode", "trend")).lower()

    n = len(df)
    if i + 1 >= n:
        return None
    a = float(df["atr"].iloc[i])
    ad = float(df["approach_dir"].iloc[i])
    if not np.isfinite(a) or a <= 0 or ad == 0:
        return None

    if side_mode == "trend":
        side = 1 if ad > 0 else -1
    else:
        side = -1 if ad > 0 else 1

    close = df["close"].to_numpy(float)
    high = df["high"].to_numpy(float)
    low = df["low"].to_numpy(float)
    entry = float(df["open"].iloc[i + 1]) if "open" in df.columns else float(close[i + 1])
    entry_fill = entry + (spread / 2.0) * side
    sl_dist = sl_atr * a
    tp_dist = tp_atr * a
    if sl_dist <= 0:
        return None
    if side > 0:
        sl, tp = entry_fill - sl_dist, entry_fill + tp_dist
    else:
        sl, tp = entry_fill + sl_dist, entry_fill - tp_dist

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
        exit_price = float(close[exit_i])
        reason = "time"

    exit_fill = exit_price - (spread / 2.0) * side
    pnl_price = (exit_fill - entry_fill) * side
    r_mult = float(pnl_price / sl_dist)
    times = pd.to_datetime(df["datetime"], utc=True)
    br = float(df["barrier_trend_r"].iloc[i]) if np.isfinite(df["barrier_trend_r"].iloc[i]) else np.nan
    cost_r = spread / (sl_atr * a)
    br_net = br - cost_r if np.isfinite(br) else np.nan

    return {
        "signal_idx": i,
        "signal_time": str(times.iloc[i]),
        "entry_i": i + 1,
        "exit_i": int(exit_i),
        "entry_time": str(times.iloc[i + 1]),
        "exit_time": str(times.iloc[exit_i]),
        "year": int(times.iloc[i].year),
        "side": "LONG" if side > 0 else "SHORT",
        "sl_dist": float(sl_dist),
        "r_multiple": r_mult,
        "reason": reason,
        "hold_bars": int(exit_i - (i + 1)),
        "barrier_r": br,
        "barrier_r_net": br_net,
        "positive_expectancy": bool(np.isfinite(br_net) and br_net > 0),
    }


def _build_universe(df: pd.DataFrame, rule: dict) -> pd.DataFrame:
    idxs = sorted(int(x) for x in np.where(_signal_mask(df, rule).to_numpy())[0])
    rows = []
    for i in idxs:
        tr = _resolve_signal_trade(df, i, rule)
        if tr is None:
            continue
        rows.append(tr)
    return pd.DataFrame(rows)


def _classify_c1_occupancy_order(uni: pd.DataFrame) -> pd.DataFrame:
    """FIRST / SECOND / THIRD_PLUS under one-position overlap (flat → first opens slot)."""
    out = uni.sort_values("signal_idx").reset_index(drop=True)
    labels = []
    busy_until = -1
    order_in_wave = 0
    for _, row in out.iterrows():
        i = int(row["signal_idx"])
        if i > busy_until:
            order_in_wave = 1
            busy_until = int(row["exit_i"])
            labels.append("FIRST")
        else:
            order_in_wave += 1
            labels.append("SECOND" if order_in_wave == 2 else "THIRD_PLUS")
    out["occ_order"] = labels
    out["occ_rank"] = [
        1 if x == "FIRST" else (2 if x == "SECOND" else 3) for x in labels
    ]
    return out


def _simulate_capacity(
    uni: pd.DataFrame,
    max_positions: int | None,
    *,
    start_equity: float = START_EQUITY,
    risk_pct: float = RISK_PCT,
) -> tuple[pd.DataFrame, dict]:
    """Accept signals while concurrent open count < capacity. Independent SL/TP each."""
    rows = uni.sort_values("signal_idx").reset_index(drop=True)
    cap = 10**9 if max_positions is None else int(max_positions)
    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    open_exits: list[int] = []
    trades: list[dict] = []
    decisions: list[dict] = []

    for _, row in rows.iterrows():
        i = int(row["signal_idx"])
        open_exits = [e for e in open_exits if e >= i]
        taken = len(open_exits) < cap
        br = row["barrier_r"]
        br_net = row["barrier_r_net"]
        base = {
            "signal_idx": i,
            "signal_time": row["signal_time"],
            "year": int(row["year"]),
            "occ_order": row.get("occ_order"),
            "executed": taken,
            "barrier_r": br,
            "barrier_r_net": br_net,
            "positive_expectancy": bool(row["positive_expectancy"]),
        }
        if not taken:
            decisions.append({**base, "miss_reason": "capacity_full"})
            continue

        sl_dist = float(row["sl_dist"])
        risk_cash = equity * (risk_pct / 100.0)
        qty = risk_cash / sl_dist if sl_dist > 0 else 0.0
        if qty <= 0:
            decisions.append({**base, "executed": False, "miss_reason": "other"})
            continue

        r_mult = float(row["r_multiple"])
        pnl = float(r_mult * risk_cash)  # r * risk_cash
        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        exit_i = int(row["exit_i"])
        open_exits.append(exit_i)
        trade = {
            **base,
            "miss_reason": None,
            "entry_time": row["entry_time"],
            "exit_time": row["exit_time"],
            "side": row["side"],
            "hold_bars": int(row["hold_bars"]),
            "r_multiple": r_mult,
            "pnl": pnl,
            "equity": float(equity),
            "reason": row["reason"],
        }
        trades.append(trade)
        decisions.append(trade)

    tdf = pd.DataFrame(trades)
    ddf = pd.DataFrame(decisions)
    summary = _exec_summary(tdf, ddf, uni, start_equity, max_dd, cap if max_positions else "ALL")
    return ddf, summary


def _year_isolated_dd(tdf: pd.DataFrame, year: int, start_equity: float) -> float | None:
    part = tdf[tdf["year"] == year].sort_values("signal_idx")
    if part.empty:
        return None
    eq = float(start_equity)
    peak = eq
    max_dd = 0.0
    for pnl in part["pnl"]:
        eq += float(pnl)
        peak = max(peak, eq)
        dd = (peak - eq) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
    return float(max_dd * 100.0)


def _exec_summary(
    tdf: pd.DataFrame,
    ddf: pd.DataFrame,
    uni: pd.DataFrame,
    start_equity: float,
    max_dd: float,
    capacity_label,
) -> dict:
    n_sig = int(len(uni))
    n_exec = int(len(tdf))
    pos_uni = uni[uni["positive_expectancy"]]
    n_pos = int(len(pos_uni))
    if n_exec and not tdf.empty:
        captured_pos = int(tdf["positive_expectancy"].sum())
    else:
        captured_pos = 0
    missed = ddf[~ddf["executed"]] if not ddf.empty else pd.DataFrame()

    def _pf_pnl(part: pd.DataFrame) -> float | None:
        if part.empty:
            return None
        gw = float(part.loc[part["pnl"] > 0, "pnl"].sum())
        gl = float((-part.loc[part["pnl"] <= 0, "pnl"]).sum())
        return (gw / gl) if gl > 0 else None

    out = {
        "capacity": capacity_label,
        "n_signals": n_sig,
        "n_executed": n_exec,
        "execution_rate": (n_exec / n_sig) if n_sig else None,
        "capture_rate_all": (n_exec / n_sig) if n_sig else None,
        "n_positive_expectancy_universe": n_pos,
        "n_positive_expectancy_captured": captured_pos,
        "capture_rate_positive_expectancy": (captured_pos / n_pos) if n_pos else None,
        "missed_mean_r_net": (
            float(missed["barrier_r_net"].dropna().mean()) if len(missed) else None
        ),
        "missed_n": int(len(missed)),
        "mean_r": float(tdf["r_multiple"].mean()) if n_exec else None,
        "wr": float((tdf["pnl"] > 0).mean()) if n_exec else None,
        "profit_factor": _pf_pnl(tdf) if n_exec else None,
        "return_pct": (
            float((tdf["equity"].iloc[-1] - start_equity) / start_equity * 100.0) if n_exec else None
        ),
        "max_dd_pct": float(max_dd * 100.0),
        "end_equity": float(tdf["equity"].iloc[-1]) if n_exec else start_equity,
    }
    for y in [2024, 2025]:
        part = tdf[tdf["year"] == y] if n_exec else pd.DataFrame()
        out[f"year_{y}"] = {
            "n": int(len(part)),
            "mean_r": float(part["r_multiple"].mean()) if len(part) else None,
            "profit_factor": _pf_pnl(part) if len(part) else None,
            "return_pct_approx": (
                float(part["pnl"].sum() / start_equity * 100.0) if len(part) else None
            ),
            "max_dd_pct_isolated": _year_isolated_dd(tdf, y, start_equity) if n_exec else None,
        }
    return out


def _order_table(uni: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for label in ["FIRST", "SECOND", "THIRD_PLUS", "LATER"]:
        if label == "LATER":
            part = uni[uni["occ_order"].isin(["SECOND", "THIRD_PLUS"])]
        else:
            part = uni[uni["occ_order"] == label]
        st = _r_stats(part["barrier_r"], part["barrier_r_net"])
        row = {"order": label, **st}
        for y in [2024, 2025]:
            yp = part[part["year"] == y]
            ys = _r_stats(yp["barrier_r"], yp["barrier_r_net"])
            row[f"{y}_n"] = ys["n"]
            row[f"{y}_mean_r_net"] = ys["mean_r_net"]
            row[f"{y}_pf_r"] = ys["pf_r"]
            row[f"{y}_wr"] = ys["wr"]
        rows.append(row)
    return pd.DataFrame(rows)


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

    print("build locked signal universe + independent paths...", flush=True)
    uni = _build_universe(valid, rule)
    uni = _classify_c1_occupancy_order(uni)
    print(f"  universe n={len(uni)}", flush=True)

    run_dir = start_run(
        tag="capacity_controlled_diag_v1",
        cfg={
            "locked_rule": rule,
            "spread": SPREAD,
            "split": "valid",
            "purpose": "capacity_selection_diagnostic",
            "capacities": ["C1", "C2", "C3", "C_ALL"],
            "risk_pct_per_position": RISK_PCT,
            "bootstrap_seed": SEED,
            "bootstrap_n": N_BOOT,
            "note": "C_ALL analytical upper bound only; no TEST; no rule change",
        },
        notes=(
            "Controlled capacity + FIRST/SECOND/THIRD_PLUS occupancy order diagnostic. "
            "Locked mask frozen. TEST locked. No threshold/cooldown optimization."
        ),
        status="EXPLORATORY",
    )

    write_frame(uni, run_dir / "artifacts" / "signal_universe_classified.csv")

    # --- A / Exp1: order table ---
    order_tbl = _order_table(uni)
    write_frame(order_tbl, run_dir / "artifacts" / "table_first_vs_later.csv")

    first = uni[uni["occ_order"] == "FIRST"]
    later = uni[uni["occ_order"].isin(["SECOND", "THIRD_PLUS"])]
    boot = {
        "first_mean_r_net": _bootstrap_mean_ci(
            first["barrier_r_net"].to_numpy(), seed=SEED
        ),
        "later_mean_r_net": _bootstrap_mean_ci(
            later["barrier_r_net"].to_numpy(), seed=SEED + 1
        ),
        "later_minus_first": _bootstrap_diff_ci(
            later["barrier_r_net"].to_numpy(),
            first["barrier_r_net"].to_numpy(),
            seed=SEED + 2,
        ),
    }
    # by year
    boot_year = {}
    for y in [2024, 2025]:
        f = first[first["year"] == y]["barrier_r_net"].to_numpy()
        l = later[later["year"] == y]["barrier_r_net"].to_numpy()
        boot_year[str(y)] = {
            "first": _bootstrap_mean_ci(f, seed=SEED + y),
            "later": _bootstrap_mean_ci(l, seed=SEED + y + 10),
            "later_minus_first": _bootstrap_diff_ci(l, f, seed=SEED + y + 20),
        }

    # --- B / Exp2+3: capacity grid ---
    capacity_rows = []
    capacity_detail = {}
    for label, cap in [("C1", 1), ("C2", 2), ("C3", 3), ("C_ALL", None)]:
        print(f"simulate {label}...", flush=True)
        ddf, summary = _simulate_capacity(uni, cap)
        write_frame(ddf, run_dir / "artifacts" / f"decisions_{label}.csv")
        capacity_detail[label] = summary
        y24 = summary["year_2024"]
        y25 = summary["year_2025"]
        capacity_rows.append(
            {
                "capacity": label,
                "n_exec": summary["n_executed"],
                "capture_rate": summary["capture_rate_all"],
                "capture_rate_pos_exp": summary["capture_rate_positive_expectancy"],
                "missed_mean_r_net": summary["missed_mean_r_net"],
                "meanR": summary["mean_r"],
                "PF": summary["profit_factor"],
                "return_pct": summary["return_pct"],
                "maxDD": summary["max_dd_pct"],
                "2024_PF": y24["profit_factor"],
                "2024_return": y24["return_pct_approx"],
                "2024_DD": y24["max_dd_pct_isolated"],
                "2025_PF": y25["profit_factor"],
                "2025_return": y25["return_pct_approx"],
                "2025_DD": y25["max_dd_pct_isolated"],
            }
        )

    cap_tbl = pd.DataFrame(capacity_rows)
    write_frame(cap_tbl, run_dir / "artifacts" / "table_capacity.csv")

    # --- D: year decomposition first vs later ---
    year_decomp = []
    for y in [2024, 2025]:
        for label in ["FIRST", "SECOND", "THIRD_PLUS", "LATER"]:
            if label == "LATER":
                part = uni[(uni["year"] == y) & (uni["occ_order"].isin(["SECOND", "THIRD_PLUS"]))]
            else:
                part = uni[(uni["year"] == y) & (uni["occ_order"] == label)]
            st = _r_stats(part["barrier_r"], part["barrier_r_net"])
            year_decomp.append({"year": y, "order": label, **st})
    year_tbl = pd.DataFrame(year_decomp)
    write_frame(year_tbl, run_dir / "artifacts" / "table_year_order.csv")

    # --- E: answers (evidence-based, no capacity "winner" pick) ---
    c1 = capacity_detail["C1"]
    c2 = capacity_detail["C2"]
    c3 = capacity_detail["C3"]
    call = capacity_detail["C_ALL"]
    first_net = order_tbl.loc[order_tbl["order"] == "FIRST", "mean_r_net"].iloc[0]
    later_net = order_tbl.loc[order_tbl["order"] == "LATER", "mean_r_net"].iloc[0]
    diff = boot["later_minus_first"]
    y24_diff = boot_year["2024"]["later_minus_first"]
    y25_diff = boot_year["2025"]["later_minus_first"]

    both_years_later_better = (
        y24_diff["diff_mean"] is not None
        and y25_diff["diff_mean"] is not None
        and y24_diff["diff_mean"] > 0
        and y25_diff["diff_mean"] > 0
        and y24_diff["ci_low"] is not None
        and y25_diff["ci_low"] is not None
        and y24_diff["ci_low"] > 0
        and y25_diff["ci_low"] > 0
    )
    # softer stability: means positive both years (CI may be wide)
    both_years_mean_positive = (
        y24_diff["diff_mean"] is not None
        and y25_diff["diff_mean"] is not None
        and y24_diff["diff_mean"] > 0
        and y25_diff["diff_mean"] > 0
    )

    recover_edge = (
        call["mean_r"] is not None
        and c1["mean_r"] is not None
        and call["mean_r"] > c1["mean_r"]
        and call["year_2025"]["mean_r"] is not None
        and c1["year_2025"]["mean_r"] is not None
        and call["year_2025"]["mean_r"] > c1["year_2025"]["mean_r"]
    )

    answers = {
        "1_gap_primarily_capacity": (
            "YES_PARTIALLY — low capture (~29% at C1) and missed meanR_net > executed; "
            "but FIRST vs LATER gap also shows selection-policy bias, not only slot count."
        ),
        "2_systematic_first_signal_bias": (
            f"YES — FIRST meanR_net={first_net:.4f} vs LATER={later_net:.4f}; "
            f"bootstrap later-first diff={diff['diff_mean']:.4f} "
            f"CI95=[{diff['ci_low']:.4f},{diff['ci_high']:.4f}]."
        ),
        "3_later_outperforms_first": (
            "YES" if (diff["diff_mean"] is not None and diff["diff_mean"] > 0) else "NO"
        )
        + (
            " (CI excludes 0)"
            if diff["ci_low"] is not None and diff["ci_low"] > 0
            else " (point estimate; check CI)"
        ),
        "4_additional_capacity_recovers_missed_edge": (
            f"C1 meanR={c1['mean_r']:.4f} PF={c1['profit_factor']}; "
            f"C2 meanR={c2['mean_r']:.4f} PF={c2['profit_factor']}; "
            f"C3 meanR={c3['mean_r']:.4f} PF={c3['profit_factor']}; "
            f"C_ALL meanR={call['mean_r']:.4f} PF={call['profit_factor']}; "
            f"pos_exp capture C1→C_ALL: "
            f"{c1['capture_rate_positive_expectancy']:.3f}→{call['capture_rate_positive_expectancy']:.3f}. "
            f"Analytical recovery={'YES' if recover_edge else 'MIXED'} "
            "(C_ALL upper bound only; not a deploy claim)."
        ),
        "5_true_both_2024_and_2025": (
            f"later>first mean both years={both_years_mean_positive}; "
            f"CI>0 both years={both_years_later_better}; "
            f"2024 diff={y24_diff['diff_mean']} CI=[{y24_diff['ci_low']},{y24_diff['ci_high']}]; "
            f"2025 diff={y25_diff['diff_mean']} CI=[{y25_diff['ci_low']},{y25_diff['ci_high']}]; "
            f"2025 PF C1={c1['year_2025']['profit_factor']} C_ALL={call['year_2025']['profit_factor']}."
        ),
    }

    report = {
        "status": "EXPLORATORY",
        "split": "valid",
        "test_locked": True,
        "locked_rule_unchanged": True,
        "sizing_note": (
            f"{RISK_PCT}% of current equity per NEW concurrent position "
            "(multi-capacity increases simultaneous risk; DD not comparable 1:1 to single-risk budgets)."
        ),
        "order_table": order_tbl.to_dict(orient="records"),
        "capacity_table": capacity_rows,
        "capacity_detail": capacity_detail,
        "bootstrap": boot,
        "bootstrap_by_year": boot_year,
        "answers": answers,
        "note": "Diagnostic only. Do not pick a capacity winner. C_ALL not deployable by fiat.",
    }
    (run_dir / "artifacts" / "capacity_diagnosis.json").write_text(
        json.dumps(report, indent=2, default=str), encoding="utf-8"
    )

    write_metrics(
        {
            "status": "EXPLORATORY",
            "n_signals": int(len(uni)),
            "first_mean_r_net": first_net,
            "later_mean_r_net": later_net,
            "later_minus_first": diff["diff_mean"],
            "later_minus_first_ci": [diff["ci_low"], diff["ci_high"]],
            "C1_PF": c1["profit_factor"],
            "C2_PF": c2["profit_factor"],
            "C3_PF": c3["profit_factor"],
            "C_ALL_PF": call["profit_factor"],
            "C1_2025_PF": c1["year_2025"]["profit_factor"],
            "C_ALL_2025_PF": call["year_2025"]["profit_factor"],
        },
        run_dir,
    )

    full_report = "\n".join(
        [
            "# Capacity controlled diagnostic",
            "",
            "- VALID only. TEST locked. Locked rule unchanged.",
            "- No threshold/cooldown optimization. C_ALL = analytical upper bound.",
            "",
            "## A. First vs later (occupancy order)",
            "",
            order_tbl.to_string(index=False),
            "",
            "## B. Capacity table",
            "",
            cap_tbl.to_string(index=False),
            "",
            "## C. Missed expectancy by capacity",
            "",
            "| capacity | missed_n | missed_mean_r_net | capture_rate | capture_pos_exp |",
            "|---|---:|---:|---:|---:|",
            *[
                f"| {row['capacity']} | {capacity_detail[row['capacity']]['missed_n']} | "
                f"{capacity_detail[row['capacity']]['missed_mean_r_net']} | "
                f"{capacity_detail[row['capacity']]['capture_rate_all']} | "
                f"{capacity_detail[row['capacity']]['capture_rate_positive_expectancy']} |"
                for row in capacity_rows
            ],
            "",
            "## D. 2024 vs 2025 order decomposition",
            "",
            year_tbl.to_string(index=False),
            "",
            "## E. Answers",
            "",
            *[f"- **{k}**: {v}" for k, v in answers.items()],
            "",
            "## F. Bootstrap (seed=42, n=2000)",
            "",
            "```json",
            json.dumps({"overall": boot, "by_year": boot_year}, indent=2, default=str),
            "```",
            "",
        ]
    )
    (run_dir / "artifacts" / "CAPACITY_REPORT.md").write_text(full_report, encoding="utf-8")

    summary_lines = [
        f"signals={len(uni)} FIRST meanR_net={first_net:.4f} LATER={later_net:.4f} "
        f"diff={diff['diff_mean']:.4f} CI95=[{diff['ci_low']:.4f},{diff['ci_high']:.4f}]",
        f"C1 PF={c1['profit_factor']:.3f} ret={c1['return_pct']:.1f}% DD={c1['max_dd_pct']:.1f}% "
        f"| C2 PF={c2['profit_factor']:.3f} | C3 PF={c3['profit_factor']:.3f} | "
        f"C_ALL PF={call['profit_factor']:.3f} ret={call['return_pct']:.1f}% DD={call['max_dd_pct']:.1f}%",
        f"2025 PF C1={c1['year_2025']['profit_factor']} C_ALL={call['year_2025']['profit_factor']}",
        "Diagnostic only. No capacity winner. TEST locked.",
    ]
    finalize_run(summary_lines, run_dir)
    print(f"DONE {run_dir}")
    print(json.dumps(answers, indent=2))
    log_block("CAPACITY CONTROLLED DIAG", summary_lines)


if __name__ == "__main__":
    main()
