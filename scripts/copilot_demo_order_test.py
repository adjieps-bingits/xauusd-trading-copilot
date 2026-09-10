#!/usr/bin/env python
"""One-shot DEMO order diagnostic — proves MT5 AutoTrading can receive orders."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.agent.mt5_demo import get_tick, market_order, sync_open_from_mt5


def main() -> int:
    print("=== DEMO ORDER TEST ===")
    try:
        tick = get_tick()
        print("TICK:", json.dumps(tick, indent=2))
        print("OPEN BEFORE:", json.dumps(sync_open_from_mt5(), indent=2))
        # tiny SL distance will be normalized by executor
        side = "BUY"
        mid = (tick["bid"] + tick["ask"]) / 2
        sl = mid - 5.0
        print(f"Sending test {side} 0.01 SL~{sl} ...")
        print("Pastikan MT5: AutoTrading ON (tombol hijau) + Algo Trading diizinkan.")
        od = market_order(side=side, lot=0.01, sl=sl, symbol=tick["symbol"])
        print("RESULT:", json.dumps(od, indent=2, default=str))
        print("OPEN AFTER:", json.dumps(sync_open_from_mt5(), indent=2))
        if od.get("ok"):
            print("OK — cek tab Trade di MT5, harus ada posisi + ticket", od.get("ticket"))
            return 0
        print("GAGAL — baca comment/retcode di atas (sering: AutoTrading OFF / Invalid stops).")
        return 2
    except Exception as exc:
        print("ERROR:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
