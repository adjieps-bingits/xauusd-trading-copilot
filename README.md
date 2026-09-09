# XAUUSD Time-Price Intelligence Engine

**Laptop kantor: tidak perlu install MT5.**

## Cara paling aman di kantor

1. Ambil CSV XAUUSD M15 di rumah / hotspot / USB (dari MT5 PC lain, broker export, dll.)
2. Taruh di `data/raw/xauusd_m15.csv`
3. Kolom wajib: `datetime,open,high,low,close,volume` (tab-separated MT5 export juga OK)
4. Build sekali, lalu tiap eksperimen pakai **research** (auto journal):

```bash
pip install -e .
python -m tpie build --families technical,fibonacci,cycle,gann
python -m tpie research --tag nama_pendek --notes "hipotesis singkat"
python -m tpie journal
python -m tpie analyze
```

Detail: [`docs/RUNBOOK.md`](docs/RUNBOOK.md) · history lessons: [`docs/LEARNINGS.md`](docs/LEARNINGS.md) · folder: `experiments/`

## Opsional download tanpa MT5

```bash
python -m tpie fetch-dukascopy --years 10
```

Kalau firewall kantor block `datafeed.dukascopy.com` (sering terjadi), balik ke cara CSV di atas.

## Realtime

Butuh MT5 terminal — skip dulu di kantor. Fokus offline research.

## Splits

| Split | Range |
|-------|-------|
| Train | -> 2023-12-31 |
| Valid | 2024-01-01 -> 2025-12-31 |
| Test  | 2026-01-01 -> today |
