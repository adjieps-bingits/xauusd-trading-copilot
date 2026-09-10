#!/usr/bin/env python
"""Realtime loop: MT5 → Decision v3 → Execution Agent (sim or DEMO)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.agent.log_store import get_open_trade, log_event
from xaucopilot.agent.simulator import agent_step
from xaucopilot.analyst.engine import build_market_map
from xaucopilot.collect.mt5_poll_loop import poll_once
from xaucopilot.decision.live import build_live_decision
from xaucopilot.decision.observe import format_desk_terminal, format_heartbeat


def main() -> int:
    p = argparse.ArgumentParser(description="Copilot live loop + Execution Agent")
    p.add_argument("--interval", type=int, default=60)
    p.add_argument("--no-mt5", action="store_true")
    p.add_argument("--open-position", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--no-agent", action="store_true")
    p.add_argument("--lot", type=float, default=0.01)
    p.add_argument(
        "--demo",
        action="store_true",
        help="MT5 DEMO auto-execution (LIVE accounts hard-blocked)",
    )
    args = p.parse_args()
    interval = max(15, int(args.interval))
    agent_on = not args.no_agent
    mode = "demo" if args.demo else "simulator"

    print("=" * 49, flush=True)
    print("XAUUSD COPILOT LIVE LOOP — desk + Execution Agent", flush=True)
    print(
        f"interval={interval}s  mt5={'OFF' if args.no_mt5 else 'ON'}  "
        f"agent={'OFF' if not agent_on else mode.upper()}  lot={args.lot}",
        flush=True,
    )
    if mode == "demo":
        print("DEMO MODE: real orders on DEMO account only. LIVE = abort.", flush=True)
    else:
        print("SIMULATOR: paper trades + full journal (spread/cost/net R).", flush=True)
    print("=" * 49, flush=True)

    while True:
        poll = None
        try:
            if not args.no_mt5:
                poll = poll_once()
            print(format_heartbeat(poll, interval), flush=True)

            paper = get_open_trade(
                account_mode="demo" if mode == "demo" else "simulator",
                require_mt5_ticket=(mode == "demo"),
            )
            if mode != "demo" and paper is None:
                paper = get_open_trade()
            has_pos = bool(args.open_position or paper)
            payload = build_live_decision(has_open_position=has_pos)
            if args.quiet:
                print(
                    f"[update] score={payload['decision']['setup_score']} "
                    f"action={payload['decision']['action']} "
                    f"price={payload['decision'].get('price')}",
                    flush=True,
                )
            else:
                print(format_desk_terminal(payload, interval=interval), flush=True)

            # Market Analyst map (V2 layer) — does NOT open trades
            try:
                mmap = build_market_map()
                print(mmap["card"], flush=True)
                log_event(
                    "MARKET_MAP",
                    symbol=mmap.get("symbol"),
                    price=mmap.get("price"),
                    action=payload["decision"].get("action"),
                    setup_score=payload["decision"].get("setup_score"),
                    position_status=payload["decision"].get("action"),
                    message=(
                        f"character={mmap['character'].get('character')} "
                        f"aggr={mmap['character'].get('aggression')} "
                        f"v1_action={payload['decision'].get('action')}"
                    ),
                    payload={
                        "character": mmap.get("character"),
                        "plans": mmap.get("plans"),
                        "fib_near": (mmap.get("fibonacci") or {}).get("near_area"),
                    },
                )
            except Exception as exc:
                print(f"[market_map error] {exc}", flush=True)

            report = agent_step(
                payload,
                enabled=agent_on,
                lot=float(args.lot),
                account_mode=mode,
            )
            print(report["desk"], flush=True)
        except Exception as exc:
            print(f"[live_loop error] {exc}", flush=True)
            print("Cek MT5 login. Kalau --demo: pastikan akun DEMO Exness.", flush=True)
        if args.once:
            break
        time.sleep(interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
