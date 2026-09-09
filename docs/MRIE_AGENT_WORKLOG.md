# Agent / SPV — Copilot Phase 0.5–1 execute

## Done
- `docs/XAUUSD_COPILOT_v1_ARCHITECTURE.md` (incl. Daily Market Briefing Phase 2+)
- Package `src/xaucopilot/` + `db/schema.sql` → `data/copilot/copilot.db`
- `scripts/copilot_validate_feed.py` → `docs/DATA_VALIDATION_REPORT.md`
- `scripts/copilot_collect.py` (Phase 1; blocked until feed VALID)

## Blocked on this agent host
MT5 x64 terminal not attached (`IPC initialize failed`). User must run validation on Navacloud/PC with Exness MT5 open.

## User CMD (VPS / PC with MT5)
```bat
conda activate xauusd
set PYTHONPATH=src
pip install MetaTrader5
python scripts\copilot_validate_feed.py
python scripts\copilot_collect.py --once
```

No Signal Lab / RSI until Phase 4.
