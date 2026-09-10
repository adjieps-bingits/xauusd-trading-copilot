# XAUUSD Copilot Execution Agent v1

**Status:** SPV APPROVED design · LOCK otak dulu · coding bertahap  
**Date:** 2026-09-10  
**Nama produk:** Execution Agent (bukan “Trading Bot / mesin uang”)  
**Parent:** Decision Engine v3 + Playbook TPIE + Trader Memory  

---

## Satu kalimat eksperimen

> Apakah decision framework yang sudah kita bangun bisa dieksekusi **konsisten tanpa emosi** di akun **DEMO** — dengan SL wajib dan tanpa averaging?

Bukan: “$100 → $5000 otomatis.”  
Ya: robot trainee untuk forward-test disiplin.

---

## Dua mode produk (paralel)

| Mode | Nama | Siapa eksekusi | Status |
|------|------|----------------|--------|
| **A** | Copilot Analyst | Manusia | ✅ sudah jalan |
| **B** | Execution Agent | Sim / Demo MT5 | 🔜 bertahap |

```text
        MT5 (data)
            |
     Decision Engine v3
            |
     -------------------
     |                 |
 Copilot UI      Execution Agent
  (manusia)      (tangan saja)
```

Bot **bukan otak baru**. Otak = Decision Engine v3 yang sama. Agent hanya menerjemahkan `BUY_PLAN` / `SELL_PLAN` / `WAIT` / `HOLD` / `NO_TRADE` jadi aksi posisi.

---

## Roadmap wajib (jangan lompat)

### Phase A — Execution Simulator (NEXT)

- **Tidak** kirim order ke MT5.
- Tiap decision cycle: “kalau saya eksekusi, entry/SL/lot di sini.”
- Paper position: OPEN / HOLD / EXIT tercatat di SQLite.
- UI: halaman **Agent Desk** + log eksekusi.
- Tujuan: pastikan mapping decision → order **masuk akal** sebelum sentuh broker.

### Phase B — MT5 Demo Auto Execution

- Hanya akun **DEMO** (hard gate di config).
- `order_send` BUY/SELL + SL **wajib** pada setiap open.
- Lot kecil fixed (default `0.01`) — bukan martingale.
- Semua fill + alasan masuk journal / `agent_trades`.

### Phase C — Review 30 hari

Bandingkan Agent vs manusia (journal):

| Metrik | Target eksperimen |
|--------|-------------------|
| Total trade | dicatat |
| Winrate | dicatat (bukan holy grail) |
| Average R | dicatat |
| Max DD | dicatat |
| Profit factor | dicatat |
| Violations (no SL / ADD / grid) | **harus 0** |

Pertanyaan review: Agent lebih disiplin? Terlalu lambat? Terlalu sering? Menangkap gaya Jan 26–28 runner tanpa meniru Jan 29?

---

## Strategy MVP (sama dengan Copilot v3 — jangan tambah indikator)

| Lapis | Syarat |
|-------|--------|
| Context H4 | Close vs EMA20 → BULL / BEAR permission |
| H1 | Tidak fighting thesis |
| Area M15 | Pullback / support-resistance zone |
| Trigger M5 | Rejection / reclaim searah bias |
| Memory | Big-win / force WAIT → **jangan open baru** |

Mapping ke posisi Agent:

| Decision ACTION | Agent behavior |
|-----------------|----------------|
| `NO_TRADE` / `WAIT` | Flat atau tahan flat — **no new entry** |
| `BUY_PLAN` | Open / sim BUY di zona + SL di bawah invalidasi |
| `SELL_PLAN` | Mirror |
| `HOLD` | Kelola posisi existing — **no ADD** |
| Memory block ADD | Abaikan trigger baru |

Exit / manage (v1 minimal):

- SL **selalu** terpasang (sim & demo).
- Tidak ada TP fixed 2R sebagai default (playbook: runner character).
- Exit dasar v1: hit SL **atau** thesis H4 flip / early-warning escalate ke flatten (detail di implementasi Phase A; jangan overbuild trail dulu).

