"""Franz Framework Persona v1.2 — Trading Lab research persona.

Philosophy: "Market must show the opportunity first. Trader does not force
the market."

Complete Layer Architecture:
1. Intelligence Layer:
   - Market Regime (W1/D1/H4/H1 alignment + whipsaw oscillation)
   - Extreme Detection (M30 overextension + expansion candle + rejection)
   - Market Shake / Kocokan (alternation + wick ratio + liquidity sweeps)
   - Final Push Confirmation (M5 rejection/reclaim trigger)
   - Confidence Scoring (80-100 EXECUTE, 60-79 WATCHLIST, <60 WAIT)

2. Weapon Selection:
   - HANDGUN: Sideways battlefield
   - SNIPER: Trending battlefield

3. Trade Intent Layer:
   - HANDGUN -> "reaction_capture" (fast reaction bounce from extreme)
   - SNIPER  -> "trend_capture" (patient trend-following ride)

4. Execution Policy Layer:
   - HANDGUN -> "NEXT_BAR_MARKET" (immediate fill after trigger confirmation)
   - SNIPER  -> "PATIENT_LIMIT" (pullback limit order in discount zone)

5. Risk Model:
   - SL anchored outside shake / swing extreme + volatility buffer.

6. Exit Model:
   - HANDGUN -> "SCALP" (tight target ~1.25R, full exit)
   - SNIPER  -> "RUNNER" (extended target ~2.5-3.0R, partial bank + breakeven runner)

Configurable via `franz_config.py`. Research only — live execution is untouched.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from strategies.personas.base_persona import BasePersona
from strategies.personas.franz_config import DEFAULT_FRANZ_CONFIG, FranzConfig
from strategies.personas.franz_pattern import atr as _atr_series
from strategies.personas.franz_pattern import detect_extreme, detect_final_push, detect_market_shake
from strategies.personas.franz_regime import detect_regime
from strategies.personas.franz_score import compute_confidence
from strategies.personas.franz_weapon import select_weapon
from strategies.personas.mtf_data import frames_mtf
from xaucopilot.agent.exit_engine import points_to_price


class FranzPersona(BasePersona):
    name = "franz_framework"
    label = "Franz Framework"

    def __init__(self, config: FranzConfig | None = None) -> None:
        self.config = config or DEFAULT_FRANZ_CONFIG

    def decide(self, cursor: pd.Timestamp) -> dict[str, Any]:
        cursor = pd.Timestamp(cursor)
        frames = frames_mtf(cursor)

        # -------------------------------------------------------------
        # 1. INTELLIGENCE LAYER (Strictly Preserved - No Arbitrary Tweaks)
        # -------------------------------------------------------------
        regime = detect_regime(frames)
        weapon = select_weapon(regime["market_regime"])
        extreme = detect_extreme(frames)
        bias, extreme_matches = self._resolve_bias(regime["market_regime"], extreme["extreme"])

        shake = detect_market_shake(frames)
        push = detect_final_push(frames, bias if extreme_matches else None)

        price = None
        m5 = frames.get("M5")
        if m5 is not None and len(m5):
            price = float(m5["close"].iloc[-1])

        # -------------------------------------------------------------
        # 2. WEAPON, INTENT & EXECUTION POLICY LAYERS
        # -------------------------------------------------------------
        weapon_name = weapon.get("weapon", "NONE")
        if weapon_name == "HANDGUN":
            trade_intent = self.config.handgun.intent
            execution_policy = self.config.handgun.execution_policy
            exit_model = self.config.handgun.exit_model
            expiry_bars = self.config.handgun.expiry_pending_bars
            max_holding = self.config.handgun.max_holding_bars
            partial_exit_r = None
            partial_fraction = 0.0
            move_be = False
        else:
            trade_intent = self.config.sniper.intent
            execution_policy = self.config.sniper.execution_policy
            exit_model = self.config.sniper.exit_model
            expiry_bars = self.config.sniper.expiry_pending_bars
            max_holding = self.config.sniper.max_holding_bars
            partial_exit_r = self.config.sniper.partial_exit_r
            partial_fraction = self.config.sniper.partial_close_fraction
            move_be = self.config.sniper.move_be_after_partial

        # -------------------------------------------------------------
        # 3. RISK & GEOMETRY LAYER
        # -------------------------------------------------------------
        entry_zone, stop_zone, target_zone, risk_score = self._risk_zones(
            frames=frames,
            bias=bias,
            weapon=weapon_name,
            current_price=price,
        )

        confidence = compute_confidence(
            alignment_score=regime["alignment_score"],
            extreme_score=extreme["score"] if extreme_matches else extreme["score"] * 0.3,
            shake_score=shake["score"],
            push_score=push["score"],
            risk_score=risk_score,
        )

        action, invalid_condition = self._resolve_action(
            regime=regime["market_regime"],
            bias=bias,
            extreme_matches=extreme_matches,
            shake_detected=shake["shake_detected"],
            push_confirmed=push["final_push"],
            confidence=confidence,
            stop_zone=stop_zone,
        )

        reasoning = list(regime["reasons"])
        reasoning.append(weapon["reason"])
        reasoning.append(f"Extreme: {extreme['extreme']} ({extreme['reason']})")
        reasoning.append(
            f"Shake: {'detected' if shake['shake_detected'] else 'not detected'} ({shake['reason']})"
        )
        reasoning.append(
            f"Final push: {'confirmed' if push['final_push'] else 'not yet'} ({push['reason']})"
        )
        reasoning.append(
            f"Intent: {trade_intent} | Policy: {execution_policy} | Exit: {exit_model}."
        )
        reasoning.append(f"Confidence {confidence['total']}/100 -> {confidence['decision']}.")

        execute = action == "EXECUTE" and bias in ("BUY", "SELL")

        # Entry representation:
        # For NEXT_BAR_MARKET, intended entry is current price; runner will fill at next bar open.
        # For PATIENT_LIMIT, intended entry is entry_zone[-1] (pullback limit).
        intended_entry = None
        if execute:
            if execution_policy == "NEXT_BAR_MARKET":
                intended_entry = price
            elif entry_zone:
                intended_entry = entry_zone[-1]

        return {
            "strategy": self.label,
            "market_regime": regime["market_regime"],
            "weapon": weapon_name,
            "trade_intent": trade_intent,
            "execution_policy": execution_policy,
            "exit_model": exit_model,
            "bias": bias or "NONE",
            "action": action,
            "entry_zone": entry_zone,
            "stop_zone": stop_zone,
            "target_zone": target_zone,
            "confidence_score": confidence["total"],
            "reasoning": reasoning,
            "invalid_condition": invalid_condition,
            "price": price,
            "cursor": str(cursor),
            "side": bias if execute else None,
            "entry": intended_entry,
            "sl": stop_zone if execute else None,
            "tp": target_zone[0] if execute and target_zone else None,
            "expiry_pending_bars": expiry_bars,
            "max_holding_bars": max_holding,
            "partial_exit_r": partial_exit_r,
            "partial_close_fraction": partial_fraction,
            "move_be_after_partial": move_be,
            "strategy_version": self.config.strategy_version,
            "config_version": self.config.config_version,
            "execution_model_version": self.config.execution_model_version,
            "dataset_version": self.config.dataset_version,
            "layers": {
                "regime": regime,
                "weapon": weapon,
                "intent": trade_intent,
                "execution_policy": execution_policy,
                "extreme": extreme,
                "shake": shake,
                "final_push": push,
                "confidence": confidence,
            },
        }

    @staticmethod
    def _resolve_bias(market_regime: str, extreme: str) -> tuple[str | None, bool]:
        if market_regime == "TRENDING_BULL":
            # Sniper: only take the pullback extreme (buy the dip in an uptrend).
            return ("BUY", extreme == "OVEREXTENDED_LOW")
        if market_regime == "TRENDING_BEAR":
            return ("SELL", extreme == "OVEREXTENDED_HIGH")
        if market_regime == "SIDEWAYS":
            # Handgun: fade whichever extreme the range currently shows.
            if extreme == "OVEREXTENDED_HIGH":
                return ("SELL", True)
            if extreme == "OVEREXTENDED_LOW":
                return ("BUY", True)
            return (None, False)
        return (None, False)  # UNCLEAR — Franz stands down

    def _risk_zones(
        self,
        frames: dict[str, pd.DataFrame],
        bias: str | None,
        weapon: str = "NONE",
        current_price: float | None = None,
    ) -> tuple[list[float] | None, float | None, list[float] | None, float]:
        m15 = frames.get("M15")
        if m15 is None or len(m15) < 20 or bias not in ("BUY", "SELL"):
            return None, None, None, 4.0
        win = m15.iloc[-20:]
        swing_hi = float(win["high"].max())
        swing_lo = float(win["low"].min())
        atr_series = _atr_series(m15)
        last_atr = float(atr_series.iloc[-1]) if len(atr_series) and pd.notna(atr_series.iloc[-1]) else 0.0
        atr_val = last_atr if last_atr > 0 else max((swing_hi - swing_lo) / 10.0, 0.5)
        buffer = max(points_to_price(30.0), 0.25 * atr_val)
        pullback = min(points_to_price(80.0), 0.5 * atr_val)

        if weapon == "HANDGUN":
            target_rr = min(self.config.handgun.target_r, self.config.handgun.max_target_rr)
            # HANDGUN: reaction capture near market price
            ref_px = current_price if current_price is not None else (swing_lo if bias == "BUY" else swing_hi)
            if bias == "BUY":
                stop = round(swing_lo - buffer, 2)
                entry = [round(swing_lo, 2), round(ref_px, 2)]
                risk = max(ref_px - stop, points_to_price(50.0))
                target = [round(ref_px + target_rr * risk, 2)]
            else:
                stop = round(swing_hi + buffer, 2)
                entry = [round(ref_px, 2), round(swing_hi, 2)]
                risk = max(stop - ref_px, points_to_price(50.0))
                target = [round(ref_px - target_rr * risk, 2)]
        else:
            target_rr = min(self.config.sniper.target_r, self.config.sniper.max_target_rr)
            # SNIPER: patient limit pullback
            if bias == "BUY":
                stop = round(swing_lo - buffer, 2)
                entry = [round(swing_lo, 2), round(swing_lo + pullback, 2)]
                risk = max(entry[1] - stop, points_to_price(50.0))
                target = [round(min(swing_hi, entry[1] + target_rr * risk), 2)]
            else:
                stop = round(swing_hi + buffer, 2)
                entry = [round(swing_hi - pullback, 2), round(swing_hi, 2)]
                risk = max(stop - entry[0], points_to_price(50.0))
                target = [round(max(swing_lo, entry[0] - target_rr * risk), 2)]

        risk_score = 16.0 if risk > 0 and 0.4 * atr_val <= risk <= 3.5 * atr_val else 8.0
        return entry, stop, target, risk_score

    @staticmethod
    def _resolve_action(
        *,
        regime: str,
        bias: str | None,
        extreme_matches: bool,
        shake_detected: bool,
        push_confirmed: bool,
        confidence: dict[str, Any],
        stop_zone: float | None,
    ) -> tuple[str, str]:
        if regime == "UNCLEAR":
            return "WAIT", "Conflicting timeframe information — Franz stands down until structure clears."
        if bias is None or not extreme_matches:
            return "WAIT", "Price has not shown a qualifying extreme yet."
        if not shake_detected:
            return "WAIT", "Extreme reached but no market shake / liquidity sweep confirmed yet."
        if not push_confirmed:
            return "WAIT", "Shake confirmed but final push trigger has not fired yet."
        decision = confidence["decision"]
        invalid = (
            f"Invalidated if price closes back beyond {stop_zone}."
            if stop_zone is not None
            else "Invalidated if the shake extreme is broken with conviction."
        )
        if decision == "EXECUTE":
            return "EXECUTE", invalid
        if decision == "WATCHLIST":
            return "WATCHLIST", f"{invalid} Confidence below execute threshold — monitor only."
        return "WAIT", f"Full sequence present but confidence too low ({confidence['total']}/100)."
