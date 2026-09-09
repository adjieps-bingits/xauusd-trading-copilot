"""Phase 1 — poll MT5 into SQLite bars. No indicators / signals."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from tpie.logging_util import log, log_block
from tpie.mt5_data import init_mt5, resolve_symbol, shutdown_mt5
from xaucopilot.collect.mt5_poller import fetch_all_tfs
from xaucopilot.config import POLL_SECONDS, SYMBOL_CANDIDATES, TFS
from xaucopilot.db.repo import bar_count, init_db, latest_bar, set_meta, upsert_bars, connect


def poll_once(mt5_path: str | None = None) -> dict:
    init_mt5(mt5_path)
    try:
        db = init_db()
        symbol = resolve_symbol(SYMBOL_CANDIDATES)
        frames = fetch_all_tfs(symbol, list(TFS))
        summary = {"symbol": symbol, "db": str(db), "tfs": {}}
        with connect(db) as conn:
            set_meta(conn, "symbol", symbol)
            set_meta(conn, "last_poll_utc", datetime.now(timezone.utc).isoformat())
            for tf, df in frames.items():
                n = upsert_bars(conn, symbol, tf, df)
                summary["tfs"][tf] = {
                    "upserted": n,
                    "rows_in_db": bar_count(conn, symbol, tf),
                    "latest": latest_bar(conn, symbol, tf),
                }
            conn.commit()
        return summary
    finally:
        shutdown_mt5()


def run_loop(once: bool = False, poll_seconds: int = POLL_SECONDS, mt5_path: str | None = None) -> None:
    while True:
        summary = poll_once(mt5_path)
        lines = [
            f"symbol={summary['symbol']}",
            f"db={summary['db']}",
        ]
        for tf, st in summary["tfs"].items():
            lat = st.get("latest") or {}
            lines.append(
                f"{tf}: upserted={st['upserted']} db_n={st['rows_in_db']} "
                f"last={lat.get('ts_utc')} c={lat.get('close')}"
            )
        log_block("COPILOT COLLECTOR", lines)
        if once:
            break
        time.sleep(poll_seconds)


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Copilot Phase 1 MT5 → SQLite collector")
    p.add_argument("--once", action="store_true")
    p.add_argument("--poll-seconds", type=int, default=POLL_SECONDS)
    p.add_argument("--mt5-path", default=None)
    args = p.parse_args()
    run_loop(once=args.once, poll_seconds=args.poll_seconds, mt5_path=args.mt5_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
