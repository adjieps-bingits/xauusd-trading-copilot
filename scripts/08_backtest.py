#!/usr/bin/env python
"""Run trading backtest from saved best model."""
import sys
from tpie.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["backtest", *sys.argv[1:]]))
