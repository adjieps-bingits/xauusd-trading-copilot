#!/usr/bin/env python
"""Phase 1 — MT5 → SQLite bars collector (no signals)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.collect.mt5_poll_loop import main

if __name__ == "__main__":
    raise SystemExit(main())