---

## Guardrail KERAS (non-negotiable)

**DILARANG di Agent v1:**

- Averaging / martingale / grid / pyramid otomatis  
- Hapus / geser SL “karena yakin”  
- Auto ADD posisi kedua  
- Akun **LIVE** real money  
- Indikator soup (RSI/MACD/Stoch/BB/Ichimoku/…) sebagai otak baru  

**WAJIB:**

- `account_mode = demo | simulator` saja  
- Setiap open punya `sl` numerik  
- Max 1 posisi bersih per symbol (v1)  
- Risk per trade capped (default: fixed lot atau % kecil dari balance demo)  
- Log: timestamp, action, price, sl, reason_id, decision_score  

Kalau guardrail dilanggar → Agent **STOP** + flag violation (bukan diam-diam lanjut).

---

## Output Agent (CMD + UI)

```text
=================================================
EXECUTION AGENT v1
Time: ... WIB
Account: SIMULATOR | DEMO
Mode: SCALP

POSITION: FLAT | BUY 0.01 @ ... | SELL ...
STATE: WAIT | READY_TO_OPEN | HOLD | EXITING

ANALYSIS: (mirror Decision v3 singkat)
ACTION decision: WAIT / BUY_PLAN / ...

IF EXECUTE NOW:
  Side: BUY
  Entry: 2652
  SL: 2646
  Lot: 0.01
  Reason: H4/H1 + M15 area + M5 confirm

Last update: ...
Violations this session: 0
=================================================
```

---

## Data / log evaluasi (Phase A — IMPLEMENTED)

Tujuan log: **setiap siklus + setiap trade** bisa diaudit (bukan cuma PnL akhir).

### `agent_trades` (1 baris = 1 attempt / posisi)

| Field group | Isi |
|-------------|-----|
| Identitas | id, account_mode=`simulator`, symbol, side, lot, status=`OPEN\|CLOSED\|REJECTED` |
| Entry | entry_price, entry_ts_utc/wib, sl_price, sl_initial, risk_points |
| Exit | exit_price, exit_ts, exit_reason (`SL_HIT\|THESIS_FLATTEN\|…`), duration_sec |
| Hasil | result_points, **result_r**, result_usd, **mfe/mae** (points + R) |
| Konteks entry | action, setup_score, bias, H4/H1/M15/M5, zone, reasons/plan/score_parts JSON, **decision_full JSON**, memory JSON |
| Konteks exit | action/score/H4/H1/M15 + decision_full_exit JSON |
| Guardrail | reject_reason, violation_no_sl / add / grid |

### `agent_events` (timeline komprehensif)

Setiap cycle / aksi:

`DECISION` · `OPEN` · `HOLD` · `SL_HIT` · `EXIT` · `REJECT` (+ payload JSON penuh)

### `agent_equity`

Balance / equity / open_pnl / closed_pnl / dd_pct per cycle.

### Cara baca evaluasi

- UI: **Agent Desk**
- CLI: `python scripts\copilot_agent_report.py`
- Metrik: winrate, avg R, PF(R), max DD(R), MFE/MAE, exit_reasons, **violations harus 0**

Reuse Decision v3 + `snapshots`; **jangan** fork engine score.

---

## Urutan kerja Cursor

1. **Phase A:** Simulator + Agent Desk + comprehensive logs ✅ (2026-09-10)  
2. Forward-test sim beberapa sesi  
3. Baru Phase B: MT5 demo `order_send`  
4. Phase C: laporan 30 hari  

**Jangan coding Phase B sampai Phase A observable & review SPV.**

---

## Keputusan SPV (ringkas)

| Item | Verdict |
|------|---------|
| Bikin Execution Agent demo | **APPROVE** |
| Framing mesin uang / live | **REJECT** |
| Otak = Decision v3 | **LOCK** |
| Mulai dari Simulator | **LOCK** |
| No grid / martingale / no-SL | **LOCK** |

---

## Out of scope v1

EA MQL5 terpisah, multi-symbol, news filter, ML sizing, live account, “confidence % menang.”
