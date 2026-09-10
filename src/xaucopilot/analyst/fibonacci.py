"""Fibonacci location zones — area tool, not bounce prophecy."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _swing_impulse(df: pd.DataFrame, look: int = 40) -> dict[str, Any] | None:
    if df is None or len(df) < 15:
        return None
    win = df.iloc[-look:] if len(df) >= look else df
    hi_i = int(win["high"].astype(float).values.argmax())
    lo_i = int(win["low"].astype(float).values.argmin())
    hi = float(win["high"].astype(float).iloc[hi_i])
    lo = float(win["low"].astype(float).iloc[lo_i])
    if hi <= lo:
        return None
    # direction of last impulse: whichever extreme is more recent dominates
    if hi_i > lo_i:
        direction = "UP"
        start, end = lo, hi
    else:
        direction = "DOWN"
        start, end = hi, lo
    span = abs(end - start)
    if direction == "UP":
        levels = {
            "0.0": end,
            "38.2": end - 0.382 * span,
            "50.0": end - 0.50 * span,
            "61.8": end - 0.618 * span,
            "100.0": start,
        }
        area_lo, area_hi = levels["61.8"], levels["38.2"]
        side = "BUY"
    else:
        levels = {
            "0.0": end,
            "38.2": end + 0.382 * span,
            "50.0": end + 0.50 * span,
            "61.8": end + 0.618 * span,
            "100.0": start,
        }
        area_lo, area_hi = levels["38.2"], levels["61.8"]
        side = "SELL"
    return {
        "direction": direction,
        "side_bias": side,
        "swing_low": min(start, end) if direction == "UP" else end if direction == "DOWN" else lo,
        "swing_high": max(start, end) if direction == "UP" else start if direction == "DOWN" else hi,
        "levels": {k: round(v, 2) for k, v in levels.items()},
        "area_lo": round(min(area_lo, area_hi), 2),
        "area_hi": round(max(area_lo, area_hi), 2),
        "note": "Fibonacci = AREA. Bukan jaminan bounce.",
    }


def evaluate_fib(frames: dict, price: float | None = None) -> dict[str, Any]:
    # Prefer H1 impulse; fallback M15
    impulse = _swing_impulse(frames.get("H1")) or _swing_impulse(frames.get("M15"), look=60)
    if impulse is None:
        return {"ok": False, "reason": "impulse kurang untuk fib"}
    px = price
    if px is None and frames.get("M5") is not None and len(frames["M5"]):
        px = float(frames["M5"]["close"].iloc[-1])
    near = False
    if px is not None:
        near = impulse["area_lo"] <= px <= impulse["area_hi"] or abs(
            px - (impulse["area_lo"] + impulse["area_hi"]) / 2
        ) <= max(1.0, (impulse["area_hi"] - impulse["area_lo"]))
    return {
        "ok": True,
        "price": px,
        "near_area": bool(near),
        **impulse,
    }
