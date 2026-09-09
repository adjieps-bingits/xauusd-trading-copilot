"""Triple-barrier labels: barrier_v1 (close entry) + barrier_v2 (next-open entry).

barrier_v1 (LEGACY — signal close as barrier origin):
  Barriers from close[t]; scan t+1…t+H.

barrier_v2 (EXECUTION-ALIGNED — matches locked backtest):
  Signal at bar t close (features <= t).
  entry_price = open[t+1]
  SL/TP distances from ATR[t] (known at signal), applied to entry_price
  Management bars: t+2 … t+1+max_hold  (same as backtest; no same-bar-as-entry fill path)
  Same-bar TP+SL on a management bar → SL first (conservative)
  Neither within horizon → exclude (NaN)
  Incomplete (no room for entry+hold) → NaN

Side modes: fade | trend (unchanged).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _side_short(ad: float, side_mode: str) -> bool | None:
    if ad == 0:
        return None
    if side_mode == "fade":
        return bool(ad > 0)
    if side_mode == "trend":
        return bool(ad < 0)
    raise ValueError(f"unknown side_mode={side_mode}")


def _scan_barriers_v1(
    close: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    atr: np.ndarray,
    ad: np.ndarray,
    *,
    sl_m: float,
    tp_m: float,
    max_hold: int,
    side_mode: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Legacy: barriers from close[t], scan t+1…t+max_hold."""
    n = len(close)
    y = np.full(n, np.nan)
    hit = np.zeros(n, dtype=int)
    r = np.full(n, np.nan)

    for t in range(n - max_hold):
        a = atr[t]
        if not np.isfinite(a) or a <= 0:
            continue
        short = _side_short(float(ad[t]), side_mode)
        if short is None:
            continue
        c = close[t]
        sl_dist = sl_m * a
        tp_dist = tp_m * a
        if short:
            sl_px, tp_px = c + sl_dist, c - tp_dist
        else:
            sl_px, tp_px = c - sl_dist, c + tp_dist

        for k in range(1, max_hold + 1):
            hi, lo = high[t + k], low[t + k]
            if short:
                hit_sl, hit_tp = hi >= sl_px, lo <= tp_px
            else:
                hit_sl, hit_tp = lo <= sl_px, hi >= tp_px
            if hit_sl and hit_tp:
                y[t], hit[t], r[t] = 0.0, -1, -sl_m
                break
            if hit_sl:
                y[t], hit[t], r[t] = 0.0, -1, -sl_m
                break
            if hit_tp:
                y[t], hit[t], r[t] = 1.0, 1, tp_m
                break
    return y, hit, r


