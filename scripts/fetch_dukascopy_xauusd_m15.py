#!/usr/bin/env python
"""Fetch ~10y XAUUSD M15 from Dukascopy (no MT5 install)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.dukascopy import fetch_xauusd_m15
from tpie.logging_util import log, write_json
from tpie.pipeline import DEFAULT_RAW, write_frame
from tpie.validate import validate_ohlcv


def main() -> int:
    p = argparse.ArgumentParser(description="Fetch XAUUSD M15 from Dukascopy (no MT5)")
    p.add_argument("--years", type=float, default=10.0)
    p.add_argument("--output", default=str(DEFAULT_RAW))
    p.add_argument("--symbol", default="XAUUSD")
    p.add_argument("--sleep", type=float, default=0.05, help="Pause between day requests")
    args = p.parse_args()

    df = fetch_xauusd_m15(years=args.years, symbol=args.symbol, sleep_s=args.sleep)
    report = validate_ohlcv(df, expected_years=float(args.years))
    out = write_frame(df, args.output)
    write_json(Path(args.output).with_suffix(".meta.json"), {"symbol": args.symbol, "source": "dukascopy", **report})
    log(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
