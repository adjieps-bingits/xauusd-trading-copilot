#!/usr/bin/env python
"""Phase 2 — compute TPIE snapshot + print morning brief."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.tpie.engine import build_snapshot, morning_brief


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--open-position", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    snap = build_snapshot(has_open_position=args.open_position)
    if args.json:
        print(json.dumps(snap, indent=2, default=str))
    else:
        print(morning_brief(snap))
        print()
        print(f"STATE={snap['state']} | blocks_add={snap['decision'].get('blocks_add')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
