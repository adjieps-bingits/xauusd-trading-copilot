"""Franz Layer 1 — market regime detection: "what battlefield are we in?"

Reuses the existing H4 thesis calculation (EMA20 vs close, from
`xaucopilot.tpie.thesis_h4`) across Weekly / Daily / H4 / H1 frames instead
of re-deriving directional bias per timeframe from scratch.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from xaucopilot.tpie.thesis_h4 import evaluate_h4

REGIME_TFS = ("W1", "D1", "H4", "H1")


def _oscillation_score(h4: pd.DataFrame | None) -> float:
    """0..1 — how often price whips across its own EMA20 on H4 recently.

    High score = repeated rejection / no continuation (sideways proxy).
    """
    if h4 is None or len(h4) < 25:
        return 0.0
    c = h4["close"].astype(float)
    ema = c.ewm(span=20, adjust=False).mean()
    sign = (c > ema).astype(int)
    flips = int((sign.diff().abs() == 1).iloc[-20:].sum())
    return round(min(1.0, flips / 8.0), 3)  # 8+ flips in 20 bars ~= pure chop


def detect_regime(frames: dict[str, pd.DataFrame]) -> dict[str, Any]:
    per_tf = {tf: evaluate_h4(frames.get(tf)) for tf in REGIME_TFS}
    theses = [per_tf[tf]["thesis"] for tf in REGIME_TFS]
    bull = theses.count("BULL")
    bear = theses.count("BEAR")
    unclear = theses.count("UNCLEAR")
    n = len(REGIME_TFS)
    osc = _oscillation_score(frames.get("H4"))
    reasons = [f"{tf}={per_tf[tf]['thesis']}" for tf in REGIME_TFS]

    if bull >= 3 and osc < 0.5:
        regime, htf_bias, agree = "TRENDING_BULL", "BUY", bull
        reasons.append(f"{bull}/{n} timeframes bullish, continuation behavior (whipsaw={osc}).")
    elif bear >= 3 and osc < 0.5:
        regime, htf_bias, agree = "TRENDING_BEAR", "SELL", bear
        reasons.append(f"{bear}/{n} timeframes bearish, continuation behavior (whipsaw={osc}).")
    elif unclear >= 2 and bull == bear:
        regime, htf_bias, agree = "UNCLEAR", None, unclear
        reasons.append("Conflicting timeframe information — no clear structure.")
    elif osc >= 0.5 or (bull + bear) <= 1:
        regime, htf_bias, agree = "SIDEWAYS", None, max(bull, bear)
        reasons.append(f"Repeated rejection / no continuation (whipsaw={osc}).")
    else:
        regime, htf_bias, agree = "UNCLEAR", None, max(bull, bear, unclear)
        reasons.append("No dominant alignment across W1/D1/H4/H1.")

    if regime.startswith("TRENDING"):
        alignment_score = round(20.0 * (agree / n), 1)
    elif regime == "SIDEWAYS":
        alignment_score = round(20.0 * osc, 1)
    else:
        alignment_score = round(20.0 * (1 - osc) * 0.25, 1)

    return {
        "market_regime": regime,
        "htf_bias": htf_bias,
        "alignment_score": alignment_score,
        "oscillation_score": osc,
        "per_timeframe": per_tf,
        "reasons": reasons,
    }
