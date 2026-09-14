"""Full-tape copilot plan simulation. Same rules as the lab reveal. Not a profit claim."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from xaucopilot.agent.exit_engine import DEFAULT_SCALP_POINTS, points_to_price
from xaucopilot.lab.replay import REVEAL_BARS, _load
from xaucopilot.lab.tape import LAB_DIR

SIM_PATH = LAB_DIR / "copilot_sim.parquet"
# 0.01 lot XAUUSDm: about $1 per $1 price move. Spread is not deducted.
USD_PER_PRICE = 1.0
DEFAULT_MIN_SCORE = 70
DEFAULT_TP_POINTS = float(DEFAULT_SCALP_POINTS)
DEFAULT_HORIZON = REVEAL_BARS
_FEATURES: pd.DataFrame | None = None


def _asof(left: pd.DataFrame, right: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    r = right[["datetime", *cols]].sort_values("datetime")
    return pd.merge_asof(left.sort_values("datetime"), r, on="datetime", direction="backward")


def joined_features() -> pd.DataFrame:
    """Causal features. Cached. Params are applied later so the tape is not rebuilt."""
    global _FEATURES
    if _FEATURES is not None:
        return _FEATURES
    _FEATURES = _build_features()
    return _FEATURES


def _build_features() -> pd.DataFrame:
    m5 = _load("M5").reset_index(drop=True)
    m15 = _load("M15").reset_index(drop=True)
    h1 = _load("H1").reset_index(drop=True)
    h4 = _load("H4").reset_index(drop=True)

    h4["ema20"] = h4["close"].astype(float).ewm(span=20, adjust=False).mean()
    h4["thesis"] = np.where(h4["close"] > h4["ema20"], "BULL", np.where(h4["close"] < h4["ema20"], "BEAR", "UNCLEAR"))
    h4.loc[:23, "thesis"] = "UNCLEAR"

    atr = (h1["high"] - h1["low"]).rolling(14).mean()
    atr = atr.where(atr > 0, 1.0).fillna(1.0)
    # Same as evaluate_h1: last 3 bodies share the current bar's ATR, not each bar's ATR.
    h1["s3"] = (h1["close"] - h1["open"]).rolling(3).sum() / atr
    h1["last_bull"] = h1["close"] > h1["open"]
    h1["h1_ready"] = np.arange(len(h1)) >= 4

    hi = m15["high"].rolling(20).max()
    lo = m15["low"].rolling(20).min()
    span = (hi - lo).clip(lower=1e-9)
    m15["loc"] = (m15["close"] - lo) / span
    m15["zone_lo"] = lo
    m15["zone_hi"] = hi
    m15["zone_span"] = hi - lo
    rng = m15["high"] - m15["low"]
    m15["big"] = rng > 1.8 * rng.rolling(20).median()
    bear = m15["close"] < m15["open"]
    bull = m15["close"] > m15["open"]
    m15["recent_bear"] = bear.shift(1).rolling(3).max().fillna(0).astype(bool)
    m15["recent_bull"] = bull.shift(1).rolling(3).max().fillna(0).astype(bool)
    m15["m15_ready"] = np.arange(len(m15)) >= 19
    m15["m15_px"] = m15["close"]

    o, h, l, c = m5["open"], m5["high"], m5["low"], m5["close"]
    prev_h = h.shift(1)
    prev_l = l.shift(1)
    bar_rng = (h - l).clip(lower=1e-9)
    wick_low = np.minimum(o, c) - l
    wick_high = h - np.maximum(o, c)
    m5["ok_buy"] = ((c > o) & (wick_low >= 0.35 * bar_rng)) | ((c > prev_h) & (c > o))
    m5["ok_sell"] = ((c < o) & (wick_high >= 0.35 * bar_rng)) | ((c < prev_l) & (c < o))
    lo20 = l.rolling(20, min_periods=1).min()
    hi20 = h.rolling(20, min_periods=1).max()
    span20 = (hi20 - lo20).clip(lower=1e-9)
    m5["near_low"] = (c - lo20) / span20 <= 0.35
    m5["near_high"] = (hi20 - c) / span20 <= 0.35
    m5["m5_ready"] = np.arange(len(m5)) >= 4

    x = m5[["datetime", "open", "high", "low", "close", "ok_buy", "ok_sell", "near_low", "near_high", "m5_ready"]].copy()
    x = _asof(x, h4, ["thesis"])
    x = _asof(x, h1, ["s3", "last_bull", "h1_ready"])
    x = _asof(
        x,
        m15,
        ["loc", "zone_lo", "zone_hi", "zone_span", "big", "recent_bear", "recent_bull", "m15_ready", "m15_px"],
    )

    thesis = x["thesis"].fillna("UNCLEAR")
    ready_h1 = x["h1_ready"].fillna(False).astype(bool)
    s3 = x["s3"]
    last_bull = x["last_bull"].fillna(False).astype(bool)
    bull = thesis.eq("BULL")
    bear = thesis.eq("BEAR")
    fighting = (bull & ready_h1 & (s3 < -0.5)) | (bear & ready_h1 & (s3 > 0.5))
    agree = (bull & ((s3 > 0) | last_bull)) | (bear & ((s3 < 0) | ~last_bull))
    warning = np.where(~ready_h1, "UNKNOWN", np.where(fighting, "CAUTION", np.where(agree, "OK", "SOFT")))

    loc = x["loc"]
    big = x["big"].fillna(False).astype(bool)
    ready_m15 = x["m15_ready"].fillna(False).astype(bool)
    pullback = ready_m15 & ((bull & x["recent_bear"].fillna(False) & (loc < 0.65)) | (bear & x["recent_bull"].fillna(False) & (loc > 0.35)))
    chase = ready_m15 & ((bull & big & (loc > 0.85)) | (bear & big & (loc < 0.15)) | (~bull & ~bear & big))
    mid = ready_m15 & ~chase & ~pullback & loc.between(0.35, 0.65)
    extended = ready_m15 & ~chase & ~pullback & ~mid
    location = np.where(~ready_m15, "UNKNOWN", np.where(chase, "CHASE", np.where(pullback, "PULLBACK_AREA", np.where(mid, "MID_RANGE", "EXTENDED"))))

    side_buy = bull
    ok = np.asarray(
        np.where(side_buy, x["ok_buy"].fillna(False), x["ok_sell"].fillna(False))
        & x["m5_ready"].fillna(False)
        & (bull | bear),
        dtype=bool,
    )
    near = np.where(side_buy, x["near_low"].fillna(False), x["near_high"].fillna(False)) & x["m5_ready"].fillna(False) & (bull | bear)

    h4_pts = np.where(bull | bear, 25, 0)
    h1_pts = np.where(warning == "OK", 20, np.where(warning == "SOFT", 10, np.where(warning == "CAUTION", 0, 5)))
    m15_pts = np.where(location == "PULLBACK_AREA", 20, np.where(location == "MID_RANGE", 8, np.where(location == "CHASE", 0, 5)))
    m5_pts = np.where(ok, 20, np.where(near, 10, 0))
    struct = np.where((location == "PULLBACK_AREA") | (location == "EXTENDED"), 10, 5)
    penalty = np.where(chase, 10, 0) + np.where(fighting, 8, 0)
    score = np.clip(h4_pts + h1_pts + m15_pts + m5_pts + struct - penalty, 0, 100)

    return pd.DataFrame(
        {
            "datetime": x["datetime"],
            "score": score.astype(int),
            "bull": bull.to_numpy(),
            "bear": bear.to_numpy(),
            "fighting": fighting.to_numpy(),
            "chase": chase.to_numpy(),
            "pullback": location == "PULLBACK_AREA",
            "ok": ok,
            "entry": x["m15_px"].to_numpy(),
            "zone_sl": np.where(side_buy, x["zone_lo"] - 0.15 * x["zone_span"], x["zone_hi"] + 0.15 * x["zone_span"]),
        }
    )


def signal_frame(
    min_score: int = DEFAULT_MIN_SCORE,
    tp_points: float = DEFAULT_TP_POINTS,
    sl_points: float | None = None,
) -> pd.DataFrame:
    """Vector copy of compute_decision + suggest_scalp. Causal. No future bars.

    sl_points None keeps the live rule: SL = invalidasi zona.
    """
    feat = joined_features()
    bull = feat["bull"].to_numpy()
    bear = feat["bear"].to_numpy()
    plan = (
        (bull | bear)
        & ~feat["fighting"].to_numpy()
        & ~feat["chase"].to_numpy()
        & feat["pullback"].to_numpy()
        & feat["ok"].to_numpy()
        & (feat["score"].to_numpy() >= int(min_score))
    )
    entry = feat["entry"].to_numpy()
    delta_tp = points_to_price(tp_points)
    if sl_points is None:
        sl = feat["zone_sl"].to_numpy()
    else:
        delta_sl = points_to_price(sl_points)
        sl = np.where(bull, entry - delta_sl, entry + delta_sl)
    tp = np.where(bull, entry + delta_tp, entry - delta_tp)
    action = np.where(plan & bull, "BUY_PLAN", np.where(plan & bear, "SELL_PLAN", "OTHER"))
    out = pd.DataFrame(
        {
            "datetime": feat["datetime"],
            "action": action,
            "side": np.where(bull, "BUY", np.where(bear, "SELL", "")),
            "entry": np.round(entry, 2),
            "sl": np.round(sl, 2),
            "tp": np.round(tp, 2),
            "score": feat["score"].to_numpy(),
        }
    )
    out.loc[out["action"] == "OTHER", ["side", "entry", "sl", "tp"]] = None
    return out


def simulate_taken(
    signals: pd.DataFrame | None = None,
    horizon: int = DEFAULT_HORIZON,
    min_score: int = DEFAULT_MIN_SCORE,
    tp_points: float = DEFAULT_TP_POINTS,
    sl_points: float | None = None,
) -> pd.DataFrame:
    """One position: next plan only after the previous path has resolved."""
    horizon = max(1, int(horizon))
    sig = signals if signals is not None else signal_frame(min_score=min_score, tp_points=tp_points, sl_points=sl_points)
    m5 = _load("M5").reset_index(drop=True)
    plan = sig["action"].isin(["BUY_PLAN", "SELL_PLAN"]).to_numpy()
    start = plan & np.concatenate([[True], sig["action"].to_numpy()[1:] != sig["action"].to_numpy()[:-1]])
    idx = np.flatnonzero(start)
    high = m5["high"].to_numpy()
    low = m5["low"].to_numpy()
    close = m5["close"].to_numpy()
    times = m5["datetime"].to_numpy()
    rows = []
    busy_until = -1
    for i in idx:
        if i <= busy_until:
            continue
        side = sig.at[i, "side"]
        entry = float(sig.at[i, "entry"])
        sl = float(sig.at[i, "sl"])
        tp = float(sig.at[i, "tp"])
        if not np.isfinite(entry) or not np.isfinite(sl) or not np.isfinite(tp):
            continue
        status, result, exit_i, exit_px = "UNRESOLVED", "OPEN", min(i + horizon, len(m5) - 1), float(close[min(i + horizon, len(m5) - 1)])
        last_j = i
        for step, j in enumerate(range(i + 1, min(i + 1 + horizon, len(m5))), start=1):
            last_j = j
            if side == "BUY":
                sl_hit = low[j] <= sl
                tp_hit = high[j] >= tp
            else:
                sl_hit = high[j] >= sl
                tp_hit = low[j] <= tp
            if sl_hit:
                status, result, exit_i, exit_px = "SL", "LOSS", j, sl
                break
            if tp_hit:
                status, result, exit_i, exit_px = "TP", "WIN", j, tp
                break
            if step == horizon:
                status, result, exit_i, exit_px = "UNRESOLVED", "OPEN", j, float(close[j])
        busy_until = exit_i
        move = (exit_px - entry) if side == "BUY" else (entry - exit_px)
        rows.append(
            {
                "datetime": pd.Timestamp(times[i]),
                "exit_datetime": pd.Timestamp(times[exit_i]),
                "side": side,
                "entry": entry,
                "sl": sl,
                "tp": tp,
                "score": int(sig.at[i, "score"]),
                "status": status,
                "result": result,
                "exit_price": round(float(exit_px), 2),
                "bars": int(last_j - i),
                "usd": round(float(move) * USD_PER_PRICE, 2),
            }
        )
    return pd.DataFrame(rows)


def summarize(trades: pd.DataFrame) -> dict:
    if trades.empty:
        return {"trades": 0, "wins": 0, "losses": 0, "open": 0, "win_rate": None, "win_usd": 0.0, "lose_usd": 0.0, "net_usd": 0.0}
    wins = trades["result"].eq("WIN")
    losses = trades["result"].eq("LOSS")
    closed = int(wins.sum() + losses.sum())
    win_usd = float(trades.loc[wins, "usd"].sum())
    lose_usd = float(trades.loc[losses, "usd"].sum())
    return {
        "trades": int(len(trades)),
        "wins": int(wins.sum()),
        "losses": int(losses.sum()),
        "open": int(trades["result"].eq("OPEN").sum()),
        "win_rate": None if closed == 0 else round(100.0 * int(wins.sum()) / closed, 1),
        "win_usd": round(win_usd, 2),
        "lose_usd": round(lose_usd, 2),
        "net_usd": round(win_usd + lose_usd, 2),
        "lot": 0.01,
        "usd_per_price": USD_PER_PRICE,
        "horizon_m5": REVEAL_BARS,
        "note": "Satu posisi. SL menang jika satu bar kena dua-duanya. Spread belum dipotong. Bukan janji untung.",
    }


def write_sim(path: Path | None = None) -> tuple[pd.DataFrame, dict]:
    path = path or SIM_PATH
    trades = simulate_taken()
    path.parent.mkdir(parents=True, exist_ok=True)
    trades.to_parquet(path, index=False)
    summary = summarize(trades)
    path.with_suffix(".json").write_text(pd.Series(summary).to_json(), encoding="utf-8")
    return trades, summary
