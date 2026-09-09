# Navacloud / VPS — XAUUSD Copilot bootstrap

Repo ini berisi TPIE research archive + **XAUUSD Trading Copilot** (`src/xaucopilot/`).

## Di Navacloud (ada MT5 Exness)

```bash
git clone <URL_PRIVATE_REPO>
cd <repo>
# atau: conda create / pip install -r requirements.txt + pip install MetaTrader5
export PYTHONPATH=src   # Linux
# Windows VPS:
set PYTHONPATH=src

python scripts/copilot_validate_feed.py
# target: verdict VALID di docs/DATA_VALIDATION_REPORT.md

python scripts/copilot_collect.py --once
# lalu loop: python scripts/copilot_collect.py
```

Jangan mulai Signal Lab sebelum Phase 2 TPIE. Lihat `docs/XAUUSD_COPILOT_v1_ARCHITECTURE.md`.
