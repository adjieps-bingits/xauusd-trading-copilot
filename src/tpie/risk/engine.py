"""Probability → position sizing (confidence does not exceed max risk)."""

from __future__ import annotations


def size_from_probability(p: float, cfg: dict) -> dict:
    thr = cfg["models"]["probability_thresholds"]
    risk_cap = float(cfg["risk"]["max_risk_per_trade_pct"])
    base = float(cfg["risk"]["risk_per_trade_pct"])

    if p < thr["no_trade"]:
        return {"action": "NO_TRADE", "risk_pct": 0.0, "size_mult": 0.0}
    if p < thr["small"]:
        mult = 0.5
        bucket = "SMALL"
    elif p < thr["normal"]:
        mult = 1.0
        bucket = "NORMAL"
    else:
        mult = 1.0  # deliberately NOT >1 — avoid confidence inflation
        bucket = "HIGH_CONF"

    risk = min(base * mult, risk_cap)
    return {"action": "TRADE", "bucket": bucket, "risk_pct": risk, "size_mult": mult}
