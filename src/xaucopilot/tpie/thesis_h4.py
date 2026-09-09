"""H4 thesis — permission / context only (not entry)."""

from __future__ import annotations

import pandas as pd


def _ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def evaluate_h4(h4: pd.DataFrame) -> dict:
    if h4 is None or len(h4) < 25:
        return {
            "thesis": "UNCLEAR",
            "reason": "insufficient H4 bars",
            "close": None,
            "ema20": None,
            "permission": False,
        }
    c = h4["close"].astype(float)
    ema20 = _ema(c, 20)
    last_c = float(c.iloc[-1])
    last_e = float(ema20.iloc[-1])
    prev_c = float(c.iloc[-2])
    prev_e = float(ema20.iloc[-2])

    if last_c > last_e:
        thesis = "BULL"
        reason = f"H4 close {last_c:.2f} > EMA20 {last_e:.2f}"
    elif last_c < last_e:
        thesis = "BEAR"
        reason = f"H4 close {last_c:.2f} < EMA20 {last_e:.2f}"
    else:
        thesis = "UNCLEAR"
        reason = "H4 close ≈ EMA20"

    # flip hint: crossed this bar
    flipped = (prev_c - prev_e) * (last_c - last_e) < 0
    return {
        "thesis": thesis,
        "reason": reason,
        "close": last_c,
        "ema20": last_e,
        "permission": thesis in ("BULL", "BEAR"),
        "flip_hint": bool(flipped),
    }
