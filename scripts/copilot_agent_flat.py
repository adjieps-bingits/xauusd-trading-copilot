#!/usr/bin/env python
"""Force-flat all OPEN agent_trades in SQLite (ghost paper cleanup)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.agent.log_store import close_orphan_paper_trades, ensure_agent_tables, get_open_trade, list_trades
from xaucopilot.db.repo import connect, init_db


def force_flat_all() -> list[int]:
    init_db()
    ensure_agent_tables()
    # first orphans
    ids = close_orphan_paper_trades(reason="FORCE_FLAT_USER")
    # then ANY remaining OPEN (including broken demo-without-mt5)
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from xaucopilot.config import WIB

    ts_utc = datetime.now(timezone.utc).isoformat()
    ts_wib = datetime.now(timezone.utc).astimezone(ZoneInfo(WIB)).strftime("%Y-%m-%d %H:%M:%S WIB")
    with connect() as conn:
        rows = conn.execute("SELECT id, mt5_ticket, account_mode FROM agent_trades WHERE status='OPEN'").fetchall()
        for r in rows:
            tid = int(r["id"])
            conn.execute(
                """
                UPDATE agent_trades SET
                  status='CLOSED',
                  exit_reason='FORCE_FLAT_USER',
                  exit_ts_utc=?,
                  exit_ts_wib=?,
                  management_state='EXIT',
                  notes=COALESCE(notes,'') || ' | force flat by user',
                  updated_at=?
                WHERE id=?
                """,
                (ts_utc, ts_wib, ts_utc, tid),
            )
            ids.append(tid)
        conn.commit()
    return sorted(set(ids))


def main() -> int:
    closed = force_flat_all()
    print("Closed trade ids:", closed if closed else "(none open)")
    print("Remaining OPEN:", get_open_trade())
    print("Recent trades:")
    for t in list_trades(5):
        print(
            f"  #{t['id']} {t['status']} mode={t.get('account_mode')} "
            f"ticket={t.get('mt5_ticket')} entry={t.get('entry_price')} reason={t.get('exit_reason')}"
        )
    print("OK — sekarang restart live_loop --demo. Harus POSITION: FLAT.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
