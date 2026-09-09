"""XAUUSD Trading Copilot — decision-support OS (not a BUY bot)."""

from __future__ import annotations

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
COPILOT_DATA = PROJECT_ROOT / "data" / "copilot"
DEFAULT_DB = COPILOT_DATA / "copilot.db"
SCHEMA_PATH = PACKAGE_ROOT / "db" / "schema.sql"
