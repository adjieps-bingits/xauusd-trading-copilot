"""H1 early warning vs H4 thesis."""

from __future__ import annotations

import pandas as pd


def evaluate_h1(h1: pd.DataFrame, h4_thesis: str) -> dict:
    if h1 is None or len(h1) < 5:
        return {
            "warning": "UNKNOWN",
            "agree": False,
            "reason": "insufficient H1 bars",
            "signed_sum3": None,
        }
    o = h1["open"].astype(float)
    c = h1["close"].astype(float)
    # proxy ATR as mean range last 14
    rng = (h1["high"].astype(float) - h1["low"].astype(float)).rolling(14).mean()
    atr = float(rng.iloc[-1]) if pd.notna(rng.iloc[-1]) and rng.iloc[-1] > 0 else 1.0
    signed = (c - o) / atr
    s3 = float(signed.iloc[-3:].sum())
    last_bull = float(c.iloc[-1]) > float(o.iloc[-1])

    if h4_thesis == "BULL":
        agree = s3 > 0 or last_bull
        fighting = s3 < -0.5
    elif h4_thesis == "BEAR":
        agree = s3 < 0 or (not last_bull)
        fighting = s3 > 0.5
    else:
        agree = False
        fighting = False

    if fighting:
        warning = "CAUTION"
        reason = f"H1 fighting H4 thesis (signed_sum3={s3:.2f})"
    elif agree:
        warning = "OK"
        reason = f"H1 agrees with H4 (signed_sum3={s3:.2f})"
    else:
        warning = "SOFT"
        reason = f"H1 soft / mixed (signed_sum3={s3:.2f})"

    return {
        "warning": warning,
        "agree": bool(agree),
        "fighting": bool(fighting),
        "reason": reason,
        "signed_sum3": s3,
    }
