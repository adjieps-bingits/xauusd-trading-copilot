"""Probability-driven trading backtest (SL/TP + spread).

Uses saved model (default Model C) and approach_dir to choose side:
  approach up  -> SHORT on high P(reversal)
  approach down -> LONG on high P(reversal)
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from tpie.logging_util import log, log_block, write_json
from tpie.models.ablation import chronological_split
from tpie.pipeline import PROJECT_ROOT
from tpie.splits import resolve_split_bounds
from tpie.utils import load_config


def load_best_model(model_dir: Path | None = None):
    model_dir = model_dir or (PROJECT_ROOT / "models")
    meta_path = model_dir / "best_features.json"
    model_path = model_dir / "best_model.joblib"
    if not meta_path.exists() or not model_path.exists():
        raise FileNotFoundError(
            f"Missing model artifacts in {model_dir}. Run: python -m tpie ablation"
        )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    model = joblib.load(model_path)
    return model, meta


def _session_ok(row_sessions: dict[str, float], mode: str) -> bool:
    mode = (mode or "any").lower()
    if mode in {"", "any", "none"}:
        return True
    if mode == "overlap":
        return float(row_sessions.get("session_overlap", 0) or 0) >= 0.5
    if mode in {"london_ny", "active"}:
        return (
            float(row_sessions.get("session_london", 0) or 0) >= 0.5
            or float(row_sessions.get("session_newyork", 0) or 0) >= 0.5
            or float(row_sessions.get("session_overlap", 0) or 0) >= 0.5
        )
    if mode == "london":
        return float(row_sessions.get("session_london", 0) or 0) >= 0.5
    if mode == "newyork":
        return float(row_sessions.get("session_newyork", 0) or 0) >= 0.5
    return True


def _min_fib_dist(df: pd.DataFrame, i: int) -> float:
    cols = [c for c in df.columns if c.startswith("dist_fib_") and c.endswith("_atr")]
    if not cols:
        return float("inf")
    vals = [float(df[c].iloc[i]) for c in cols if np.isfinite(df[c].iloc[i])]
    return min(vals) if vals else float("inf")


def _simulate(
    df: pd.DataFrame,
    proba: np.ndarray,
    *,
    min_p: float,
    sl_atr: float,
    tp_atr: float,
    max_hold: int,
    spread: float,
    one_position: bool,
    start_equity: float,
    risk_pct: float,
    cooldown_bars: int = 0,
    side_mode: str = "fade",
    session_mode: str = "any",
    max_fib_dist_atr: float | None = None,
) -> tuple[pd.DataFrame, dict]:
    close = df["close"].to_numpy(float)
    high = df["high"].to_numpy(float)
    low = df["low"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    approach = df["approach_dir"].to_numpy(float)
    times = pd.to_datetime(df["datetime"], utc=True).to_numpy()

    trades = []
    equity = float(start_equity)
    peak = equity
    max_dd = 0.0
    i = 0
    n = len(df)
    busy_until = -1
    side_mode = (side_mode or "fade").lower()
    session_mode = (session_mode or "any").lower()
    fib_cap = None if max_fib_dist_atr is None else float(max_fib_dist_atr)

    while i < n - 1:
        if one_position and i <= busy_until:
            i += 1
            continue
        p = proba[i]
        ad = approach[i]
        a = atr[i]
        if (
            not np.isfinite(p)
            or not np.isfinite(a)
            or a <= 0
            or p < min_p
        ):
            i += 1
            continue
        # fade modes need a non-flat approach; directional *_any does not
        if side_mode not in {"short_any", "long_any"} and ad == 0:
            i += 1
            continue

        sess = {
            "session_overlap": float(df["session_overlap"].iloc[i]) if "session_overlap" in df.columns else 0.0,
            "session_london": float(df["session_london"].iloc[i]) if "session_london" in df.columns else 0.0,
            "session_newyork": float(df["session_newyork"].iloc[i]) if "session_newyork" in df.columns else 0.0,
        }
        if not _session_ok(sess, session_mode):
            i += 1
            continue
        if fib_cap is not None:
            if _min_fib_dist(df, i) > fib_cap:
                i += 1
                continue

        if side_mode == "short_any":
            side = -1
        elif side_mode == "long_any":
            side = 1
        elif side_mode == "short":
            # fade shorts only (approach was up)
            if ad <= 0:
                i += 1
                continue
            side = -1
        elif side_mode == "long":
            if ad >= 0:
                i += 1
                continue
            side = 1
        else:
            side = -1 if ad > 0 else 1  # fade approach

        # Signal at bar i close → enter next bar open (no same-bar lookahead fill)
        if i + 1 >= n:
            break
        if "open" in df.columns:
            entry = float(df["open"].iloc[i + 1])
        else:
            entry = close[i + 1]
        # pay half spread on entry (bid/ask)
        entry_fill = entry + (spread / 2.0) * side
        sl_dist = sl_atr * a
        tp_dist = tp_atr * a
        if side > 0:
            sl = entry_fill - sl_dist
            tp = entry_fill + tp_dist
        else:
            sl = entry_fill + sl_dist
            tp = entry_fill - tp_dist

        risk_cash = equity * (risk_pct / 100.0)
        qty = risk_cash / sl_dist if sl_dist > 0 else 0.0
        if qty <= 0:
            i += 1
            continue

        exit_price = None
        exit_i = None
        reason = "time"
        last = min(i + 1 + max_hold, n - 1)
        for j in range(i + 2, last + 1):  # manage from bar after entry
            if side > 0:
                hit_sl = low[j] <= sl
                hit_tp = high[j] >= tp
            else:
                hit_sl = high[j] >= sl
                hit_tp = low[j] <= tp
            if hit_sl and hit_tp:
                # conservative: assume SL first
                exit_price = sl
                exit_i = j
                reason = "sl_both"
                break
            if hit_sl:
                exit_price = sl
                exit_i = j
                reason = "sl"
                break
            if hit_tp:
                exit_price = tp
                exit_i = j
                reason = "tp"
                break
        if exit_price is None:
            exit_i = last
            exit_price = close[exit_i]
            reason = "time"

        # half spread on exit against us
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
                "entry_time": str(times[i + 1]),
                "signal_time": str(times[i]),
                "exit_time": str(times[exit_i]),
                "side": "LONG" if side > 0 else "SHORT",
                "proba": float(p),
                "entry": float(entry_fill),
                "exit": float(exit_fill),
                "sl": float(sl),
                "tp": float(tp),
                "atr": float(a),
                "qty": float(qty),
                "pnl": float(pnl_cash),
                "r_multiple": float(r_mult),
                "reason": reason,
                "equity": float(equity),
            }
        )
        cool = max(0, int(cooldown_bars))
        busy_until = exit_i + cool
        i = exit_i + 1 + cool if one_position else i + 1

    tdf = pd.DataFrame(trades)
    summary = _summarize(tdf, start_equity, max_dd, min_p, sl_atr, tp_atr, spread)
    summary["cooldown_bars"] = int(cooldown_bars)
    summary["side_mode"] = side_mode
    summary["session_mode"] = session_mode
    summary["max_fib_dist_atr"] = fib_cap
    return tdf, summary


def _summarize(
    tdf: pd.DataFrame,
    start_equity: float,
    max_dd: float,
    min_p: float,
    sl_atr: float,
    tp_atr: float,
    spread: float,
) -> dict:
    if tdf.empty:
        return {
            "n_trades": 0,
            "message": "No trades triggered. Try lower --min-probability.",
            "min_probability": min_p,
            "sl_atr": sl_atr,
            "tp_atr": tp_atr,
            "spread_price": spread,
        }
    wins = tdf[tdf["pnl"] > 0]
    losses = tdf[tdf["pnl"] <= 0]
    gross_win = float(wins["pnl"].sum()) if len(wins) else 0.0
    gross_loss = float((-losses["pnl"]).sum()) if len(losses) else 0.0
    pf = (gross_win / gross_loss) if gross_loss > 0 else float("inf")
    end_eq = float(tdf["equity"].iloc[-1])
    ret = (end_eq - start_equity) / start_equity * 100.0
    return {
        "n_trades": int(len(tdf)),
        "winrate": float((tdf["pnl"] > 0).mean()),
        "avg_r": float(tdf["r_multiple"].mean()),
        "profit_factor": float(pf) if np.isfinite(pf) else None,
        "net_pnl": float(tdf["pnl"].sum()),
        "start_equity": start_equity,
        "end_equity": end_eq,
        "return_pct": float(ret),
        "max_drawdown_pct": float(max_dd * 100.0),
        "min_probability": min_p,
        "sl_atr": sl_atr,
        "tp_atr": tp_atr,
        "spread_price": spread,
        "exits": tdf["reason"].value_counts().to_dict(),
    }


def run_backtest(cfg: dict | None = None, split: str | None = None) -> tuple[pd.DataFrame, dict]:
    cfg = cfg or load_config()
    bt = cfg.get("backtest", {})
    split = split or bt.get("split", "test")

    gold = PROJECT_ROOT / "data" / "gold" / "dataset.parquet"
    df = pd.read_parquet(gold)
    model, meta = load_best_model()
    feats = meta["features"]
    missing = [c for c in feats if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset missing model features: {missing[:5]}")

    splits = chronological_split(df, cfg)
    if split not in splits:
        raise ValueError(f"Unknown split {split}")
    part = splits[split].dropna(subset=feats + ["approach_dir", "atr", "close", "high", "low"]).copy()
    if part.empty:
        raise ValueError(f"Split '{split}' empty")

    X = part[feats]
    proba = model.predict_proba(X)[:, 1]

    bounds = resolve_split_bounds(cfg)
    log_block(
        "BACKTEST START",
        [
            f"model={meta.get('model_name')} families={meta.get('families')}",
            f"split={split} bars={len(part)}",
            f"train_end={bounds['train_end'].date()} valid_end={bounds['valid_end'].date()} "
            f"test_end={bounds['test_end'].date()}",
            f"min_p={bt.get('min_probability', 0.65)} sl={bt.get('sl_atr', 1.0)}ATR "
            f"tp={bt.get('tp_atr', 1.5)}ATR spread={bt.get('spread_price', 0.3)} "
            f"cooldown={bt.get('cooldown_bars', 0)} side={bt.get('side_mode', 'fade')} "
            f"session={bt.get('session_mode', 'any')} max_fib_dist={bt.get('max_fib_dist_atr')}",
        ],
    )

    trades, summary = _simulate(
        part.reset_index(drop=True),
        proba,
        min_p=float(bt.get("min_probability", 0.65)),
        sl_atr=float(bt.get("sl_atr", 1.0)),
        tp_atr=float(bt.get("tp_atr", 1.5)),
        max_hold=int(bt.get("max_hold_bars", 16)),
        spread=float(bt.get("spread_price", 0.30)),
        one_position=bool(bt.get("one_position", True)),
        start_equity=float(bt.get("starting_equity", 10000.0)),
        risk_pct=float(bt.get("risk_per_trade_pct", cfg.get("risk", {}).get("risk_per_trade_pct", 1.0))),
        cooldown_bars=int(bt.get("cooldown_bars", 0)),
        side_mode=str(bt.get("side_mode", "fade")),
        session_mode=str(bt.get("session_mode", "any")),
        max_fib_dist_atr=(
            None
            if bt.get("max_fib_dist_atr") is None
            else float(bt.get("max_fib_dist_atr"))
        ),
    )
    summary["model_name"] = meta.get("model_name")
    summary["split"] = split
    summary["n_bars"] = int(len(part))
    return trades, summary


def print_backtest_report(summary: dict, trades: pd.DataFrame) -> None:
    if summary.get("n_trades", 0) == 0:
        log_block("BACKTEST RESULT", [summary.get("message", "no trades")])
        return
    lines = [
        f"model={summary.get('model_name')} split={summary.get('split')}",
        f"trades={summary['n_trades']}",
        f"winrate={100 * summary['winrate']:.2f}%",
        f"avg_R={summary['avg_r']:.3f}",
        f"profit_factor={summary['profit_factor']:.3f}" if summary.get("profit_factor") else "profit_factor=inf",
        f"net_pnl={summary['net_pnl']:.2f}",
        f"equity {summary['start_equity']:.0f} -> {summary['end_equity']:.2f} "
        f"({summary['return_pct']:+.2f}%)",
        f"max_DD={summary['max_drawdown_pct']:.2f}%",
        f"exits={summary.get('exits')}",
        f"params min_p={summary['min_probability']} SL={summary['sl_atr']}ATR "
        f"TP={summary['tp_atr']}ATR spread={summary['spread_price']}",
    ]
    # simple gate
    pf = summary.get("profit_factor") or 0.0
    dd = summary.get("max_drawdown_pct") or 100.0
    if pf >= 1.15 and dd <= 25.0 and summary["return_pct"] > 0:
        lines.append("GATE: PASS (edge survives costs under these assumptions)")
    else:
        lines.append("GATE: FAIL / WEAK - jangan pakai duit dulu")
    log_block("BACKTEST RESULT", lines)
    if not trades.empty:
        log("last 5 trades:")
        print(trades.tail(5).to_string(index=False))
