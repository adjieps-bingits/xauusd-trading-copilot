"""Franz Persona Lifecycle Engine — Dynamic M1 Reaction Validation.

Philosophy:
HANDGUN trades are reaction_capture: "When you draw a handgun, the bounce
must happen immediately. If the bounce stalls or breaks, you don't stay in the fight."

Severity Levels:
- LEVEL 0 (CONFIRMED): Bullish follow-through (BUY) / Bearish (SELL), higher lows / lower highs.
  -> State: REACTION_CONFIRMED (Hold to target).
- LEVEL 1 (WEAK): Sluggish movement, small candles near entry, no impulse.
  -> State: REACTION_WEAK (Wait/tighten, observe up to max_bars).
- LEVEL 2 (DEGRADED): Micro structure failing, lower low (BUY) / higher high (SELL) on M1.
  -> State: REACTION_DEGRADED (Tighten SL to cut risk by 50% / near BE).
- LEVEL 3 (FAILED): Violent opposite impulse or conviction breakdown beyond micro structure.
  -> State: REACTION_FAILED (Exit immediately on M1 close, cut loss early).

Window is DYNAMIC:
High volatility (high ATR) -> shorter window (3-5 bars).
Low volatility (low ATR)  -> longer window (6-10 bars).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from strategies.personas.franz_config import HandgunConfig


def compute_m1_atr(m1_df: pd.DataFrame, n: int = 14) -> float:
    if m1_df is None or len(m1_df) < 2:
        return 0.50
    h = m1_df["high"].astype(float)
    l = m1_df["low"].astype(float)
    c = m1_df["close"].astype(float)
    prev = c.shift(1)
    tr = pd.concat([(h - l), (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    rolling_atr = tr.rolling(min(n, len(tr)), min_periods=1).mean()
    val = float(rolling_atr.iloc[-1])
    return val if val > 0 else 0.50


def resolve_dynamic_window(atr_m1: float, min_bars: int = 3, max_bars: int = 10) -> int:
    """High volatility (ATR >= 0.8) -> 3-5 bars; Low volatility (ATR <= 0.3) -> 8-10 bars."""
    # Scale inversely: ATR 0.3 -> 10 bars, ATR 0.8 -> 3 bars
    factor = (0.80 - min(max(atr_m1, 0.20), 0.80)) / 0.60
    window = round(min_bars + factor * (max_bars - min_bars))
    return int(np.clip(window, min_bars, max_bars))


def validate_m1_reaction(
    m1_slice: pd.DataFrame,
    side: str,
    fill_price: float,
    sl_price: float,
    config: HandgunConfig | None = None,
) -> dict[str, Any]:
    """Evaluates M1 micro-structure progression after entry.

    Returns:
    {
        "status": "CONFIRMED" | "WEAK" | "DEGRADED" | "FAILED",
        "severity_level": 0 | 1 | 2 | 3,
        "action": "HOLD" | "TIGHTEN" | "EARLY_EXIT",
        "exit_price": float | None,
        "new_sl": float | None,
        "bars_observed": int,
        "reason": str
    }
    """
    cfg = config or HandgunConfig()
    if m1_slice is None or len(m1_slice) < cfg.m1_min_bars:
        return {
            "status": "WEAK",
            "severity_level": 1,
            "action": "HOLD",
            "exit_price": None,
            "new_sl": None,
            "bars_observed": len(m1_slice) if m1_slice is not None else 0,
            "reason": "Insufficient M1 bars for reaction check",
        }

    atr_m1 = compute_m1_atr(m1_slice)
    if cfg.m1_window_mode == "dynamic":
        window = resolve_dynamic_window(atr_m1, cfg.m1_min_bars, cfg.m1_max_bars)
    else:
        window = cfg.m1_max_bars

    obs = m1_slice.head(window).copy()
    n_obs = len(obs)
    if n_obs < cfg.m1_min_bars:
        return {
            "status": "WEAK",
            "severity_level": 1,
            "action": "HOLD",
            "exit_price": None,
            "new_sl": None,
            "bars_observed": n_obs,
            "reason": f"Accumulating M1 bars ({n_obs}/{window})",
        }

    highs = obs["high"].to_numpy(dtype=float)
    lows = obs["low"].to_numpy(dtype=float)
    closes = obs["close"].to_numpy(dtype=float)
    opens = obs["open"].to_numpy(dtype=float)

    risk = abs(fill_price - sl_price)
    last_close = float(closes[-1])
    last_low = float(lows[-1])
    last_high = float(highs[-1])

    if side == "BUY":
        # 1. Opposite Impulse Check (Level 3: FAILED)
        # Candle closes heavily below fill price or breaks entry by > 0.4*risk with bearish candle
        last_body = opens[-1] - closes[-1]
        opposite_impulse = (last_close < fill_price - 0.40 * risk) or (
            last_body > 1.3 * atr_m1 and last_close < opens[-1] and last_close < fill_price
        )
        if opposite_impulse and cfg.early_exit_on_level3:
            return {
                "status": "FAILED",
                "severity_level": 3,
                "action": "EARLY_EXIT",
                "exit_price": last_close,
                "new_sl": None,
                "bars_observed": n_obs,
                "reason": f"Level 3: Opposite bearish impulse on M1 ({n_obs} bars). Fake bounce cut early.",
            }

        # 2. Structural Degradation Check (Level 2: DEGRADED)
        # Lows consistently dropping (lower low) and closes staying below fill_price
        lower_lows = bool(lows[-1] < lows[0] and (closes < fill_price).sum() >= (n_obs - 1))
        if lower_lows:
            tightened_sl = round(fill_price - 0.50 * risk, 2)
            new_sl = max(tightened_sl, sl_price)
            return {
                "status": "DEGRADED",
                "severity_level": 2,
                "action": "TIGHTEN" if cfg.tighten_sl_on_level2 else "HOLD",
                "exit_price": None,
                "new_sl": new_sl,
                "bars_observed": n_obs,
                "reason": f"Level 2: Micro structure degradation (lower lows on M1). SL tightened to {new_sl}.",
            }

        # 3. Follow-through / Bounce Confirmation (Level 0: CONFIRMED)
        # Price pushed above fill_price, made higher highs, or multiple bullish bars
        bullish_bars = int((closes > opens).sum())
        higher_high = bool(highs.max() > fill_price + 0.30 * risk)
        positive_close = bool(last_close >= fill_price)

        if (higher_high and positive_close) or (bullish_bars >= n_obs // 2 + 1 and positive_close):
            return {
                "status": "CONFIRMED",
                "severity_level": 0,
                "action": "HOLD",
                "exit_price": None,
                "new_sl": None,
                "bars_observed": n_obs,
                "reason": f"Level 0: Bullish reaction confirmed on M1 ({bullish_bars}/{n_obs} bull bars). Hold to target.",
            }

        # 4. Sluggish Reaction (Level 1: WEAK)
        return {
            "status": "WEAK",
            "severity_level": 1,
            "action": "HOLD",
            "exit_price": None,
            "new_sl": None,
            "bars_observed": n_obs,
            "reason": f"Level 1: Sluggish reaction on M1 ({n_obs} bars). Monitoring bounce.",
        }

    else:  # SELL
        # 1. Opposite Impulse Check (Level 3: FAILED)
        last_body = closes[-1] - opens[-1]
        opposite_impulse = (last_close > fill_price + 0.40 * risk) or (
            last_body > 1.3 * atr_m1 and last_close > opens[-1] and last_close > fill_price
        )
        if opposite_impulse and cfg.early_exit_on_level3:
            return {
                "status": "FAILED",
                "severity_level": 3,
                "action": "EARLY_EXIT",
                "exit_price": last_close,
                "new_sl": None,
                "bars_observed": n_obs,
                "reason": f"Level 3: Opposite bullish impulse on M1 ({n_obs} bars). Fake rejection cut early.",
            }

        # 2. Structural Degradation Check (Level 2: DEGRADED)
        higher_highs = bool(highs[-1] > highs[0] and (closes > fill_price).sum() >= (n_obs - 1))
        if higher_highs:
            tightened_sl = round(fill_price + 0.50 * risk, 2)
            new_sl = min(tightened_sl, sl_price)
            return {
                "status": "DEGRADED",
                "severity_level": 2,
                "action": "TIGHTEN" if cfg.tighten_sl_on_level2 else "HOLD",
                "exit_price": None,
                "new_sl": new_sl,
                "bars_observed": n_obs,
                "reason": f"Level 2: Micro structure degradation (higher highs on M1). SL tightened to {new_sl}.",
            }

        # 3. Follow-through / Bounce Confirmation (Level 0: CONFIRMED)
        bearish_bars = int((closes < opens).sum())
        lower_low = bool(lows.min() < fill_price - 0.30 * risk)
        negative_close = bool(last_close <= fill_price)

        if (lower_low and negative_close) or (bearish_bars >= n_obs // 2 + 1 and negative_close):
            return {
                "status": "CONFIRMED",
                "severity_level": 0,
                "action": "HOLD",
                "exit_price": None,
                "new_sl": None,
                "bars_observed": n_obs,
                "reason": f"Level 0: Bearish reaction confirmed on M1 ({bearish_bars}/{n_obs} bear bars). Hold to target.",
            }

        # 4. Sluggish Reaction (Level 1: WEAK)
        return {
            "status": "WEAK",
            "severity_level": 1,
            "action": "HOLD",
            "exit_price": None,
            "new_sl": None,
            "bars_observed": n_obs,
            "reason": f"Level 1: Sluggish reaction on M1 ({n_obs} bars). Monitoring bounce.",
        }
