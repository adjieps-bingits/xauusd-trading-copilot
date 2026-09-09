#!/usr/bin/env python
"""Realtime observe-only CMD monitor."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tpie.realtime import run_realtime
from tpie.utils import load_config


def main() -> int:
    p = argparse.ArgumentParser(description="XAUUSD realtime observe monitor")
    p.add_argument("--config", default=None)
    p.add_argument("--once", action="store_true", help="Process one closed bar then exit")
    args = p.parse_args()
    cfg = load_config(args.config) if args.config else load_config()
    return run_realtime(cfg, once=args.once)


if __name__ == "__main__":
    raise SystemExit(main())
