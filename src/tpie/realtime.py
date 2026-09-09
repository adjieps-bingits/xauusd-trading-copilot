"""Realtime observe-only monitor with comprehensive CMD + file logs."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from tpie.features import build_feature_matrix
from tpie.logging_util import log, log_block, ts
from tpie.mt5_data import fetch_m15_latest, init_mt5, resolve_symbol, shutdown_mt5
from tpie.pipeline import PROJECT_ROOT
from tpie.risk import size_from_probability
from tpie.utils import load_config


def _load_model(cfg: dict):
    rt = cfg.get("realtime", {})
    model_path = PROJECT_ROOT / rt.get("model_path", "models/best_model.joblib")
    feat_path = PROJECT_ROOT / rt.get("feature_list_path", "models/best_features.json")
    if not feat_path.exists():
        raise FileNotFoundError(
            f"Missing {feat_path}. Run: python -m tpie ablation  (saves best model after real build)"
        )
    meta = json.loads(feat_path.read_text(encoding="utf-8"))
    features = meta["features"]
    families = meta.get("families", cfg.get("realtime", {}).get("families", ["technical"]))

    pkl = PROJECT_ROOT / "models" / "best_model.pkl"
    if model_path.exists():
        import joblib

        model = joblib.load(model_path)
    elif pkl.exists():
        import pickle

        with open(pkl, "rb") as f:
            model = pickle.load(f)
    else:
        raise FileNotFoundError(f"Missing model file: {model_path}")
    return model, features, families, meta.get("model_name", "?")


def _append_file_log(log_dir: Path, line: str) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    path = log_dir / f"realtime_{day}.log"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def format_snapshot(
    row: pd.Series,
    proba: float,
    decision: dict,
    model_name: str,
    families: list[str],
) -> str:
    trend = "bull" if int(row.get("trend_bull_20_50", 0)) == 1 else "bear"
    rsi = row.get("rsi", float("nan"))
    atr = row.get("atr", float("nan"))
    fib = row.get("dist_fib_618_atr", float("nan"))
    close = row.get("close", float("nan"))
    dt = row.get("datetime", "")
    action = "WATCH" if decision["action"] == "TRADE" else "NO_TRADE"
    return (
        f"[{dt}] XAUUSD M15 close={close:.2f}\n"
        f" trend={trend} RSI={rsi:.1f} ATR={atr:.2f} dist_fib618={fib:.2f}ATR\n"
        f" P(rev)={proba:.3f} bucket={decision.get('bucket', '-')} action={action} "
        f"risk={decision.get('risk_pct', 0):.2f}%\n"
        f" model={model_name} confluence={'+'.join(families)} | mode=OBSERVE_ONLY"
    )


def run_realtime(cfg: dict | None = None, once: bool = False) -> int:
    cfg = cfg or load_config()
    rt = cfg.get("realtime", {})
    poll = int(rt.get("poll_seconds", 30))
    lookback = int(rt.get("lookback_bars", 500))
    log_dir = PROJECT_ROOT / rt.get("log_dir", "logs")

    model, features, families, model_name = _load_model(cfg)
    candidates = cfg.get("data_source", {}).get("symbol_candidates", ["XAUUSD"])

    init_mt5()
    last_bar_time = None
    try:
        symbol = resolve_symbol(candidates)
        log_block(
            "REALTIME MONITOR (OBSERVE ONLY)",
            [
                f"symbol={symbol}",
                f"model={model_name}",
                f"families={families}",
                f"poll={poll}s lookback={lookback}",
                "NO ORDERS will be sent",
            ],
        )
        while True:
            raw = fetch_m15_latest(symbol, bars=lookback)
            # drop forming candle: use last closed bar = iloc[-2] if available
            if len(raw) < 50:
                log("not enough bars yet")
                time.sleep(poll)
                continue
            closed = raw.iloc[:-1].copy()
            bar_time = pd.to_datetime(closed["datetime"].iloc[-1], utc=True)
            if last_bar_time is not None and bar_time <= last_bar_time:
                time.sleep(poll)
                if once:
                    return 0
                continue

            feats = build_feature_matrix(closed, cfg, families=families)
            row = feats.iloc[-1]
            missing = [c for c in features if c not in feats.columns or pd.isna(row.get(c))]
            if missing:
                log(f"skip bar {bar_time}: missing features example={missing[:5]}")
                last_bar_time = bar_time
                continue

            X = row[features].to_frame().T.astype(float)
            proba = float(model.predict_proba(X)[:, 1][0])
            decision = size_from_probability(proba, cfg)
            text = format_snapshot(row, proba, decision, model_name, families)
            print("", flush=True)
            print(text, flush=True)
            _append_file_log(log_dir, f"{ts()} | {text.replace(chr(10), ' | ')}")
            last_bar_time = bar_time
            if once:
                return 0
            time.sleep(poll)
    finally:
        shutdown_mt5()
    return 0
