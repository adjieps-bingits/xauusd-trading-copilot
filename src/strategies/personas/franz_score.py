"""Franz confidence score — 5 components, 0-20 each, 0-100 total.

80-100 -> EXECUTE, 60-79 -> WATCHLIST, <60 -> WAIT. WAIT is a valid and
expected output — the objective is decision quality, not trade frequency.
"""

from __future__ import annotations

from typing import Any

EXECUTE_MIN = 80.0
WATCHLIST_MIN = 60.0


def compute_confidence(
    *,
    alignment_score: float,
    extreme_score: float,
    shake_score: float,
    push_score: float,
    risk_score: float,
) -> dict[str, Any]:
    parts = {
        "market_alignment": round(min(20.0, max(0.0, alignment_score)), 1),
        "extreme_quality": round(min(20.0, max(0.0, extreme_score)), 1),
        "shake_quality": round(min(20.0, max(0.0, shake_score)), 1),
        "final_push": round(min(20.0, max(0.0, push_score)), 1),
        "risk_clarity": round(min(20.0, max(0.0, risk_score)), 1),
    }
    total = round(sum(parts.values()), 1)
    if total >= EXECUTE_MIN:
        decision = "EXECUTE"
    elif total >= WATCHLIST_MIN:
        decision = "WATCHLIST"
    else:
        decision = "WAIT"
    return {"total": total, "decision": decision, "parts": parts}