def _scan_barriers_v2(
    open_: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    atr: np.ndarray,
    ad: np.ndarray,
    *,
    sl_m: float,
    tp_m: float,
    max_hold: int,
    side_mode: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Next-open entry; manage from bar after entry (align locked backtest).

    Returns y, hit, r, entry, sl_px, tp_px (NaN where unlabeled).
    Need bars through index t+1+max_hold inclusive → t max = n-max_hold-2.
    """
    n = len(open_)
    y = np.full(n, np.nan)
    hit = np.zeros(n, dtype=int)
    r = np.full(n, np.nan)
    entry_a = np.full(n, np.nan)
    sl_a = np.full(n, np.nan)
    tp_a = np.full(n, np.nan)

    # last management index = t+1+max_hold < n  →  t <= n-max_hold-2
    last_t = n - max_hold - 2
    for t in range(max(0, last_t + 1)):
        a = atr[t]
        if not np.isfinite(a) or a <= 0:
            continue
        short = _side_short(float(ad[t]), side_mode)
        if short is None:
            continue
        e = open_[t + 1]
        if not np.isfinite(e):
            continue
        sl_dist = sl_m * a
        tp_dist = tp_m * a
        if short:
            sl_px, tp_px = e + sl_dist, e - tp_dist
        else:
            sl_px, tp_px = e - sl_dist, e + tp_dist

        entry_a[t] = e
        sl_a[t] = sl_px
        tp_a[t] = tp_px

        # manage from t+2 .. t+1+max_hold (matches backtest)
        start_j = t + 2
        end_j = t + 1 + max_hold
        for j in range(start_j, end_j + 1):
            hi, lo = high[j], low[j]
            if short:
                hit_sl, hit_tp = hi >= sl_px, lo <= tp_px
            else:
                hit_sl, hit_tp = lo <= sl_px, hi >= tp_px
            if hit_sl and hit_tp:
                y[t], hit[t], r[t] = 0.0, -1, -sl_m
                break
            if hit_sl:
                y[t], hit[t], r[t] = 0.0, -1, -sl_m
                break
            if hit_tp:
                y[t], hit[t], r[t] = 1.0, 1, tp_m
                break
        # neither → leave NaN (exclude)
    return y, hit, r, entry_a, sl_a, tp_a


# Back-compat alias used by older scripts
def _scan_barriers(*args, **kwargs):
    return _scan_barriers_v1(*args, **kwargs)


def add_barrier_labels(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Append barrier win / R columns. Requires approach_dir + atr (+ open for v2)."""
    bcfg = cfg.get("barrier") or {}
    if not bcfg.get("enabled", True):
        return df

    version = str(bcfg.get("semantics_version", "barrier_v1")).lower()
    sl_m = float(bcfg.get("sl_atr", cfg.get("backtest", {}).get("sl_atr", 1.0)))
    tp_m = float(bcfg.get("tp_atr", cfg.get("backtest", {}).get("tp_atr", 1.5)))
    max_hold = int(bcfg.get("max_hold_bars", cfg.get("backtest", {}).get("max_hold_bars", 16)))
    side_mode = str(bcfg.get("side_mode", "fade")).lower()
    same_bar = str(bcfg.get("same_bar", "sl_first")).lower()
    neither = str(bcfg.get("neither", "exclude")).lower()
    compute_both = bool(bcfg.get("compute_both", True))

    if side_mode not in {"fade", "trend"}:
        raise ValueError("barrier side_mode must be fade|trend")
    if same_bar != "sl_first":
        raise ValueError("requires same_bar=sl_first")
    if neither != "exclude":
        raise ValueError("requires neither=exclude")
    if version not in {"barrier_v1", "barrier_v2"}:
        raise ValueError(f"unknown barrier semantics_version={version}")

    out = df.copy()
    if "approach_dir" not in out.columns:
        raise ValueError("approach_dir missing — run reversal labels first")
    if version == "barrier_v2" and "open" not in out.columns:
        raise ValueError("barrier_v2 requires open column")

    high = out["high"].to_numpy(float)
    low = out["low"].to_numpy(float)
    atr = out["atr"].to_numpy(float)
    ad = out["approach_dir"].to_numpy(float)
    close = out["close"].to_numpy(float)
    open_ = out["open"].to_numpy(float) if "open" in out.columns else None

    modes = ["fade", "trend"] if compute_both else [side_mode]
    for mode in modes:
        if version == "barrier_v2":
            y, hit, r, entry, sl_px, tp_px = _scan_barriers_v2(
                open_,
                high,
                low,
                atr,
                ad,
                sl_m=sl_m,
                tp_m=tp_m,
                max_hold=max_hold,
                side_mode=mode,
            )
            out[f"barrier_{mode}_entry"] = entry
            out[f"barrier_{mode}_sl"] = sl_px
            out[f"barrier_{mode}_tp"] = tp_px
        else:
            y, hit, r = _scan_barriers_v1(
                close, high, low, atr, ad, sl_m=sl_m, tp_m=tp_m, max_hold=max_hold, side_mode=mode
            )
        out[f"y_barrier_{mode}_win"] = y
        out[f"barrier_{mode}_hit"] = hit
        out[f"barrier_{mode}_r"] = r

    out["y_barrier_win"] = out[f"y_barrier_{side_mode}_win"]
    out["barrier_hit"] = out[f"barrier_{side_mode}_hit"]
    out["barrier_r"] = out[f"barrier_{side_mode}_r"]
    if version == "barrier_v2":
        out["barrier_entry"] = out[f"barrier_{side_mode}_entry"]
        out["barrier_sl"] = out[f"barrier_{side_mode}_sl"]
        out["barrier_tp"] = out[f"barrier_{side_mode}_tp"]

    # Purge horizon in bars: v2 needs entry + hold = max_hold+1 from signal
    purge_bars = max_hold + 1 if version == "barrier_v2" else max_hold

    out.attrs["barrier_semantics"] = {
        "version": version,
        "sl_atr": sl_m,
        "tp_atr": tp_m,
        "max_hold_bars": max_hold,
        "purge_bars_hint": purge_bars,
        "side_mode": side_mode,
        "compute_both": compute_both,
        "same_bar": same_bar,
        "neither": neither,
        "entry": "next_open" if version == "barrier_v2" else "signal_close",
        "manage_from": "bar_after_entry" if version == "barrier_v2" else "t+1",
    }
    return out
