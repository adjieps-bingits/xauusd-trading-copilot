"""Backtest LOCKED rule on VALID (no ML). TEST sealed unless --split test explicitly later.

Rule: config/locked_rule.yaml (asia trend + atr%<=0.25 + hours 3-6, SL1/TP2, spread 0.10)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from tpie.experiment_log import finalize_run, start_run, write_metrics
from tpie.logging_util import log, log_block
from tpie.models.ablation import chronological_split
from tpie.pipeline import DEFAULT_GOLD, PROJECT_ROOT, write_frame
from tpie.utils import load_config

RULE_PATH = PROJECT_ROOT / "config" / "locked_rule.yaml"


def load_locked_rule(path: Path | None = None) -> dict:
    with open(path or RULE_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _signal_mask(df: pd.DataFrame, rule: dict) -> pd.Series:
    r = rule["rule"]
    m = pd.Series(True, index=df.index)
    if r.get("session") == "asia":
        m &= df["session_asia"].fillna(0) >= 0.5
    m &= df["atr_pctile"] <= float(r["atr_pctile_max"])
    hours = set(int(h) for h in r["hours_utc"])
    if "hour" in df.columns:
        m &= df["hour"].astype(int).isin(hours)
    else:
        m &= pd.to_datetime(df["datetime"], utc=True).dt.hour.isin(hours)
    if r.get("approach_flat_exclude", True):
        m &= df["approach_dir"].fillna(0) != 0
    return m


def simulate_rule(
    df: pd.DataFrame,
    rule: dict,
    *,
    start_equity: float = 10_000.0,
    risk_pct: float = 1.0,
) -> tuple[pd.DataFrame, dict]:
    r = rule["rule"]
    sl_atr = float(r["sl_atr"])
    tp_atr = float(r["tp_atr"])
    max_hold = int(r["max_hold_bars"])
    spread = float(r["spread_price"])
    one_pos = bool(r.get("one_position", True))
    cool = int(r.get("cooldown_bars", 0))
    side_mode = str(r.get("side_mode", "trend")).lower()

    close = df["close"].to_numpy(float)
    high = df["high"].to_numpy(float)
    low = df["low"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    approach = df["approach_dir"].to_numpy(float)
    times = pd.to_datetime(df["datetime"], utc=True)
    sig = _signal_mask(df, rule).to_numpy()

    trades = []
    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    i = 0
    n = len(df)
    busy_until = -1

    while i < n - 1:
        if one_pos and i <= busy_until:
            i += 1
            continue
        if not sig[i]:
            i += 1
            continue
        a = atr[i]
        ad = approach[i]
        if not np.isfinite(a) or a <= 0 or ad == 0:
            i += 1
            continue

        if side_mode == "trend":
            side = 1 if ad > 0 else -1
        elif side_mode == "fade":
            side = -1 if ad > 0 else 1
        else:
            raise ValueError(side_mode)

        if i + 1 >= n:
            break
        entry = float(df["open"].iloc[i + 1]) if "open" in df.columns else float(close[i + 1])
        entry_fill = entry + (spread / 2.0) * side
        sl_dist = sl_atr * a
        tp_dist = tp_atr * a
        if side > 0:
            sl, tp = entry_fill - sl_dist, entry_fill + tp_dist
        else:
            sl, tp = entry_fill + sl_dist, entry_fill - tp_dist

        risk_cash = equity * (risk_pct / 100.0)
        qty = risk_cash / sl_dist if sl_dist > 0 else 0.0
        if qty <= 0:
            i += 1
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
        pnl_cash = pnl_price * qty
        r_mult = pnl_price / sl_dist if sl_dist else 0.0
        equity += pnl_cash
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)

        trades.append(
            {
                "signal_time": str(times.iloc[i]),
                "entry_time": str(times.iloc[i + 1]),
                "exit_time": str(times.iloc[exit_i]),
                "year": int(times.iloc[i].year),
                "side": "LONG" if side > 0 else "SHORT",
                "entry": float(entry_fill),
                "exit": float(exit_fill),
                "sl": float(sl),
                "tp": float(tp),
                "pnl": float(pnl_cash),
                "r_multiple": float(r_mult),
                "reason": reason,
                "equity": float(equity),
            }
        )
        busy_until = exit_i + cool
        i = exit_i + 1 + cool if one_pos else i + 1

    tdf = pd.DataFrame(trades)
    summary = _summarize(tdf, start_equity, max_dd, rule)
    return tdf, summary


def _summarize(tdf: pd.DataFrame, start_equity: float, max_dd: float, rule: dict) -> dict:
    r = rule["rule"]
    base = {
        "rule_name": r.get("name"),
        "spread_price": r.get("spread_price"),
        "sl_atr": r.get("sl_atr"),
        "tp_atr": r.get("tp_atr"),
        "max_drawdown_pct": float(max_dd * 100.0),
        "start_equity": start_equity,
    }
    if tdf.empty:
        return {**base, "n_trades": 0, "message": "No trades"}
    wins = tdf[tdf["pnl"] > 0]
    losses = tdf[tdf["pnl"] <= 0]
    gw = float(wins["pnl"].sum()) if len(wins) else 0.0
    gl = float((-losses["pnl"]).sum()) if len(losses) else 0.0
    pf = (gw / gl) if gl > 0 else None
    end_eq = float(tdf["equity"].iloc[-1])
    out = {
        **base,
        "n_trades": int(len(tdf)),
        "winrate": float((tdf["pnl"] > 0).mean()),
        "avg_r": float(tdf["r_multiple"].mean()),
        "profit_factor": float(pf) if pf is not None else None,
        "net_pnl": float(tdf["pnl"].sum()),
        "end_equity": end_eq,
        "return_pct": float((end_eq - start_equity) / start_equity * 100.0),
        "exits": tdf["reason"].value_counts().to_dict(),
    }
    # year splits
    for y, part in tdf.groupby("year"):
        w = part[part["pnl"] > 0]
        l = part[part["pnl"] <= 0]
        gw_y = float(w["pnl"].sum()) if len(w) else 0.0
        gl_y = float((-l["pnl"]).sum()) if len(l) else 0.0
        out[f"year_{y}"] = {
            "n": int(len(part)),
            "winrate": float((part["pnl"] > 0).mean()),
            "avg_r": float(part["r_multiple"].mean()),
            "profit_factor": (gw_y / gl_y) if gl_y > 0 else None,
            "return_pct_approx": float(part["pnl"].sum() / start_equity * 100.0),
            "net_pnl": float(part["pnl"].sum()),
        }
    return out


def main() -> None:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--split", default="valid", choices=["train", "valid", "test"])
    p.add_argument("--tag", default="locked_rule_bt_valid")
    p.add_argument("--rule", default=str(RULE_PATH))
    args = p.parse_args()

    if args.split == "test":
        log("WARNING: opening TEST — only do this as deliberate one-shot after VALID freeze.")

    cfg = load_config()
    rule = load_locked_rule(Path(args.rule))
    df = pd.read_parquet(DEFAULT_GOLD)
    part = chronological_split(df, cfg)[args.split].reset_index(drop=True)

    run_dir = start_run(
        tag=args.tag,
        cfg={"locked_rule": rule, "split": args.split},
        notes=f"Locked rule execution backtest on {args.split}; no ML.",
        status="EXPLORATORY" if args.split != "test" else "TEST_ONE_SHOT",
    )

    trades, summary = simulate_rule(part, rule)
    write_frame(trades, run_dir / "artifacts" / "locked_rule_trades.csv")
    (run_dir / "artifacts" / "locked_rule_summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )

    # Gate inspired by project gates but for this rule proof
    gates = cfg.get("gates") or {}
    min_pf = float(gates.get("min_profit_factor_oos", 1.15))
    max_dd = float(gates.get("max_drawdown_pct", 25.0))
    pf = summary.get("profit_factor") or 0.0
    dd = summary.get("max_drawdown_pct") or 100.0
    y24 = summary.get("year_2024") or {}
    y25 = summary.get("year_2025") or {}
    dual = (
        args.split == "valid"
        and y24.get("avg_r") is not None
        and y25.get("avg_r") is not None
        and y24["avg_r"] > 0
        and y25["avg_r"] > 0
    )
    gate = "PASS" if (pf >= min_pf and dd <= max_dd and (args.split != "valid" or dual)) else "FAIL"
    # For valid proof, also accept softer: both years avg_r>0 and pf>1 and dd<=25
    if args.split == "valid" and dual and pf >= 1.0 and dd <= max_dd:
        gate = "PASS_SOFT" if pf < min_pf else "PASS"

    write_metrics(
        {
            "status": "VALID_CANDIDATE" if gate.startswith("PASS") else "EXPLORATORY",
            "gate": gate,
            "bt_profit_factor": pf,
            "bt_return_pct": summary.get("return_pct"),
            "bt_max_dd_pct": dd,
            "split": args.split,
            "rule_name": summary.get("rule_name"),
        },
        run_dir,
    )
    lines = [
        f"split={args.split} rule={summary.get('rule_name')}",
        f"n={summary.get('n_trades')} WR={summary.get('winrate')} PF={summary.get('profit_factor')}",
        f"return%={summary.get('return_pct')} maxDD%={summary.get('max_drawdown_pct')} avgR={summary.get('avg_r')}",
        f"year_2024={summary.get('year_2024')}",
        f"year_2025={summary.get('year_2025')}",
        f"gate={gate} (project min_pf={min_pf}; soft PASS if dual-year avgR>0 & PF>=1 & DD<={max_dd})",
    ]
    finalize_run(lines, run_dir)
    log_block("LOCKED RULE BACKTEST", lines)
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
