#!/usr/bin/env python
"""Print Execution Agent evaluation summary from SQLite logs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.agent.log_store import eval_summary, list_events, list_trades


def main() -> int:
    s = eval_summary()
    print("=== EXECUTION AGENT EVAL SUMMARY ===")
    print(json.dumps(s, indent=2, ensure_ascii=False))
    print("\n=== RECENT TRADES ===")
    for t in list_trades(15):
        print(
            f"#{t['id']} {t['status']} {t['side']} entry={t.get('entry_price')} "
            f"exit={t.get('exit_price')} R={t.get('result_r')} reason={t.get('exit_reason')}"
        )
    print("\n=== RECENT EVENTS ===")
    for e in list_events(20):
        print(f"{e['ts_wib']} [{e['event_type']}] {e.get('message')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
