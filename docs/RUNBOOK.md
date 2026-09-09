# Runbook — kamu yang nge-run, AI yang baca hasil

Goal: setiap percobaan **terdokumentasi** (config + metrics + artifacts), biar trial-and-error kelihatan dan makin pinter dari history.

## Satu perintah (recommended)

Setelah `data/silver` sudah ada (sekali `build` cukup, kecuali ganti feature family):

```bat
cd /d "d:\Antigravity\Project\Random\XAUUSD TIME–PRICE INTELLIGENCE ENGINE"
python -m tpie research --tag nama_pendek --notes "hipotesis: apa yang diubah & kenapa"
```

Ini otomatis: **label → ablation → walk-forward → backtest → REPORT.md + index.csv**.

Hasil ada di:

- `experiments/<timestamp>_<tag>/REPORT.md`
- `experiments/<timestamp>_<tag>/metrics.json`
- `experiments/<timestamp>_<tag>/artifacts/`
- `experiments/index.csv` (ringkasan semua run)
- `experiments/LATEST.txt`

Lihat history:

```bat
python -m tpie journal
python -m tpie analyze
```

Kalau udah kelar, kabarin AI — cukup paste output CMD atau bilang “cek `experiments/LATEST`”.

## Pertama kali / data baru

```bat
python -m tpie build --families technical,fibonacci,cycle,gann
python -m tpie research --tag baseline_after_build --notes "first full pass after MT5 CSV"
```

## Step manual (kalau mau pecah)

```bat
python -m tpie label
python -m tpie ablation
python -m tpie walk-forward --families technical,fibonacci,cycle
python -m tpie backtest
python -m tpie analyze
```

Tanpa `research`, folder experiment **tidak** auto-terbuat. Pakai `research` biar journal lengkap.

Skip step (cepat iterasi policy backtest saja):

```bat
python -m tpie research --tag bt_thresh_065 --notes "min_prob 0.65" --skip-label --skip-ablation --skip-walk-forward
```

(ubah dulu `config/experiment.yaml` → `backtest.min_probability`, lalu run).

## Aturan dokumentasi (biar makin pinter)

1. **Satu perubahan = satu tag.** Jangan campur “label + threshold + SL” di satu run tanpa notes jelas.
2. Isi `--notes` singkat: hipotesis + expected outcome.
3. Setelah FAIL/PASS, tulis 1 baris di `docs/LEARNINGS.md` (atau biar AI yang append setelah lo kabarin).
4. Jangan klaim edge sebelum **GATE=PASS** di backtest OOS (spread + SL/TP).
5. Walk-forward **harus** di-run ulang setelah ganti label (kalau tidak, AUC/acc bisa dari label lama).

## File penting

| Path | Isi |
|------|-----|
| `config/experiment.yaml` | knobs aktif (label, backtest, gates) |
| `data/gold/*` | output terakhir (overwrite tiap run) |
| `experiments/` | **history** — jangan dihapus sembarangan |
| `docs/LEARNINGS.md` | lesson dari tiap trial |

## Split terkunci

- Train → 2023-12-31  
- Valid 2024–2025  
- Test 2026-01-01 → today  
- `allow_ratio_fallback: false`
