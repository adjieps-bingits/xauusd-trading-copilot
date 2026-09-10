"""Astronacci / time context — NON-TRIGGER (research NULL as predictor)."""

from __future__ import annotations

from typing import Any


def evaluate_astro_context() -> dict[str, Any]:
    """
    Placeholder context card.
    Explicitly does NOT emit BUY/SELL.
    Research chapter: astro/cycle as predictor = NULL.
    """
    return {
        "enabled": False,
        "role": "CONTEXT_ONLY",
        "status": "RESEARCH_NULL",
        "message": (
            "Astronacci/time-cycle sebagai prediktor hari = NULL (riset). "
            "Boleh dibaca sebagai context human, TIDAK boleh jadi trigger bot."
        ),
        "trigger_allowed": False,
    }
