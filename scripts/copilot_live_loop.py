#!/usr/bin/env python
"""Realtime loop: MT5 poll → decision v3 → print kartu aksi (Bahasa Indonesia)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.collect.mt5_poll_loop import poll_once
from xaucopilot.decision.live import build_live_decision


def main() -> int:
    p = argparse.ArgumentParser(description="Copilot live decision loop")
    p.add_argument("--interval", type=int, default=60, help="decision seconds (scalp default 60)")
    p.add_argument("--no-mt5", action="store_true", help="skip MT5 poll; use DB only")
    p.add_argument("--open-position", action="store_true")
    p.add_argument("--once", action="store_true")
    args = p.parse_args()

    while True:
        try:
            if not args.no_mt5:
                poll_once()
            payload = build_live_decision(has_open_position=args.open_position)
            print(payload["card_id"], flush=True)
            print(
                f"[update] score={payload['decision']['setup_score']} "
                f"action={payload['decision']['action']}",
                flush=True,
            )
        except Exception as exc:
            print(f"[live_loop error] {exc}", flush=True)
        if args.once:
            break
        time.sleep(max(15, int(args.interval)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
