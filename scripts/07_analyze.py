#!/usr/bin/env python
"""Print plain-language analysis of latest research results."""
import sys
from tpie.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["analyze", *sys.argv[1:]]))
