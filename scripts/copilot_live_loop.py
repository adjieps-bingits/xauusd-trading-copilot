#!/usr/bin/env python
"""Realtime loop: MT5 poll → decision v3 → verbose trading-desk print (Bahasa Indonesia)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.collect.mt5_poll_loop import poll_once
from xaucopilot.decision.live import build_live_decision
from xaucopilot.decision.observe import format_desk_terminal, format_heartbeat


def main() -> int:
    p = argparse.ArgumentParser(description="Copilot live decision loop (verbose desk)")
    p.add_argument("--interval", type=int, default=60, help="decision seconds (scalp default 60)")
    p.add_argument("--no-mt5", action="store_true", help="skip MT5 poll; use DB only")
    p.add_argument("--open-position", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--quiet", action="store_true", help="minimal log (legacy)")
    args = p.parse_args()
    interval = max(15, int(args.interval))

    print("=" * 49, flush=True)
    print("XAUUSD COPILOT LIVE LOOP — verbose trading desk", flush=True)
    print(f"interval={interval}s  mt5={'OFF' if args.no_mt5 else 'ON'}", flush=True)
    print("Ctrl+C to stop. Decision logic unchanged — observability only.", flush=True)
    print("=" * 49, flush=True)

    while True:
        poll = None
        try:
            if not args.no_mt5:
                poll = poll_once()
            print(format_heartbeat(poll, interval), flush=True)

            payload = build_live_decision(has_open_position=args.open_position)
            if args.quiet:
                print(payload["card_id"], flush=True)
                print(
                    f"[update] score={payload['decision']['setup_score']} "
                    f"action={payload['decision']['action']} "
                    f"price={payload['decision'].get('price')}",
                    flush=True,
                )
            else:
                print(format_desk_terminal(payload, interval=interval), flush=True)
        except Exception as exc:
            print(f"[live_loop error] {exc}", flush=True)
            print("COPILOT masih jalan — cek MT5 terbuka + login + symbol gold.", flush=True)
        if args.once:
            break
        time.sleep(interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
