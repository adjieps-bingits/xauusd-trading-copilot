"""Trader Memory — profile + warnings merged into TPIE context."""

from __future__ import annotations

import json
from pathlib import Path

from xaucopilot import PROJECT_ROOT
from xaucopilot.journal.store import violation_stats
from xaucopilot.tpie.behavior_warn import load_trader_profile


def memory_context(session_pnl_pct: float | None = None, big_win_flag: bool = False) -> dict:
    profile = load_trader_profile()
    stats = violation_stats()
    warnings: list[str] = []

    weaknesses = profile.get("weakness") or []
    if big_win_flag or (session_pnl_pct is not None and session_pnl_pct >= 50):
        warnings.append(
            "Trader Memory: large win / high session PnL — historical risk of overconfidence. "
            "Recommended: PROTECT → WAIT (no ADD)."
        )
        if "overconfidence_after_win" in weaknesses:
            warnings.append("Profile weakness match: overconfidence_after_win.")
        if "add_without_confirmation" in weaknesses:
            warnings.append("Profile weakness match: add_without_confirmation — block ADD.")
        if "remove_SL" in weaknesses:
            warnings.append("Profile weakness match: remove_SL — SL must stay on.")

    if stats.get("n", 0) >= 5:
        n = stats["n"]
        if stats.get("violate_add", 0) / n >= 0.2:
            warnings.append(f"Journal: ADD violations {stats['violate_add']}/{n} (≥20%).")
        if stats.get("violate_sl", 0) / n >= 0.1:
            warnings.append(f"Journal: SL-remove violations {stats['violate_sl']}/{n}.")
        if stats.get("boredom_entry", 0) / n >= 0.2:
            warnings.append(f"Journal: boredom/FOMO-ish entries {stats['boredom_entry']}/{n}.")

    if not warnings:
        warnings.append("Trader Memory: no active personal alert.")

    return {
        "profile": profile,
        "stats": stats,
        "warnings": warnings,
        "force_protect_wait": bool(
            big_win_flag or (session_pnl_pct is not None and session_pnl_pct >= 50)
        ),
    }


def save_profile(profile: dict) -> Path:
    path = PROJECT_ROOT / "config" / "trader_profile.json"
    path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return path
