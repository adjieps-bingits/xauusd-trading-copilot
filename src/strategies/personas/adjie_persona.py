"""Adjie Copilot Baseline Persona — Trading Lab wrapper around the existing,
unmodified live decision brain (`xaucopilot.lab.replay.decide` ->
`xaucopilot.decision.engine_v3.compute_decision`).

No logic is duplicated or changed here; this only adapts the existing
output to the common BasePersona contract so it can sit next to Franz
Framework in the persona selector.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from strategies.personas.base_persona import BasePersona
from xaucopilot.lab.replay import decide as _adjie_decide

_ACTION_MAP = {
    "BUY_PLAN": "EXECUTE",
    "SELL_PLAN": "EXECUTE",
    "HOLD": "WATCHLIST",
    "WAIT": "WAIT",
    "NO_TRADE": "WAIT",
}


class AdjieCopilotPersona(BasePersona):
    name = "adjie_copilot"
    label = "Adjie Copilot Baseline"

    def decide(self, cursor: pd.Timestamp) -> dict[str, Any]:
        dec = _adjie_decide(cursor)
        sug = dec.get("suggested") or {}
        side = sug.get("side") if sug.get("side") in ("BUY", "SELL") else None
        out = dict(dec)
        out["strategy"] = self.label
        out["action"] = _ACTION_MAP.get(dec.get("action"), "WAIT")
        out["side"] = side
        out["entry"] = sug.get("entry")
        out["sl"] = sug.get("sl")
        out["tp"] = sug.get("tp")
        out["confidence_score"] = dec.get("setup_score")
        out["reasoning"] = dec.get("reasons_id")
        out["market_regime"] = (dec.get("h4") or {}).get("thesis")
        out["weapon"] = "SCALP_COPILOT"
        out["exit_model"] = "SCALP"
        out["invalid_condition"] = (dec.get("zone") or {}).get("invalid")
        out["expiry_pending_bars"] = 12
        out["max_holding_bars"] = 24
        out["trade_intent"] = "pullback_scalp"
        out["execution_policy"] = "PATIENT_LIMIT"
        out["strategy_version"] = "ADJIE_BASELINE_v3.0"
        out["config_version"] = "ADJIE_CFG_v1.0"
        out["execution_model_version"] = "CAUSAL_FILL_v1.0"
        out["dataset_version"] = "XAUUSDM_TAPE_2017_2026"
        return out
