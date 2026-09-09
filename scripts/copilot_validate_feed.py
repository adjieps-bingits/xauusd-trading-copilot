#!/usr/bin/env python
"""Phase 0.5 — MT5 feed validation for Copilot."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.collect.validate_feed import main

if __name__ == "__main__":
    raise SystemExit(main())
