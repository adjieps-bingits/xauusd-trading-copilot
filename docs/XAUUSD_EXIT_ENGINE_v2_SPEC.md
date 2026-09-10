# Exit Engine v2 — Trader Journey (SPV LOCKED)

**Date:** 2026-09-10  
**Status:** APPROVED — match cerita Januari asli user  
**Parent:** Execution Agent + Market Analyst  

---

## Koreksi cerita Januari (penting)

Bukan: hold runner ribuan pip.  
Asli:

1. **Fase pencopet** — $100, lot 0.01, ambil potongan kecil → ~$500  
2. Withdraw sebagian (psikologi: uang market)  
3. **Fase attack** — naik lot (0.1), market masih bagus → scaling cepat  

Jadi **TP pencopet = CORE**. Runner hanya sekunder saat cushion + hari besar.

---

## Definisi poin XAUUSD (LOCK)

| Istilah | Arti |
|---------|------|
| **1 poin** | `0.01` pada harga MT5 XAUUSD (digit 2 style) |
| **150 poin** | harga bergerak **1.50** |
| Spread tipikal | ~0.20–0.30 (harus < target TP) |
| Approx PnL | 0.01 lot × 1.50 move ≈ **~$1.50** (broker-dependent) |

Jangan campur “pip forex” sembarangan. Log selalu pakai **points** + **price_delta**.

Default scalp TP: **150 poin** (boleh 100–200 via config).

---

## Equity phases

| Phase | Balance guide | Exit personality |
|-------|---------------|------------------|
| **SURVIVAL** | &lt; $500 | Scalp 100% close di TP pencopet |
| **CUSHION** | ≥ $500 | Tetap scalp default; flag “cushion achieved” |
| **ATTACK** | ≥ $500 **dan** market aggression ≥ 4 + TREND day | TP1 partial 50% @ 150 poin → sisa RUNNER (SL + thesis) |

Balance sumber: MT5 demo equity (demo mode) atau `agent_sim_balance` + closed PnL (simulator).

---

## Exit reasons (wajib di journal)

| Code | Meaning |
|------|---------|
| `TP_SCALP` | Full close di target pencopet |
| `TP_PARTIAL` | 50% bank di Attack mode |
| `SL_HIT` | Broker / sim SL |
| `THESIS_FLATTEN` | H4 lawan / NO_TRADE |
| `FORCE_FLAT_USER` | Manual cleanup |

---

## Priority saat posisi OPEN

```text
1. SL hit
2. TP_SCALP / TP_PARTIAL (Exit Engine)
3. THESIS_FLATTEN
4. else HOLD (no ADD)
```

---

## Yang ditolak

- Fixed TP 2R sebagai satu-satunya exit  
- No-TP ekstrem untuk Survival $100  
- Martingale / ADD otomatis saat untung  
