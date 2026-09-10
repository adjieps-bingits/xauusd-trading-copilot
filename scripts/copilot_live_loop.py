#!/usr/bin/env python
"""Realtime loop: MT5 → Decision v3 desk → Execution Agent simulator + eval logs."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.agent.simulator import agent_step
from xaucopilot.collect.mt5_poll_loop import poll_once
from xaucopilot.decision.live import build_live_decision
from xaucopilot.decision.observe import format_desk_terminal, format_heartbeat


def main() -> int:
    p = argparse.ArgumentParser(description="Copilot live loop + Execution Agent simulator")
    p.add_argument("--interval", type=int, default=60, help="decision seconds (scalp default 60)")
    p.add_argument("--no-mt5", action="store_true", help="skip MT5 poll; use DB only")
    p.add_argument("--open-position", action="store_true", help="tell decision engine human has a position")
    p.add_argument("--once", action="store_true")
    p.add_argument("--quiet", action="store_true", help="minimal log (legacy)")
    p.add_argument("--no-agent", action="store_true", help="disable paper Execution Agent")
    p.add_argument("--lot", type=float, default=0.01, help="sim lot size")
    args = p.parse_args()
    interval = max(15, int(args.interval))
    agent_on = not args.no_agent

    print("=" * 49, flush=True)
    print("XAUUSD COPILOT LIVE LOOP — desk + Execution Agent", flush=True)
    print(
        f"interval={interval}s  mt5={'OFF' if args.no_mt5 else 'ON'}  "
        f"agent={'SIMULATOR' if agent_on else 'OFF'}",
        flush=True,
    )
    print("Paper agent logs every cycle for forward-test evaluation.", flush=True)
    print("=" * 49, flush=True)

    while True:
        poll = None
        try:
            if not args.no_mt5:
                poll = poll_once()
            print(format_heartbeat(poll, interval), flush=True)

            # Decision uses open_position if agent already has paper pos OR human flag
            from xaucopilot.agent.log_store import get_open_trade

            paper = get_open_trade()
            has_pos = bool(args.open_position or paper)
            payload = build_live_decision(has_open_position=has_pos)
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

            report = agent_step(payload, enabled=agent_on, lot=float(args.lot))
            print(report["desk"], flush=True)
        except Exception as exc:
            print(f"[live_loop error] {exc}", flush=True)
            print("COPILOT masih jalan — cek MT5 terbuka + login + symbol gold.", flush=True)
        if args.once:
            break
        time.sleep(interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
