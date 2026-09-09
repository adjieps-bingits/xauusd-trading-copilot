#!/usr/bin/env python
"""Stage: silver features → labeled gold dataset."""
import sys
from tpie.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["label", *sys.argv[1:]]))
