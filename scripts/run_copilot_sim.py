#!/usr/bin/env python
"""Run the full-tape copilot plan simulation. No orders."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.lab.sim_stats import SIM_PATH, write_sim


def main() -> int:
    trades, summary = write_sim()
    print(json.dumps(summary, indent=2))
    print("rows", len(trades), "file", SIM_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
