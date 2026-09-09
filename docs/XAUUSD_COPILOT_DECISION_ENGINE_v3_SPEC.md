# XAUUSD COPILOT DECISION ENGINE v3

**Real-time BUY / SELL / WAIT / NO TRADE — Specification (LOCKED)**  
**Status:** SPV APPROVED design · Analyst recommendation (bukan robot prediksi)  
**Date:** 2026-09-09  
**Bahasa output UI:** Indonesia  

Parent: playbook + TPIE Brain + Memory. Signal Lab indikator-soup **ditolak**.

---

## Satu kalimat produk

Copilot **update terus** dari MT5, lalu setiap siklus evaluasi:

> “Kondisi sekarang apa, apa yang harus ditunggu, dan apakah ADA rencana BUY/SELL yang valid — dengan alasan jelas.”

Manusia yang klik. Copilot = partner, bukan EA.

---

## Real-time = dua lapis

| Lapis | Frekuensi | Isi |
|-------|-----------|-----|
| **Market update** | Collector ~15–30s / tiap candle close | Harga + OHLCV M5/M15/H1/H4 ke SQLite |
| **Decision update** | Scalp **60s** (default); Intra 5m; Swing 15–60m | ACTION + score + alasan ID + rencana |

Jangan evaluasi keputusan tiap tick (noise BUY↔WAIT).

---

## Output wajib (Action Card)

```text
================================================
XAUUSD COPILOT · {waktu_WIB}
================================================
ACTION:        WAIT | BUY_PLAN | SELL_PLAN | NO_TRADE | HOLD
SETUP SCORE:   78/100   (bukan % menang)
BIAS:          BULLISH | BEARISH | NETRAL
HARGA:         ...

KENAPA:
1. ...
2. ...

TUNGGU / RENCANA:
- BUY jika: zona + konfirmasi M5
- SELL jika: ...
- Invalidasi: ...

PERINGATAN TRADER:
- (Memory / big-win → jangan ADD)

LAST UPDATE: ...
================================================
```

### Mapping ACTION

| ACTION | Arti untuk lo |
|--------|----------------|
| `NO_TRADE` | Thesis tidak jelas / chaos — jangan cari entry |
| `WAIT` | Bias ada, tapi lokasi/trigger belum — tunggu level |
| `BUY_PLAN` | Rencana buy siap (zona + syarat); **bukan** “klik sekarang wajib” |
| `SELL_PLAN` | Mirror |
| `HOLD` | Posisi terbuka + thesis masih hidup — jangan panik TP / jangan ADD liar |

Kalau Memory/big-win aktif → paksa menuju `WAIT` / `HOLD` + banner **JANGAN ADD**.

---

## Setup Score /100 (jujur)

Bukan probabilitas profit.

| Komponen | Max |
|----------|-----|
| H4 alignment | 25 |
| H1 momentum agree | 20 |
| M15 location (pullback area) | 20 |
| M5 trigger / proximity | 20 |
| Struktur jelas (swing) | 10 |
| Penalty chase / spread / soft H1 | −0…15 |

Label UI: **Skor Setup** — “syarat terpenuhi”.

---

## Indikator minimal (scalp — prioritas)

**Context:** H4 EMA20, H1 signed sum, ATR/range  
**Area:** swing high/low M15, prior structure  
**Trigger:** M5 rejection / reclaim (sederhana)  

**Tidak masuk v3:** RSI+MACD+Stoch+BB+Ichimoku pile.

---

## Mode

| Mode | Decision interval | TF fokus |
|------|-------------------|----------|
| **scalp** (default) | 60s | M5–M15 + H4/H1 context |
| intraday | 300s | H1/M15 |
| swing | 900s+ | H4 |

v3 implementasi pertama = **scalp** only; mode lain stub.

---

## Live Decision Loop (pseudocode)

```text
while running:
  optional: poll MT5 → bars
  load bars
  TPIE thesis/warning/location
  Memory warnings
  score + ACTION + rencana ID
  save decision_snapshot
  print / push to UI
  sleep(interval)
```

---

## Bahasa Indonesia rules

- Kalimat pendek, bullet alasan.  
- Selalu sebut **invalidasi**.  
- Selalu bedakan “rencana” vs “wajib eksekusi”.  
- Setelah profit besar: teks **PROTECT → WAIT / jangan ADD**.

---

## Anti-patterns

- “BUY 87% pasti naik”  
- Ganti keputusan tiap detik  
- Override Memory/TPIE WAIT dengan BUY_PLAN agresif tanpa banner  
- Auto-order MT5  

---

## Implementasi file (v3 code)

- `src/xaucopilot/decision/` — score + action + ID text  
- `scripts/copilot_live_loop.py` — loop collector+decision  
- Streamlit **Kartu Aksi** + auto-refresh  

Journal/Memory tetap parallel (Phase 3).
