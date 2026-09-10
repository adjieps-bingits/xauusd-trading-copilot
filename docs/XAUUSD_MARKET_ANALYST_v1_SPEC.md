# XAUUSD Market Analyst Module v1

**Status:** SPV APPROVED design · LOCK · 2026-09-10  
**Product role:** Trading map generator (bukan signal soup)  
**Parent:** Decision Engine v3 (V1 risk guard) + TPIE Playbook  

---

## Satu kalimat

> V1 = disiplin eksekusi.  
> Market Analyst = **izin psikologis yang objektif** + peta peluang (karakter hari / bias / area).

Bukan prediksi “hari ini pasti bull.”  
Bukan reopen holy-grail astro/cycle sebagai trigger.

---

## Kenapa V1 jarang eksekusi (diagnosa)

V1 `BUY_PLAN` / `SELL_PLAN` butuh **semua** lampu hijau:

```text
H4 clear + H1 not fighting + M15 PULLBACK_AREA + M5 trigger OK + score ≥ 70
```

Itu bagus sebagai **risk guard**, tapi terlalu pasif untuk gaya scalp/SNR lo.

Masalah Januari bukan “kurang entry.”  
Masalah = **kapan agresif vs kapan berhenti.**

Jadi solusi bukan longgarkan auto-entry mentah.  
Solusi = tambah **Daily / Live Map** di atas V1.

---

## Hierarki knowledge (WAJIB)

| Level | Isi | Role |
|-------|-----|------|
| **1 Decision** | H4 / H1 / M15 structure (TPIE) | Otak utama |
| **2 Location** | SNR + Fibonacci | Area, bukan “pasti mantul” |
| **3 Timing** | M5 rejection (V1) | Trigger eksekusi |
| **4 Context** | Astronacci / calendar (opsional) | Context only — **bukan trigger** |

❌ Indicator soup (RSI/MACD/Stoch/BB/Ichimoku stack)  
❌ Astro/cycle sebagai SELL NOW  
❌ Klaim win%  

---

## Output: Market Character + Aggression

```text
MARKET CHARACTER: TRENDING_BULL | TRENDING_BEAR | RANGE | REVERSAL_RISK
AGGRESSION: 1–5
PREFERRED: BUY_ONLY | SELL_ONLY | SNR_BOTH | REDUCE
```

| Aggression | Arti |
|------------|------|
| 1 | Jangan maksa |
| 2 | Normal kecil / range scalp plan |
| 3 | Normal scalp |
| 4 | Momentum kuat — January-like candidate |
| 5 | Extreme expansion — hati-hati chase; pullback only |

### Mode berburu (plan, bukan spam entry)

```text
Market Character
      |
  -----------------------------
  |            |              |
Trend Day   Range Day   Reversal Risk
  |            |              |
Trend scalp  SNR scalp   Counter scalp (hati-hati)
  |
Fib pullback area
  |
M5 trigger (V1)
```

---

## Fibonacci (location tool)

- Ambil impulse terakhir (swing low→high atau high→low pada H1/M15).  
- Zona: 38.2 / 50 / 61.8.  
- Output: `BUY/SELL AREA` + “tunggu M5”.  
- **Bukan** “fib pasti bounce.”

## SNR map

- Support / resistance dari swing H1/M15.  
- Strength 1–10 dari: touches, TF, jarak ATR, apakah near extreme.  
- Plan RANGE: buy support / sell resistance — untuk **human + map**; auto-bot tetap V1 sampai review.

## Astronacci

- Layer 4 context only.  
- Research verdict: NULL sebagai predictor.  
- UI boleh tampil: `ASTRO CONTEXT: research-null — do not trigger`.  
- Tidak mempengaruhi `BUY_PLAN` auto.

---

## Relasi ke Execution Agent

| Layer | Auto trade demo? |
|-------|------------------|
| V1 Decision `BUY_PLAN`/`SELL_PLAN` | Ya (sim/demo) — tetap ketat |
| Market Analyst map | **Tidak auto** di v1 module — human + journal compare 2–4 minggu |
| Range SNR plan | Tercatat sebagai opportunity; **belum** buka order agent |

Setelah 2–4 minggu bandingkan: apakah map cocok dengan keputusan manual lo?

---

## Expected behavior vs V1

- **Lebih sering punya rencana** (trend / range / reversal map).  
- **Bukan otomatis 2–3× lebih banyak auto entry.**  
- Lebih sering entry hanya kalau nanti kita aktifkan hunter mode setelah review — bukan sekarang.

---

## Implementasi Cursor (v1 module)

1. `market_character` dari H4/H1 + ATR percentile + location  
2. `fib_zones` + `snr_map`  
3. `format_daily_map` Bahasa Indonesia  
4. Streamlit page **Daily Map** + print di live_loop  
5. Persist snapshot JSON di meta / events `MARKET_MAP`  
6. **Jangan** ubah gate `BUY_PLAN` V1 di patch ini  

---

## Keputusan SPV

| Item | Verdict |
|------|---------|
| Market Character | **APPROVE** |
| Fibonacci location | **APPROVE** |
| SNR map | **APPROVE** |
| Astro as context | **APPROVE (non-trigger)** |
| Astro/cycle as entry | **REJECT** |
| Longgarkan auto V1 sekarang | **REJECT** (tunggu review map) |
