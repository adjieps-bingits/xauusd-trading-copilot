#!/usr/bin/env python
"""Export Execution Agent journals to CSV + JSON for evaluation."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.agent.log_store import eval_summary, list_events, list_trades
from xaucopilot.config import ensure_data_dir


def main() -> int:
    out_dir = ensure_data_dir() / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    trades = list_trades(500)
    events = list_events(2000)
    summary = eval_summary()

    json_path = out_dir / "agent_trades.json"
    csv_path = out_dir / "agent_trades.csv"
    events_path = out_dir / "agent_events.json"
    summary_path = out_dir / "agent_eval_summary.json"
    journals_path = out_dir / "agent_journals.txt"

    json_path.write_text(json.dumps(trades, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    events_path.write_text(json.dumps(events, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    summary_path.write_text(json.dumps(summary, indent=2, default=str, ensure_ascii=False), encoding="utf-8")

    if trades:
        keys = list(trades[0].keys())
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            for t in trades:
                w.writerow(t)

    blocks = []
    for t in trades:
        if t.get("journal_text"):
            blocks.append(t["journal_text"])
        else:
            blocks.append(f"# trade {t.get('id')} status={t.get('status')} (no journal_text yet)")
    journals_path.write_text("\n\n".join(blocks), encoding="utf-8")

    print(f"Wrote {json_path}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {events_path}")
    print(f"Wrote {summary_path}")
    print(f"Wrote {journals_path}")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
