"""Behavior WARNING ENGINE — post-win / profile weaknesses."""

from __future__ import annotations

import json
from pathlib import Path

from xaucopilot import PROJECT_ROOT


def load_trader_profile() -> dict:
    path = PROJECT_ROOT / "config" / "trader_profile.json"
    if not path.exists():
        return {"weakness": [], "strength": [], "style": "unknown"}
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_behavior(
    session_pnl_pct: float | None = None,
    big_win_flag: bool = False,
    profile: dict | None = None,
) -> dict:
    profile = profile or load_trader_profile()
    weaknesses = set(profile.get("weakness") or [])
    alerts: list[str] = []
    force_protect_wait = False

    pnl = session_pnl_pct
    if pnl is not None and pnl >= 50.0:
        force_protect_wait = True
        alerts.append(f"Large session gain ~{pnl:.0f}% — default PROTECT → WAIT (no ADD).")
    if big_win_flag:
        force_protect_wait = True
        alerts.append("Big-win flag ON — Jan-29 patch: do not ADD.")

    if "overconfidence_after_win" in weaknesses and force_protect_wait:
        alerts.append("Profile weakness: overconfidence_after_win — enforce WAIT.")

    if not alerts:
        alerts.append("No behavior alert.")

    return {
        "force_protect_wait": force_protect_wait,
        "alerts": alerts,
        "session_pnl_pct": pnl,
        "big_win_flag": big_win_flag,
    }
