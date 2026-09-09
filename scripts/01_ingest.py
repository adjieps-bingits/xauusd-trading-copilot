#!/usr/bin/env python
"""Stage: raw OHLCV → bronze parquet."""
from tpie.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["ingest", *(__import__("sys").argv[1:])]))
