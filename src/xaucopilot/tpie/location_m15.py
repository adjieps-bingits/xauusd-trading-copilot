"""M15 location — area quality (not trigger)."""

from __future__ import annotations

import pandas as pd


def evaluate_m15(m15: pd.DataFrame, h4_thesis: str) -> dict:
    if m15 is None or len(m15) < 20:
        return {
            "location": "UNKNOWN",
            "reason": "insufficient M15 bars",
            "chase": False,
            "pullback_area": False,
        }
    h = m15["high"].astype(float)
    l = m15["low"].astype(float)
    c = m15["close"].astype(float)
    o = m15["open"].astype(float)
    # recent swing window
    win = m15.iloc[-20:]
    hi = float(win["high"].max())
    lo = float(win["low"].min())
    last = float(c.iloc[-1])
    span = max(hi - lo, 1e-9)
    loc = (last - lo) / span  # 0=low, 1=high

    # chase: last bar large range near extreme in trend direction
    last_range = float(h.iloc[-1] - l.iloc[-1])
    med_range = float((h - l).iloc[-20:].median())
    big = last_range > 1.8 * med_range if med_range > 0 else False

    pullback = False
    chase = False
    if h4_thesis == "BULL":
        # pullback: dipped then reclaim-ish in lower/mid zone
        recent_bear = any(float(c.iloc[-k]) < float(o.iloc[-k]) for k in (2, 3, 4))
        pullback = recent_bear and loc < 0.65
        chase = big and loc > 0.85
    elif h4_thesis == "BEAR":
        recent_bull = any(float(c.iloc[-k]) > float(o.iloc[-k]) for k in (2, 3, 4))
        pullback = recent_bull and loc > 0.35
        chase = big and loc < 0.15
    else:
        pullback = False
        chase = big

    if chase:
        location = "CHASE"
        reason = f"Extended impulse near extreme (loc={loc:.2f}) — do not FOMO"
    elif pullback:
        location = "PULLBACK_AREA"
        reason = f"Pullback/reclaim zone candidate (loc={loc:.2f})"
    elif 0.35 <= loc <= 0.65:
        location = "MID_RANGE"
        reason = f"Price mid-range (loc={loc:.2f}) — WAIT for area"
    else:
        location = "EXTENDED"
        reason = f"Extended in window (loc={loc:.2f})"

    return {
        "location": location,
        "reason": reason,
        "chase": bool(chase),
        "pullback_area": bool(pullback),
        "loc01": float(loc),
    }
