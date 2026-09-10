"""Exit Engine v2 — Survival scalp / Cushion / Attack hybrid."""

from __future__ import annotations

from typing import Any

# LOCK: 1 poin = 0.01 price on XAUUSD (2-digit style)
POINT_SIZE = 0.01
DEFAULT_SCALP_POINTS = 150  # 1.50 price → ~$1.50 on 0.01 lot (approx)
ATTACK_PARTIAL_POINTS = 150
SURVIVAL_BALANCE_MAX = 500.0


def points_to_price(points: float) -> float:
    return float(points) * POINT_SIZE


def price_to_points(price_delta: float) -> float:
    return float(price_delta) / POINT_SIZE


def favorable_points(side: str, entry: float, price: float) -> float:
    direction = 1.0 if side == "BUY" else -1.0
    return price_to_points((price - entry) * direction)


def equity_phase(balance: float) -> str:
    if balance < SURVIVAL_BALANCE_MAX:
        return "SURVIVAL"
    return "CUSHION"


def resolve_exit_personality(
    *,
    balance: float,
    character: str | None,
    aggression: int | None,
) -> dict[str, Any]:
    """
    SURVIVAL/CUSHION → full scalp TP.
    ATTACK → partial then runner when trend+high aggression + cushion.
    """
    phase = equity_phase(balance)
    aggr = int(aggression or 1)
    ch = character or ""
    attack_ok = (
        phase in ("CUSHION", "ATTACK")
        and aggr >= 4
        and ch in ("TRENDING_BULL", "TRENDING_BEAR")
    )
    if attack_ok:
        mode = "ATTACK"
        return {
            "equity_phase": "ATTACK" if phase != "SURVIVAL" else phase,
            "exit_mode": mode,
            "scalp_points": ATTACK_PARTIAL_POINTS,
            "close_fraction": 0.5,
            "allow_runner_after_partial": True,
            "tp_price_delta": points_to_price(ATTACK_PARTIAL_POINTS),
            "label": "ATTACK (partial + runner)",
            "note": "Cushion + trend kuat — bank 50% @ TP1, sisa runner.",
        }
    return {
        "equity_phase": phase,
        "exit_mode": "SCALP",
        "scalp_points": DEFAULT_SCALP_POINTS,
        "close_fraction": 1.0,
        "allow_runner_after_partial": False,
        "tp_price_delta": points_to_price(DEFAULT_SCALP_POINTS),
        "label": f"{phase} SCALP (pencopet)",
        "note": f"TP pencopet {DEFAULT_SCALP_POINTS} poin (= {points_to_price(DEFAULT_SCALP_POINTS):.2f} price).",
    }


def evaluate_exit(
    *,
    side: str,
    entry: float,
    price: float,
    personality: dict[str, Any],
    partial_done: bool = False,
) -> dict[str, Any] | None:
    """
    Return exit action or None.
    {
      reason: TP_SCALP | TP_PARTIAL,
      fraction: 1.0 | 0.5,
      points: float,
      exit_price: float (target touch uses current price),
    }
    """
    pts = favorable_points(side, entry, price)
    need = float(personality.get("scalp_points") or DEFAULT_SCALP_POINTS)
    if pts < need:
        return None

    mode = personality.get("exit_mode")
    if mode == "ATTACK" and personality.get("allow_runner_after_partial"):
        if not partial_done:
            return {
                "reason": "TP_PARTIAL",
                "fraction": 0.5,
                "points": pts,
                "exit_price": price,
                "message": f"ATTACK TP1 hit +{pts:.0f} poin — close 50%, sisa runner",
            }
        return None  # runner continues

    return {
        "reason": "TP_SCALP",
        "fraction": 1.0,
        "points": pts,
        "exit_price": price,
        "message": f"SCALP TP hit +{pts:.0f} poin — close 100% (pencopet)",
    }
