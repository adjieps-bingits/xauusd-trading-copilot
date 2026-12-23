"""Franz Framework Strategy Configuration & Persona Parameters.

Research-first architecture: All parameters are configurable per experiment version.
Nothing is hardcoded as an immutable truth.

Layers Represented:
1. Intelligence: Market Regime, Extreme, Shake, Trigger
2. Weapon Selection: HANDGUN vs SNIPER
3. Trade Intent: reaction_capture vs trend_capture
4. Execution Policy: NEXT_BAR_MARKET vs PATIENT_LIMIT
5. Lifecycle Engine: Dynamic M1 Reaction Window & Severity Levels
6. Risk Model: Stop Loss, Sizing, Invalidation
7. Exit Model: SCALP vs RUNNER
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class HandgunConfig:
    """Sideways battlefield configuration.

    Philosophy: Fast reaction, quick in and out, tight targets, full close.
    """

    intent: str = "reaction_capture"  # Trade Intent Layer
    execution_policy: str = "NEXT_BAR_MARKET"  # Execution Policy: aggressive fill after trigger confirmed
    exit_model: str = "SCALP"  # Exit Model: Full exit upon target touch
    target_r: float = 1.25  # Target multiple of risk (conservative scalp in range)
    max_target_rr: float = 1.50  # Hard ceiling for handgun target
    expiry_pending_bars: int = 6  # Fallback timeout if limit used
    max_holding_bars: int = 24  # 2 hours on M5 tape

    # Dynamic M1 Reaction Validation (Phase 1.5)
    m1_window_mode: str = "dynamic"  # "dynamic" | "fixed"
    m1_min_bars: int = 3  # Minimum M1 bars before reaction check
    m1_max_bars: int = 10  # Maximum M1 bars to validate reaction
    reaction_severity_enabled: bool = True  # Level 1 (Weak), Level 2 (Degraded), Level 3 (Failed)
    tighten_sl_on_level2: bool = True  # Reduce risk when structure degrades
    early_exit_on_level3: bool = True  # Cut position immediately if reaction fails


@dataclass
class SniperConfig:
    """Trending battlefield configuration.

    Philosophy: Follow larger structure, patient hold, allow runners.
    """

    intent: str = "trend_capture"  # Trade Intent Layer
    execution_policy: str = "PATIENT_LIMIT"  # Execution Policy: patient limit order on pullback discount
    exit_model: str = "RUNNER"  # Exit Model: Partial + Runner
    target_r: float = 2.50  # Primary target for trending swing
    max_target_rr: float = 3.00  # Hard ceiling for sniper target
    partial_exit_r: float = 1.00  # Take partial profit and secure risk
    partial_close_fraction: float = 0.50  # Bank 50% at TP1
    move_be_after_partial: bool = True  # Move remaining position SL to breakeven
    expiry_pending_bars: int = 12  # 1 hour on M5 tape: cancel if limit untouched
    max_holding_bars: int = 96  # 8 hours on M5 tape


@dataclass
class FranzConfig:
    """Complete Franz Persona Configuration with strict versioning."""

    config_version: str = "FRANZ_CFG_v1.2"
    strategy_version: str = "FRANZ_PERSONA_v1.3"
    execution_model_version: str = "INTENT_EXECUTION_v1.1"
    risk_version: str = "RISK_v1.0"
    capital_version: str = "CAPITAL_v1.0"
    dataset_version: str = "XAUUSDM_TAPE_2017_2026"

    handgun: HandgunConfig = field(default_factory=HandgunConfig)
    sniper: SniperConfig = field(default_factory=SniperConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Active default configuration instance
DEFAULT_FRANZ_CONFIG = FranzConfig()
