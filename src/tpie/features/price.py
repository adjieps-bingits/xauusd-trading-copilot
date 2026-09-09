"""Price / technical feature family."""

from __future__ import annotations

import numpy as np
import pandas as pd

from tpie.utils import atr, ema, rsi


def _macd(close: pd.Series, fast: int, slow: int, signal: int) -> tuple[pd.Series, pd.Series, pd.Series]:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def _adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr_s = tr.rolling(period).mean()
    plus_di = 100 * pd.Series(plus_dm, index=close.index).rolling(period).mean() / atr_s
    minus_di = 100 * pd.Series(minus_dm, index=close.index).rolling(period).mean() / atr_s
    dx = (100 * (plus_di - minus_di).abs() / (plus_di + minus_di)).replace([np.inf, -np.inf], np.nan)
    return dx.rolling(period).mean()


def add_technical_features(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    p = cfg["price_features"]
    out = df.copy()
    c, h, l = out["close"], out["high"], out["low"]

    out["atr"] = atr(h, l, c, cfg["label"]["atr_period"])
    win = int(p["atr_percentile_window"])
    out["atr_pctile"] = out["atr"].rolling(win).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False
    )

    for n in p["ema_periods"]:
        out[f"ema_{n}"] = ema(c, int(n))

    out["rsi"] = rsi(c, int(p["rsi_period"]))
    out["adx"] = _adx(h, l, c, int(p["adx_period"]))
    macd_cfg = p["macd"]
    m, s, hist = _macd(c, macd_cfg["fast"], macd_cfg["slow"], macd_cfg["signal"])
    out["macd"], out["macd_signal"], out["macd_hist"] = m, s, hist
    out["roc"] = c.pct_change(8) * 100.0

    out["trend_bull_20_50"] = (out["ema_20"] > out["ema_50"]).astype(int)
    out["trend_bull_50_200"] = (out["ema_50"] > out["ema_200"]).astype(int)

    swing_n = int(cfg["fibonacci"]["swing_lookback"])
    swing_high = h.rolling(swing_n).max()
    swing_low = l.rolling(swing_n).min()
    out["dist_to_swing_high_atr"] = (swing_high - c) / out["atr"]
    out["dist_to_swing_low_atr"] = (c - swing_low) / out["atr"]
    return out
