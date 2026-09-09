#!/usr/bin/env python
"""Stage: walk-forward evaluation."""
import sys
from tpie.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["walk-forward", *sys.argv[1:]]))
