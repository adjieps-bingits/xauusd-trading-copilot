"""Common interface for Trading Lab personas (Adjie baseline, Franz, future).

A persona decides at a causal cursor only — no future bars, no live orders.
This mirrors the same no-leak contract already used by
`xaucopilot.lab.replay` (bars_asof / decide).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TypedDict

import pandas as pd


class PersonaDecision(TypedDict, total=False):
    strategy: str
    market_regime: str
    weapon: str
    bias: str | None
    action: str  # "EXECUTE" | "WATCHLIST" | "WAIT"
    side: str | None
    entry: float | None
    sl: float | None
    tp: float | None
    entry_zone: list[float] | None
    stop_zone: float | None
    target_zone: list[float] | None
    confidence_score: float
    reasoning: list[str]
    invalid_condition: str
    price: float | None
    cursor: str


class BasePersona(ABC):
    """Every persona must implement `decide(cursor)` and nothing else."""

    name: str = "base_persona"
    label: str = "Base Persona"

    @abstractmethod
    def decide(self, cursor: pd.Timestamp) -> dict[str, Any]:
        """Return a decision dict at/before `cursor`. Must not read future bars."""
        raise NotImplementedError
