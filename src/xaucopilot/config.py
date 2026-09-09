"""Copilot paths and MT5 symbol candidates."""

from __future__ import annotations

from pathlib import Path

from xaucopilot import COPILOT_DATA, DEFAULT_DB, SCHEMA_PATH

SYMBOL_CANDIDATES = ("XAUUSD", "XAUUSDm", "GOLD", "XAUUSD.")
TFS = ("M5", "M15", "H1", "H4")
POLL_SECONDS = 30
LOOKBACK = {
    "M5": 1500,
    "M15": 800,
    "H1": 500,
    "H4": 400,
}

MT5_TF_NAME = {
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
}

WIB = "Asia/Jakarta"


def db_path() -> Path:
    return DEFAULT_DB


def schema_path() -> Path:
    return SCHEMA_PATH


def ensure_data_dir() -> Path:
    COPILOT_DATA.mkdir(parents=True, exist_ok=True)
    return COPILOT_DATA
