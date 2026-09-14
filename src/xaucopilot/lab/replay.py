"""Replay tape sliced at a cursor. Future bars are not returned."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

from xaucopilot.agent.exit_engine import DEFAULT_SCALP_POINTS, points_to_price
from xaucopilot.analyst.character import evaluate_character
from xaucopilot.analyst.fibonacci import evaluate_fib
from xaucopilot.analyst.snr import evaluate_snr
from xaucopilot.decision.engine_v3 import compute_decision
from xaucopilot.lab.tape import LAB_DIR

LIMITS = {"H4": 300, "H1": 400, "M15": 500, "M5": 500}
REVEAL_BARS = 12  # 1 hour of M5


@lru_cache(maxsize=8)
def _load(tf: str) -> pd.DataFrame:
    path = LAB_DIR / f"xauusdm_{tf.lower()}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Pita belum ada: {path}. Jalankan scripts/build_lab_tape.py")
    df = pd.read_parquet(path, columns=["datetime", "open", "high", "low", "close", "tick_volume"])
    df = df.rename(columns={"tick_volume": "volume"})
    df["datetime"] = pd.to_datetime(df["datetime"])
    return df.sort_values("datetime").reset_index(drop=True)


def tape_bounds() -> tuple[pd.Timestamp, pd.Timestamp]:
    m5 = _load("M5")
    return m5["datetime"].iloc[0], m5["datetime"].iloc[-1]


def snap_m5(when: pd.Timestamp) -> pd.Timestamp:
    """Last closed M5 at or before `when`. Never a future bar."""
    when = pd.Timestamp(when)
    m5 = _load("M5")
    cut = m5.loc[m5["datetime"] <= when, "datetime"]
    if cut.empty:
        raise ValueError("Kursor sebelum awal pita M5.")
    return pd.Timestamp(cut.iloc[-1])


def bars_asof(tf: str, cursor: pd.Timestamp, limit: int | None = None) -> pd.DataFrame:
    cursor = pd.Timestamp(cursor)
    df = _load(tf)
    idx = int(df["datetime"].searchsorted(cursor, side="right"))
    n = LIMITS[tf] if limit is None else int(limit)
    start = max(0, idx - n)
    out = df.iloc[start:idx].reset_index(drop=True)
    if not out.empty and pd.Timestamp(out["datetime"].max()) > cursor:
        raise RuntimeError("leak: frame includes a bar after the cursor")
    return out


def history_asof(tf: str, cursor: pd.Timestamp) -> pd.DataFrame:
    """All closed bars at or before the cursor. No forward bars. No tail cap."""
    cursor = pd.Timestamp(cursor)
    df = _load(tf)
    idx = int(df["datetime"].searchsorted(cursor, side="right"))
    out = df.iloc[:idx].reset_index(drop=True)
    if not out.empty and pd.Timestamp(out["datetime"].max()) > cursor:
        raise RuntimeError("leak: history includes a bar after the cursor")
    return out


def frames_asof(cursor: pd.Timestamp) -> dict[str, pd.DataFrame]:
    return {tf: bars_asof(tf, cursor) for tf in LIMITS}


def decide(cursor: pd.Timestamp) -> dict:
    """Same brain as live. Does not read live lifecycle or write copilot.db."""
    frames = frames_asof(cursor)
    dec = compute_decision(frames, memory=None, has_open_position=False, mode="scalp")
    character = evaluate_character(frames)
    price = dec.get("price")
    fib = evaluate_fib(frames, price)
    snr = evaluate_snr(frames, price)
    dec["lab_character"] = character.get("character")
    dec["lab_character_label"] = character.get("label")
    dec["lab_fib"] = _brief_fib(fib)
    dec["lab_snr"] = _brief_snr(snr)
    dec["lab_fib_map"] = fib
    dec["lab_snr_map"] = snr
    dec["suggested"] = suggest_scalp(dec)
    dec["cursor"] = str(pd.Timestamp(cursor))
    return dec


def day_plans(start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    """
    Copilot plans on [start, end], end inclusive, never after end.
    Consecutive bars of the same plan collapse to the first bar.
    """
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    m5 = _load("M5")
    times = m5.loc[(m5["datetime"] >= start) & (m5["datetime"] <= end), "datetime"]
    out: list[dict] = []
    prev = None
    for ts in times:
        dec = compute_decision(frames_asof(ts), memory=None, has_open_position=False, mode="scalp")
        action = dec.get("action")
        if action in ("BUY_PLAN", "SELL_PLAN") and action != prev:
            sug = suggest_scalp(dec)
            out.append(
                {
                    "cursor": str(pd.Timestamp(ts)),
                    "action": action,
                    "side": sug.get("side"),
                    "entry": sug.get("entry"),
                    "sl": sug.get("sl"),
                    "tp": sug.get("tp"),
                    "score": dec.get("setup_score"),
                    "bias": dec.get("bias"),
                }
            )
        prev = action if action in ("BUY_PLAN", "SELL_PLAN") else None
    return out


def suggest_scalp(dec: dict) -> dict:
    action = dec.get("action")
    price = dec.get("price")
    zone = dec.get("zone") or {}
    delta = points_to_price(DEFAULT_SCALP_POINTS)
    if action == "BUY_PLAN" and price is not None:
        return {
            "side": "BUY",
            "entry": round(float(price), 2),
            "sl": None if zone.get("invalid") is None else round(float(zone["invalid"]), 2),
            "tp": round(float(price) + delta, 2),
            "note": f"TP pencopet {DEFAULT_SCALP_POINTS} poin. Bukan tiket MT5.",
        }
    if action == "SELL_PLAN" and price is not None:
        return {
            "side": "SELL",
            "entry": round(float(price), 2),
            "sl": None if zone.get("invalid") is None else round(float(zone["invalid"]), 2),
            "tp": round(float(price) - delta, 2),
            "note": f"TP pencopet {DEFAULT_SCALP_POINTS} poin. Bukan tiket MT5.",
        }
    return {"side": "WAIT", "entry": None, "sl": None, "tp": None, "note": "Tidak ada rencana aktif."}


def future_m5(cursor: pd.Timestamp, n: int = REVEAL_BARS) -> pd.DataFrame:
    cursor = pd.Timestamp(cursor)
    m5 = _load("M5")
    return m5.loc[m5["datetime"] > cursor].head(int(n)).reset_index(drop=True)


def score_plan(side: str, entry: float | None, sl: float | None, tp: float | None, cursor: pd.Timestamp, n: int = REVEAL_BARS) -> dict:
    """Score a locked plan on bars AFTER the cursor. Conservative: SL wins a same-bar tie."""
    path = future_m5(cursor, n)
    if path.empty:
        return {"status": "NO_FUTURE", "result": "NONE"}
    end_close = float(path["close"].iloc[-1])
    start = float(path["open"].iloc[0])
    if side not in ("BUY", "SELL") or entry is None:
        return {
            "status": "NO_TRADE",
            "result": "WAIT",
            "end_close": end_close,
            "move": round(end_close - start, 2),
            "bars": int(len(path)),
        }
    entry_f = float(entry)
    for row in path.itertuples(index=False):
        hi, lo = float(row.high), float(row.low)
        if side == "BUY":
            sl_hit = sl is not None and lo <= float(sl)
            tp_hit = tp is not None and hi >= float(tp)
        else:
            sl_hit = sl is not None and hi >= float(sl)
            tp_hit = tp is not None and lo <= float(tp)
        if sl_hit and tp_hit:
            return _hit("SL", "LOSS", row.datetime, sl, end_close, len(path), "SL dan TP di bar yang sama. Dihitung SL.")
        if sl_hit:
            return _hit("SL", "LOSS", row.datetime, sl, end_close, len(path), "")
        if tp_hit:
            return _hit("TP", "WIN", row.datetime, tp, end_close, len(path), "")
    return {
        "status": "UNRESOLVED",
        "result": "OPEN",
        "end_close": end_close,
        "move": round(end_close - entry_f, 2) if side == "BUY" else round(entry_f - end_close, 2),
        "bars": int(len(path)),
        "note": f"TP/SL tidak kena dalam {len(path)} bar M5.",
    }


def _hit(status: str, result: str, ts, price, end_close, bars, note: str) -> dict:
    return {
        "status": status,
        "result": result,
        "exit_ts": str(pd.Timestamp(ts)),
        "exit_price": None if price is None else float(price),
        "end_close": end_close,
        "bars": int(bars),
        "note": note,
    }


def _brief_fib(fib: dict) -> str:
    if not fib or not fib.get("ok"):
        return "Fib tidak ada area."
    return f"Fib {fib.get('side_bias')} area {fib.get('area_lo')}–{fib.get('area_hi')}"


def _brief_snr(snr: dict) -> str:
    if not snr:
        return "SNR tidak ada."
    s = (snr.get("nearest_support") or {}).get("price")
    r = (snr.get("nearest_resistance") or {}).get("price")
    return f"SNR support {s} / resistance {r}"


def lab_dir() -> Path:
    return LAB_DIR
