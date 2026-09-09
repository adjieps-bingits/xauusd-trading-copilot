# Navacloud / VPS — XAUUSD Copilot bootstrap

GitHub (private): `https://github.com/adjieps99/xauusd-trading-copilot`  
(Isi: TPIE archive + Copilot Phase 0.5–1)

## Clone di Navacloud (MT5 Exness sudah login)

```bat
git clone https://github.com/adjieps99/xauusd-trading-copilot.git
cd xauusd-trading-copilot
conda activate xauusd
set PYTHONPATH=src
pip install MetaTrader5
python scripts\copilot_validate_feed.py
python scripts\copilot_collect.py --once
```

Lihat `docs/XAUUSD_COPILOT_v1_ARCHITECTURE.md`. Jangan Signal Lab sebelum Phase 2.
