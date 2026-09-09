#!/usr/bin/env python
"""Stage: bronze → feature matrix (silver)."""
import sys
from tpie.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["features", *sys.argv[1:]]))
