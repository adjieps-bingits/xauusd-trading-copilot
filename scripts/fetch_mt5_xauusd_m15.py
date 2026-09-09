#!/usr/bin/env python
"""Fetch ~10 years XAUUSD M15 from MetaTrader5 -> data/raw/xauusd_m15.csv

Requires:
  - MetaTrader5 terminal running and logged in
  - pip install MetaTrader5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.logging_util import log, write_json
from tpie.mt5_data import fetch_m15_history, init_mt5, resolve_symbol, shutdown_mt5
from tpie.pipeline import DEFAULT_RAW, write_frame
from tpie.utils import load_config
from tpie.validate import validate_ohlcv


def main() -> int:
    p = argparse.ArgumentParser(description="Fetch XAUUSD M15 history from MT5")
    p.add_argument("--years", type=float, default=10.0)
    p.add_argument("--output", default=str(DEFAULT_RAW))
    p.add_argument("--symbol", default=None, help="Force symbol, else try config candidates")
    p.add_argument("--mt5-path", default=None, help="Optional path to terminal64.exe")
    p.add_argument("--config", default=None)
    args = p.parse_args()

    cfg = load_config(args.config) if args.config else load_config()
    candidates = [args.symbol] if args.symbol else cfg.get("data_source", {}).get(
        "symbol_candidates", ["XAUUSD"]
    )
    candidates = [c for c in candidates if c]

    init_mt5(args.mt5_path)
    try:
        symbol = resolve_symbol(candidates)
        df = fetch_m15_history(symbol, years=int(args.years))
        report = validate_ohlcv(df, expected_years=float(args.years))
        out = write_frame(df, args.output)
        meta_path = write_json(
            Path(args.output).with_suffix(".meta.json"),
            {"symbol": symbol, "source": "mt5", **report},
        )
        log(f"wrote OHLCV -> {out}")
        log(f"wrote meta  -> {meta_path}")
    finally:
        shutdown_mt5()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
