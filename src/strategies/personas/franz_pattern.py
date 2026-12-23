"""Franz Layers 3-5 — extreme, market shake ("kocokan"), and final push.

Layer 5 reuses the existing M5 trigger engine (rejection / reclaim) from
Decision Engine v3 instead of re-implementing trigger logic.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from xaucopilot.decision.engine_v3 import _m5_trigger


def atr(df: pd.DataFrame | None, n: int = 14) -> pd.Series:
    if df is None or len(df) < n + 1:
        return pd.Series(dtype=float)
    h, l, c = df["high"].astype(float), df["low"].astype(float), df["close"].astype(float)
    prev = c.shift(1)
    tr = pd.concat([(h - l), (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def detect_extreme(frames: dict[str, pd.DataFrame], window: int = 30) -> dict[str, Any]:
    """Layer 3 — overextension + exhaustion. Not "touched S/R = trade"."""
    m30 = frames.get("M30")
    if m30 is None or len(m30) < window + 5:
        return {"extreme": "NONE", "score": 0, "reason": "insufficient M30 bars"}

    win = m30.iloc[-window:]
    atr_val = atr(m30).iloc[-1]
    atr_val = float(atr_val) if pd.notna(atr_val) and atr_val > 0 else 1.0

    o, h, l, c = (win[k].astype(float) for k in ("open", "high", "low", "close"))
    move_atr = float(c.iloc[-1] - c.iloc[0]) / atr_val

    rng = (h - l).clip(lower=1e-9)
    med_range = float(rng.median())
    large_candle = bool(float(rng.iloc[-1]) > 1.5 * med_range) if med_range > 0 else False

    last_h, last_l = float(h.iloc[-1]), float(l.iloc[-1])
    last_o, last_c = float(o.iloc[-1]), float(c.iloc[-1])
    last_rng = max(last_h - last_l, 1e-9)
    upper_rejection = (last_h - max(last_o, last_c)) >= 0.35 * last_rng
    lower_rejection = (min(last_o, last_c) - last_l) >= 0.35 * last_rng

    swing_hi, swing_lo = float(h.max()), float(l.min())
    span = max(swing_hi - swing_lo, 1e-9)
    loc = (last_c - swing_lo) / span

    high_score = (
        (8 if move_atr >= 2.0 else 0)
        + (6 if large_candle else 0)
        + (4 if upper_rejection else 0)
        + (2 if loc >= 0.80 else 0)
    )
    low_score = (
        (8 if move_atr <= -2.0 else 0)
        + (6 if large_candle else 0)
        + (4 if lower_rejection else 0)
        + (2 if loc <= 0.20 else 0)
    )

    if high_score >= 14 and high_score >= low_score:
        extreme, score = "OVEREXTENDED_HIGH", min(20, high_score)
    elif low_score >= 14 and low_score > high_score:
        extreme, score = "OVEREXTENDED_LOW", min(20, low_score)
    else:
        extreme, score = "NONE", max(high_score, low_score) // 2

    return {
        "extreme": extreme,
        "score": int(score),
        "move_atr": round(move_atr, 2),
        "large_candle": large_candle,
        "upper_rejection": bool(upper_rejection),
        "lower_rejection": bool(lower_rejection),
        "loc01": round(float(loc), 2),
        "reason": (
            f"move={move_atr:.2f} ATR, large_candle={large_candle}, "
            f"upper_rej={bool(upper_rejection)}, lower_rej={bool(lower_rejection)}, loc={loc:.2f}"
        ),
    }


def detect_market_shake(frames: dict[str, pd.DataFrame], window: int = 20) -> dict[str, Any]:
    """Layer 4 — "kocokan": alternation, wick indecision, liquidity sweep,
    compression-before-expansion."""
    m15 = frames.get("M15")
    if m15 is None or len(m15) < window + 10:
        return {"shake_detected": False, "score": 0, "reason": "insufficient M15 bars"}

    win = m15.iloc[-window:]
    o, h, l, c = (win[k].astype(float) for k in ("open", "high", "low", "close"))

    direction = (c > o).astype(int)
    flips = int((direction.diff().abs() == 1).sum())
    alternation_score = min(6, flips)

    rng = (h - l).clip(lower=1e-9)
    body = (c - o).abs()
    wick_ratio_recent = float(((rng - body) / rng).iloc[-6:].mean())
    wick_score = 6 if wick_ratio_recent >= 0.5 else (3 if wick_ratio_recent >= 0.35 else 0)

    prior_hi = float(h.iloc[:-3].max()) if len(win) > 3 else float(h.max())
    prior_lo = float(l.iloc[:-3].min()) if len(win) > 3 else float(l.min())
    tail = win.iloc[-3:]
    swept_high = bool((tail["high"].astype(float) > prior_hi).any() and float(tail["close"].iloc[-1]) < prior_hi)
    swept_low = bool((tail["low"].astype(float) < prior_lo).any() and float(tail["close"].iloc[-1]) > prior_lo)
    sweep_score = 5 if (swept_high or swept_low) else 0

    early = rng.iloc[:-5] if len(rng) > 5 else rng
    late = rng.iloc[-3:]
    compressed_then_expand = bool(len(early) and float(late.mean()) > 1.3 * float(early.mean()))
    expansion_score = 3 if compressed_then_expand else 0

    total = alternation_score + wick_score + sweep_score + expansion_score
    return {
        "shake_detected": bool(total >= 10),
        "score": int(min(20, total)),
        "alternation": flips,
        "wick_ratio_recent": round(wick_ratio_recent, 2),
        "liquidity_sweep_high": swept_high,
        "liquidity_sweep_low": swept_low,
        "compressed_then_expand": compressed_then_expand,
        "reason": (
            f"alternation={flips}, wick_ratio={wick_ratio_recent:.2f}, "
            f"sweep_high={swept_high}, sweep_low={swept_low}, expand={compressed_then_expand}"
        ),
    }


def detect_final_push(frames: dict[str, pd.DataFrame], bias: str | None) -> dict[str, Any]:
    """Layer 5 — entry only after intention is revealed. Reuses the M5
    rejection/reclaim trigger from Decision Engine v3 (`_m5_trigger`)."""
    if bias not in ("BUY", "SELL"):
        return {"final_push": False, "score": 0, "reason": "no directional bias yet"}

    m5 = frames.get("M5")
    trig = _m5_trigger(m5, bias)

    m15 = frames.get("M15")
    momentum_ok = False
    if m15 is not None and len(m15) >= 3:
        last = m15.iloc[-1]
        if bias == "BUY":
            momentum_ok = bool(float(last["close"]) > float(last["open"]))
        else:
            momentum_ok = bool(float(last["close"]) < float(last["open"]))

    score = (14 if trig.get("ok") else (6 if trig.get("near") else 0)) + (6 if momentum_ok else 0)
    return {
        "final_push": bool(trig.get("ok")),
        "score": int(min(20, score)),
        "m5_trigger": trig,
        "m15_momentum_ok": momentum_ok,
        "reason": trig.get("reason") or "M5 belum konfirmasi final push",
    }
