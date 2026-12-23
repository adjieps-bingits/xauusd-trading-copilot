"""Trading Lab persona registry.

Research/backtest only — personas here never place live orders and never
touch the production Decision Engine v3 or Execution Agent. Each persona
either wraps the existing decision brain (Adjie Copilot Baseline) or
implements an alternative decision-making model (Franz Framework) purely
for Trading Lab replay and evaluation.
"""

from __future__ import annotations

from strategies.personas.adjie_persona import AdjieCopilotPersona
from strategies.personas.base_persona import BasePersona
from strategies.personas.franz_persona import FranzPersona

PERSONAS: dict[str, type[BasePersona]] = {
    AdjieCopilotPersona.name: AdjieCopilotPersona,
    FranzPersona.name: FranzPersona,
}


def get_persona(name: str) -> BasePersona:
    key = (name or "").strip().lower()
    if key not in PERSONAS:
        raise ValueError(f"Unknown persona '{name}'. Available: {sorted(PERSONAS)}")
    return PERSONAS[key]()
