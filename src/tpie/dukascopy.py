"""Dukascopy public datafeed -> XAUUSD M15 (no MT5 / no API key).

Downloads daily BID M1 `.bi5` candles, decodes LZMA, resamples to M15.
Office-laptop friendly: only needs `requests` + stdlib.
"""

from __future__ import annotations

import struct
import time
from datetime import date, datetime, timedelta, timezone
from io import BytesIO

import lzma
import pandas as pd
import requests

from tpie.logging_util import log

BASE = "https://datafeed.dukascopy.com/datafeed"
# XAUUSD prices in bi5 are integers / POINT
XAUUSD_POINT = 1000.0
M1_FMT = ">5If"  # sec_into_day, O, H, L, C, volume
M1_SIZE = struct.calcsize(M1_FMT)


def _day_url(symbol: str, d: date) -> str:
    # Dukascopy months are 0-indexed (Jan=00)
    return f"{BASE}/{symbol}/{d.year}/{d.month - 1:02d}/{d.day:02d}/BID_candles_min_1.bi5"


def _decode_m1_bi5(payload: bytes, day: date) -> pd.DataFrame:
    if not payload:
        return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])
    try:
        raw = lzma.decompress(payload)
    except lzma.LZMAError:
        return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])
    if len(raw) < M1_SIZE:
        return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])

    n = len(raw) // M1_SIZE
    rows = []
    base = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    for i in range(n):
        sec, o, h, l, c, vol = struct.unpack_from(M1_FMT, raw, i * M1_SIZE)
        rows.append(
            {
                "datetime": base + timedelta(seconds=int(sec)),
                "open": o / XAUUSD_POINT,
                "high": h / XAUUSD_POINT,
                "low": l / XAUUSD_POINT,
                "close": c / XAUUSD_POINT,
                "volume": float(vol),
            }
        )
    return pd.DataFrame(rows)


def _fetch_day(session: requests.Session, symbol: str, d: date, retries: int = 3) -> pd.DataFrame:
    url = _day_url(symbol, d)
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            resp = session.get(url, timeout=30)
            if resp.status_code == 404:
                return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])
            if resp.status_code in {429, 503}:
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return _decode_m1_bi5(resp.content, d)
        except requests.RequestException as exc:
            last_err = exc
            time.sleep(1.0 * (attempt + 1))
    if last_err is not None and (
        "Timeout" in type(last_err).__name__ or "timeout" in str(last_err).lower()
    ):
        raise RuntimeError(
            "Cannot reach datafeed.dukascopy.com (timeout). "
            "Office firewall often blocks this. Use CSV drop-in instead: "
            "put xauusd_m15.csv into data/raw/ then run python -m tpie build"
        ) from last_err
    return pd.DataFrame(columns=["datetime", "open", "high", "low", "close", "volume"])


def resample_m1_to_m15(m1: pd.DataFrame) -> pd.DataFrame:
    if m1.empty:
        return m1.copy()
    x = m1.set_index("datetime").sort_index()
    ohlc = x.resample("15min", label="left", closed="left").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )
    ohlc = ohlc.dropna(subset=["open", "high", "low", "close"]).reset_index()
    return ohlc


def fetch_xauusd_m15(
    years: float = 10.0,
    symbol: str = "XAUUSD",
    end: date | None = None,
    sleep_s: float = 0.05,
) -> pd.DataFrame:
    """Download ~N years of XAUUSD and return M15 OHLCV (UTC)."""
    end = end or datetime.now(timezone.utc).date()
    start = end - timedelta(days=int(years * 365.25) + 5)
    # skip pure weekends at iteration level still hits Fri-Sun files; empty ok
    log(f"Dukascopy fetch {symbol} M1->M15 | {start} -> {end} (~{years}y)")
    log("This can take a while on office Wi-Fi — progress prints every 30 days.")

    session = requests.Session()
    session.headers.update({"User-Agent": "tpie-dukascopy/0.1"})
    chunks: list[pd.DataFrame] = []
    d = start
    done = 0
    total_days = (end - start).days + 1
    while d <= end:
        if d.weekday() < 5:  # Mon-Fri
            day_df = _fetch_day(session, symbol, d)
            if not day_df.empty:
                chunks.append(day_df)
            time.sleep(sleep_s)
        done += 1
        if done % 30 == 0:
            log(f"progress {done}/{total_days} days | chunks={len(chunks)}")
        d += timedelta(days=1)

    if not chunks:
        raise RuntimeError("Dukascopy returned no bars — check network / symbol.")
    m1 = pd.concat(chunks, ignore_index=True).drop_duplicates("datetime").sort_values("datetime")
    m15 = resample_m1_to_m15(m1)
    log(f"decoded M1 bars={len(m1)} -> M15 bars={len(m15)}")
    return m15.reset_index(drop=True)
