#!/usr/bin/env python
"""Build the Lab replay tape from Exness M1. Does not touch the live bot."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.lab.tape import write_tape


def main() -> int:
    meta = write_tape()
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
