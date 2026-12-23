#!/usr/bin/env python
"""Sanity check Phase 1 lifecycle. No MT5. No orders."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xaucopilot.lifecycle import gate
from xaucopilot.lifecycle.gate import apply_lifecycle, classify_block


def _plan(price: float, lo: float, hi: float) -> dict:
    return {
        "action": "BUY_PLAN",
        "price": price,
        "h4": {"thesis": "BULL"},
        "zone": {"lo": lo, "hi": hi},
        "reasons_id": ["checklist hijau"],
    }


def main() -> int:
    now = datetime.now(timezone.utc)
    fails = 0

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal fails
        tag = "PASS" if ok else "FAIL"
        if not ok:
            fails += 1
        print(f"[{tag}] {name}: {detail}")

    # 1. cooldown blocks new entry only
    cool = {
        "opens_today": 1,
        "post_state": "POST_PROFIT_WAIT",
        "cooldown_until": (now + timedelta(minutes=40)).isoformat(),
        "cooldown_kind": "NORMAL_45M",
        "last_exit_reason": "TP_SCALP",
        "last_side": "BUY",
        "consumed": [],
    }
    hit = classify_block(cool, _plan(3652, 3650, 3655), now=now)
    check("BLOCK_COOLDOWN", bool(hit and hit["code"] == "BLOCK_COOLDOWN"), str(hit))

    # 2. same zone consumed
    consumed = {
        "opens_today": 1,
        "post_state": "FLAT_READY",
        "cooldown_until": (now - timedelta(minutes=5)).isoformat(),
        "consumed": [
            {"id": "2026-09-14|BUY|3650.0-3655.0", "side": "BUY", "zone_lo": 3650.0, "zone_hi": 3655.0, "exit_reason": "TP_SCALP"}
        ],
    }
    hit = classify_block(consumed, _plan(3652, 3650, 3655), now=now)
    check("BLOCK_OPPORTUNITY", bool(hit and hit["code"] == "BLOCK_OPPORTUNITY"), str(hit))

    # 3. new structure / new pullback zone must NOT be treated as old opportunity
    hit = classify_block(consumed, _plan(3620, 3610, 3618), now=now)
    check("NEW_STRUCTURE_ALLOWED", hit is None, str(hit))

    flipped = _plan(3652, 3650, 3655)
    flipped["action"] = "SELL_PLAN"
    flipped["h4"] = {"thesis": "BEAR"}
    hit = classify_block(consumed, flipped, now=now)
    check("THESIS_FLIP_NOT_OLD_OPPORTUNITY", hit is None, str(hit))

    # 4. daily cap
    cap = {"opens_today": 6, "post_state": "FLAT_READY", "consumed": []}
    hit = classify_block(cap, _plan(3700, 3690, 3695), now=now)
    check("BLOCK_DAILY", bool(hit and hit["code"] == "BLOCK_DAILY"), str(hit))

    # 5. Never touch copilot.db. Snapshot is stubbed so a locked DB cannot fail this check.
    gate._read = lambda: {}  # type: ignore[method-assign]
    gate.snapshot = lambda: {  # type: ignore[method-assign]
        "last_side": None,
        "last_exit_reason": None,
        "last_result_r": None,
        "last_mfe_r": None,
        "last_mae_r": None,
        "consecutive_wins": 0,
        "consecutive_losses": 0,
        "opens_today": 0,
        "post_state": "FLAT_READY",
    }
    held = apply_lifecycle(
        {"action": "HOLD", "reasons_id": ["runner"], "plan_id": ["kelola SL"]},
        now=now,
        has_open_position=True,
    )
    check(
        "OPEN_POSITION_NOT_CLOSED",
        held.get("action") == "HOLD" and held.get("lifecycle_block") in (None, ""),
        f"action={held.get('action')} block={held.get('lifecycle_block')}",
    )
    blocked_state = {
        "last_side": "BUY",
        "last_exit_reason": "TP_SCALP",
        "last_result_r": 1.0,
        "last_mfe_r": 1.2,
        "last_mae_r": -0.2,
        "consecutive_wins": 1,
        "consecutive_losses": 0,
        "opens_today": 1,
        "post_state": "POST_PROFIT_WAIT",
        "day": "2026-09-14",
    }
    gate._read = lambda: cool  # type: ignore[method-assign]
    gate.snapshot = lambda: blocked_state  # type: ignore[method-assign]
    downgraded = apply_lifecycle(_plan(3652, 3650, 3655), now=now, has_open_position=False)
    check(
        "WAIT_IS_NOT_CLOSE",
        downgraded.get("action") == "WAIT" and downgraded.get("action") != "NO_TRADE",
        f"action={downgraded.get('action')} block={downgraded.get('lifecycle_block')}",
    )
    still_held = apply_lifecycle(
        {"action": "HOLD", "reasons_id": ["runner"], "h4": {"thesis": "BULL"}},
        now=now,
        has_open_position=True,
    )
    check(
        "OPEN_IGNORES_COOLDOWN",
        still_held.get("action") == "HOLD" and not still_held.get("lifecycle_block"),
        f"action={still_held.get('action')}",
    )

    line = f"SANITY {'FAIL' if fails else 'OK'} fails={fails}"
    print(line)
    out = Path(__file__).with_name("lifecycle_check_result.txt")
    out.write_text(line + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 1 if fails else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        import traceback

        err = traceback.format_exc()
        print(err)
        Path(__file__).with_name("lifecycle_check_result.txt").write_text(err, encoding="utf-8")
        raise SystemExit(1)
