"""SNR map — support/resistance strength (location), not auto entry."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _pivots(df: pd.DataFrame, left: int = 2, right: int = 2) -> tuple[list[float], list[float]]:
    if df is None or len(df) < left + right + 5:
        return [], []
    h = df["high"].astype(float).values
    l = df["low"].astype(float).values
    highs, lows = [], []
    for i in range(left, len(df) - right):
        if h[i] == max(h[i - left : i + right + 1]):
            highs.append(float(h[i]))
        if l[i] == min(l[i - left : i + right + 1]):
            lows.append(float(l[i]))
    return highs, lows


def _cluster(levels: list[float], tol: float) -> list[dict[str, Any]]:
    if not levels:
        return []
    levels = sorted(levels)
    clusters: list[list[float]] = [[levels[0]]]
    for x in levels[1:]:
        if abs(x - np.mean(clusters[-1])) <= tol:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    out = []
    for c in clusters:
        out.append({"price": round(float(np.mean(c)), 2), "touches": len(c)})
    return out


def evaluate_snr(frames: dict, price: float | None = None) -> dict[str, Any]:
    m15 = frames.get("M15")
    h1 = frames.get("H1")
    atr = None
    if h1 is not None and len(h1) >= 20:
        tr = (h1["high"] - h1["low"]).astype(float)
        atr = float(tr.iloc[-14:].mean())
    tol = max(0.5, (atr or 5.0) * 0.25)

    hi15, lo15 = _pivots(m15)
    hi1, lo1 = _pivots(h1, left=3, right=3)
    res = _cluster(hi15 + hi1, tol)
    sup = _cluster(lo15 + lo1, tol)

    def strength(row: dict, kind: str) -> int:
        s = min(10, 3 + row["touches"] * 2)
        # boost if from H1 proximity to price extreme
        if price is not None:
            dist = abs(row["price"] - price)
            if atr and dist <= atr:
                s = min(10, s + 2)
        return int(s)

    resistances = sorted(
        [{"price": r["price"], "strength": strength(r, "res"), "touches": r["touches"]} for r in res],
        key=lambda x: -x["strength"],
    )[:5]
    supports = sorted(
        [{"price": s["price"], "strength": strength(s, "sup"), "touches": s["touches"]} for s in sup],
        key=lambda x: -x["strength"],
    )[:5]

    nearest_sup = None
    nearest_res = None
    if price is not None:
        below = [s for s in supports if s["price"] <= price]
        above = [r for r in resistances if r["price"] >= price]
        nearest_sup = max(below, key=lambda x: x["price"]) if below else (supports[0] if supports else None)
        nearest_res = min(above, key=lambda x: x["price"]) if above else (resistances[0] if resistances else None)

    return {
        "supports": supports,
        "resistances": resistances,
        "nearest_support": nearest_sup,
        "nearest_resistance": nearest_res,
        "tol": round(tol, 2),
        "note": "SNR = peta level. Strength bukan winrate.",
    }
