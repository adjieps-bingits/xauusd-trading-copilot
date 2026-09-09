"""Mathematical reversal labels (no lookahead in features — labels use future only).

LOCKED semantics (Option A — First Hit), config label.semantics_version:

  Reference price: close[t]
  ATR: feature atr[t] (Wilder-style from price features)
  Horizon: bars t+1 … t+H
  Threshold: atr_multiple * ATR[t]

  approach_dir = sign(close[t] - close[t - approach_bars])
                 masked to 0 if |move| < approach_min_atr * ATR[t]

  Scan bars in order. First side to reach ±threshold wins.
  Same bar both sides hit → AMBIGUOUS → exclude (NaN)
  Neither side hits → exclude (NaN)

  y_reversal (binary, approach-conditioned):
    up-approach  (ad>0): opposing DOWN hits first → 1; UP first → 0
    down-approach (ad<0): opposing UP hits first → 1; DOWN first → 0
    flat approach: exclude unless label_flat_approach (then first-hit dir only)

  Incomplete horizon (not enough future bars) → NaN
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _first_touch_dir(
    close: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    atr_arr: np.ndarray,
    horizon: int,
    thr_mult: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return fwd_up_atr, fwd_down_atr, first_dir (+1/-1/0), ambiguous (same-bar)."""
    n = len(close)
    fwd_up = np.full(n, np.nan)
    fwd_down = np.full(n, np.nan)
    first = np.zeros(n, dtype=int)
    ambiguous = np.zeros(n, dtype=bool)

    for t in range(n - horizon):
        a = atr_arr[t]
        if not np.isfinite(a) or a <= 0:
            continue
        thr = thr_mult * a
        c = close[t]
        up_hit = None
        down_hit = None
        max_up = 0.0
        max_down = 0.0
        for k in range(1, horizon + 1):
            up = high[t + k] - c
            down = c - low[t + k]
            if up > max_up:
                max_up = up
            if down > max_down:
                max_down = down
            if up_hit is None and up >= thr:
                up_hit = k
            if down_hit is None and down >= thr:
                down_hit = k
            if up_hit is not None and down_hit is not None:
                break
        fwd_up[t] = max_up / a
        fwd_down[t] = max_down / a
        if up_hit is not None and down_hit is not None and up_hit == down_hit:
            ambiguous[t] = True
            first[t] = 0
        elif up_hit is not None and (down_hit is None or up_hit < down_hit):
            first[t] = 1
        elif down_hit is not None and (up_hit is None or down_hit < up_hit):
            first[t] = -1
        else:
            first[t] = 0
    return fwd_up, fwd_down, first, ambiguous


def add_reversal_labels(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Append label columns. Call AFTER all features are built."""
    label_cfg = cfg["label"]
    horizon = int(label_cfg["horizon_bars"])
    approach = int(label_cfg["approach_bars"])
    thr = float(label_cfg["atr_multiple"])
    approach_min = float(label_cfg.get("approach_min_atr", 0.5))
    allow_flat = bool(label_cfg.get("label_flat_approach", False))
    mode = str(label_cfg.get("mode", "first_touch"))
    neither_rule = str(label_cfg.get("neither_hit", "exclude"))
    dual_rule = str(label_cfg.get("dual_hit_same_bar", "exclude"))

    if mode != "first_touch":
        raise ValueError(
            f"label.mode={mode!r} not supported. Locked semantics require mode=first_touch "
            f"(Option A). Refusing silent fallback."
        )
    if neither_rule != "exclude" or dual_rule != "exclude":
        raise ValueError(
            "Locked first-hit requires neither_hit=exclude and dual_hit_same_bar=exclude."
        )

    out = df.copy()
    close = out["close"].to_numpy(dtype=float)
    high = out["high"].to_numpy(dtype=float)
    low = out["low"].to_numpy(dtype=float)
    atr_arr = out["atr"].to_numpy(dtype=float)

    approach_move = out["close"] - out["close"].shift(approach)
    approach_dir = np.sign(approach_move).fillna(0).astype(int)
    tiny = approach_move.abs() < (approach_min * out["atr"])
    approach_dir = approach_dir.mask(tiny, 0)

    fwd_up, fwd_down, first, ambiguous = _first_touch_dir(
        close, high, low, atr_arr, horizon, thr
    )

    out["approach_dir"] = approach_dir.to_numpy()
    out["fwd_max_up_atr"] = fwd_up
    out["fwd_max_down_atr"] = fwd_down
    out["first_hit_dir"] = first
    out["label_ambiguous"] = ambiguous
    out["y_rev_up"] = (fwd_up >= thr).astype("float")
    out["y_rev_down"] = (fwd_down >= thr).astype("float")
    incomplete = ~np.isfinite(fwd_up)
    out.loc[incomplete, ["y_rev_up", "y_rev_down"]] = np.nan

    y_rev = np.full(len(out), np.nan, dtype=float)
    y_dir = np.full(len(out), np.nan, dtype=float)
    ad = out["approach_dir"].to_numpy()

    for i in range(len(out)):
        if incomplete[i]:
            continue
        if ambiguous[i]:
            continue  # dual_hit_same_bar=exclude
        if first[i] == 0:
            continue  # neither_hit=exclude

        if ad[i] == 0:
            if not allow_flat:
                continue
            # Flat: record first-hit direction as an event label (binary=1)
            y_rev[i] = 1.0
            y_dir[i] = float(first[i])
            continue

        if ad[i] > 0:
            # up-approach: DOWN first = reversal; UP first = continuation (0)
            if first[i] == -1:
                y_rev[i] = 1.0
                y_dir[i] = -1.0
            else:
                y_rev[i] = 0.0
                y_dir[i] = 1.0
        else:
            # down-approach: UP first = reversal; DOWN first = continuation (0)
            if first[i] == 1:
                y_rev[i] = 1.0
                y_dir[i] = 1.0
            else:
                y_rev[i] = 0.0
                y_dir[i] = -1.0

    out["y_reversal"] = y_rev
    out["y_reversal_dir"] = y_dir
    out.attrs["label_semantics"] = {
        "version": label_cfg.get("semantics_version", "first_hit_v1"),
        "mode": mode,
        "neither_hit": neither_rule,
        "dual_hit_same_bar": dual_rule,
        "reference": "close[t]",
        "horizon_bars": horizon,
        "atr_multiple": thr,
    }
    return out
