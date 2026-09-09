"""MetaTrader5 history + live candle helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable

import pandas as pd

from tpie.logging_util import log


def _import_mt5():
    try:
        import MetaTrader5 as mt5
    except ImportError as exc:
        raise ImportError(
            "MetaTrader5 package missing. Install with: pip install MetaTrader5 "
            "(Windows + running MT5 terminal required)."
        ) from exc
    return mt5


def init_mt5(path: str | None = None) -> None:
    mt5 = _import_mt5()
    ok = mt5.initialize(path) if path else mt5.initialize()
    if not ok:
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    info = mt5.terminal_info()
    acc = mt5.account_info()
    log(f"MT5 connected | terminal={getattr(info, 'name', '?')} | account={getattr(acc, 'login', '?')}")


def shutdown_mt5() -> None:
    mt5 = _import_mt5()
    mt5.shutdown()


def resolve_symbol(candidates: Iterable[str]) -> str:
    mt5 = _import_mt5()
    for name in candidates:
        info = mt5.symbol_info(name)
        if info is not None:
            if not info.visible:
                mt5.symbol_select(name, True)
            log(f"MT5 symbol resolved: {name}")
            return name
    raise RuntimeError(f"None of symbols found in MT5 Market Watch: {list(candidates)}")


def rates_to_df(rates) -> pd.DataFrame:
    if rates is None or len(rates) == 0:
        return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])
    df = pd.DataFrame(rates)
    # MT5 'time' is typically broker/server epoch seconds
    df["datetime"] = pd.to_datetime(df["time"], unit="s", utc=True)
    vol_col = "tick_volume" if "tick_volume" in df.columns else "real_volume"
    out = pd.DataFrame(
        {
            "datetime": df["datetime"],
            "open": df["open"].astype(float),
            "high": df["high"].astype(float),
            "low": df["low"].astype(float),
            "close": df["close"].astype(float),
            "volume": df[vol_col].astype(float),
        }
    )
    return out.sort_values("datetime").drop_duplicates("datetime").reset_index(drop=True)


def fetch_m15_history(
    symbol: str,
    years: int = 10,
    end: datetime | None = None,
) -> pd.DataFrame:
    """Pull ~N years of M15 bars ending at `end` (UTC now by default)."""
    mt5 = _import_mt5()
    end = end or datetime.now(timezone.utc)
    start = end - timedelta(days=int(years * 365.25) + 7)
    log(f"Fetching {symbol} M15 | {start.date()} -> {end.date()} (~{years}y)")
    rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_M15, start, end)
    if rates is None or len(rates) == 0:
        # fallback: copy_rates_from_pos with large count
        bars = int(years * 365.25 * 24 * 4)
        log(f"copy_rates_range empty; fallback copy_rates_from_pos bars={bars}")
        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M15, 0, bars)
    df = rates_to_df(rates)
    if df.empty:
        raise RuntimeError(f"No M15 rates returned for {symbol}: {mt5.last_error()}")
    return df


def fetch_m15_latest(symbol: str, bars: int = 500) -> pd.DataFrame:
    mt5 = _import_mt5()
    rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M15, 0, int(bars))
    df = rates_to_df(rates)
    if df.empty:
        raise RuntimeError(f"No latest M15 rates for {symbol}: {mt5.last_error()}")
    return df
