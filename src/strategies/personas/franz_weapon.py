"""Franz Layer 2 — weapon selection based on the Layer 1 regime.

SNIPER: trending battlefield — larger timeframe alignment, hold longer,
follow the major move.

HANDGUN: sideways battlefield — fast scalping, quick entry/exit, smaller
targets.
"""

from __future__ import annotations

WEAPON_BY_REGIME = {
    "TRENDING_BULL": "SNIPER",
    "TRENDING_BEAR": "SNIPER",
    "SIDEWAYS": "HANDGUN",
}


def select_weapon(market_regime: str) -> dict[str, str]:
    weapon = WEAPON_BY_REGIME.get(market_regime, "NONE")
    if weapon == "SNIPER":
        reason = "Trending battlefield — larger timeframe alignment, hold for the major move."
    elif weapon == "HANDGUN":
        reason = "Sideways battlefield — fast scalping, quick entry/exit, smaller targets."
    else:
        reason = "Unclear battlefield — no weapon drawn, wait for structure."
    return {"weapon": weapon, "reason": reason}
