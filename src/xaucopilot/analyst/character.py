"""Market character + aggression (Layer 1 analyst). Not an entry signal."""

from __future__ import annotations

from typing import Any

import pandas as pd

from xaucopilot.tpie.location_m15 import evaluate_m15
from xaucopilot.tpie.thesis_h4 import evaluate_h4
from xaucopilot.tpie.warning_h1 import evaluate_h1


def _atr_percentile(df: pd.DataFrame, n: int = 14, look: int = 100) -> dict[str, Any]:
    if df is None or len(df) < n + 5:
        return {"atr": None, "pct": 50.0, "regime": "UNKNOWN"}
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    c = df["close"].astype(float)
    prev = c.shift(1)
    tr = pd.concat([(h - l), (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(n).mean().iloc[-1])
    hist = tr.rolling(n).mean().dropna().iloc[-look:]
    if len(hist) < 10:
        return {"atr": atr, "pct": 50.0, "regime": "NORMAL"}
    pct = float((hist < atr).mean() * 100.0)
    if pct >= 75:
        regime = "HIGH"
    elif pct <= 25:
        regime = "LOW"
    else:
        regime = "NORMAL"
    return {"atr": atr, "pct": round(pct, 1), "regime": regime}


def evaluate_character(frames: dict) -> dict[str, Any]:
    h4 = evaluate_h4(frames.get("H4"))
    h1 = evaluate_h1(frames.get("H1"), h4["thesis"])
    m15 = evaluate_m15(frames.get("M15"), h4["thesis"])
    atr = _atr_percentile(frames.get("H1") if frames.get("H1") is not None else frames.get("M15"))

    thesis = h4.get("thesis")
    fighting = bool(h1.get("fighting"))
    chase = bool(m15.get("chase"))
    loc = m15.get("location")

    # Default
    character = "RANGE"
    preferred = "SNR_BOTH"
    aggression = 2
    reasons: list[str] = []

    if thesis == "UNCLEAR":
        character = "RANGE"
        preferred = "SNR_BOTH"
        aggression = 2
        reasons.append("H4 tidak jelas → mode range / jangan maksa arah.")
    elif fighting and chase:
        character = "REVERSAL_RISK"
        preferred = "REDUCE"
        aggression = 1
        reasons.append("H1 fighting + harga chase → kurangi agresi (anti Jan-29).")
    elif fighting:
        character = "REVERSAL_RISK"
        preferred = "REDUCE"
        aggression = 2
        reasons.append("H1 melawan H4 → early warning, stop ADD.")
    elif thesis == "BULL" and not fighting:
        character = "TRENDING_BULL"
        preferred = "BUY_ONLY"
        aggression = 3
        reasons.append("H4 bull + H1 tidak fighting → bias BUY.")
        if atr.get("regime") == "HIGH" and loc in ("PULLBACK_AREA", "MID_RANGE"):
            aggression = 4
            reasons.append("ATR tinggi + lokasi oke → January-like candidate (agresif terukur).")
        if atr.get("regime") == "HIGH" and chase:
            aggression = 4
            preferred = "BUY_ONLY"
            reasons.append("Expansion + extended: jangan chase; tunggu pullback kecil.")
        if loc == "PULLBACK_AREA":
            aggression = max(aggression, 4)
            reasons.append("Pullback area di trend bull — fokus BUY.")
    elif thesis == "BEAR" and not fighting:
        character = "TRENDING_BEAR"
        preferred = "SELL_ONLY"
        aggression = 3
        reasons.append("H4 bear + H1 tidak fighting → bias SELL.")
        if atr.get("regime") == "HIGH" and loc in ("PULLBACK_AREA", "MID_RANGE"):
            aggression = 4
            reasons.append("ATR tinggi + lokasi oke → momentum day candidate.")
        if chase:
            reasons.append("Extended bear: jangan FOMO sell; tunggu pullback.")

    if atr.get("regime") == "LOW" and character.startswith("TRENDING"):
        aggression = min(aggression, 3)
        reasons.append("ATR rendah — jangan overclaim January mode.")

    # Plan mix (psychological permission, not win%)
    if preferred == "BUY_ONLY":
        mix = {"BUY": 70, "WAIT": 20, "COUNTER": 10}
    elif preferred == "SELL_ONLY":
        mix = {"SELL": 70, "WAIT": 20, "COUNTER": 10}
    elif preferred == "REDUCE":
        mix = {"WAIT": 60, "SCALP": 30, "COUNTER": 10}
    else:
        mix = {"BUY_SUP": 40, "SELL_RES": 40, "WAIT": 20}

    label = {
        "TRENDING_BULL": "[TREND DAY BULL]",
        "TRENDING_BEAR": "[TREND DAY BEAR]",
        "RANGE": "[RANGE DAY]",
        "REVERSAL_RISK": "[REVERSAL RISK]",
    }.get(character, character)

    return {
        "character": character,
        "label": label,
        "aggression": aggression,
        "preferred": preferred,
        "plan_mix": mix,
        "atr": atr,
        "h4": h4,
        "h1": h1,
        "m15": m15,
        "reasons": reasons,
        "mode_hint": {
            "TRENDING_BULL": "BUY pullback · avoid counter SELL",
            "TRENDING_BEAR": "SELL pullback · avoid counter BUY",
            "RANGE": "Buy support · Sell resistance · no mid chase",
            "REVERSAL_RISK": "Reduce size · no ADD · protect if in position",
        }.get(character, ""),
    }
