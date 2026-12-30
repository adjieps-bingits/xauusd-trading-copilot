# XAUUSD Time–Price Intelligence Engine & Trading Copilot — Comprehensive Engineering & Trading Update (Handover to SPV / Bro GPT)

**Tanggal Update:** 29 Desember 2026  
**Repository:** `adjieps-bingits/xauusd-trading-copilot`  
**Status Runtime Saat Ini:** React 19 + TypeScript + Vite + Express Live Proxy (`port 3000`), dilengkapi Phase 0 Architecture Audit (`Python FastAPI + React/Tailwind/shadcn`) yang siap masuk **Phase 1**.  
**Filosofi Inti Platform:** `Market -> Context -> Decision -> Human` *(Bukan bot auto-buy buta, bukan holy grail; bebas dari indikator retail terlarang seperti RSI, MACD, Stochastic, Bollinger Bands, serta bebas dari persentase winrate fiktif).*

---

## Ringkasan Eksekutif (Apa Saja yang Sudah Selesai)

1. **SPV Directive #1 — Zero-Friction Data Ingestion & IndexedDB Persistence:**
   - Upload Drag & Drop CSV/TSV/TXT (format export MT5 `<DATE>\t<TIME>\t<OPEN>...`, Dukascopy, maupun CSV standar), auto-detect timeframe (`M1`/`M5`/`M15`/`H1`/`H4`), auto-resample ke multi-timeframe, validasi minimal 25 bar H4, serta penyimpanan persisten di **IndexedDB** agar tidak hilang saat refresh.
   - **Trading Lab (No-Peek M5 Replay):** Cursor replay ketat tanpa bocor data masa depan (`futureBars` tersembunyi sampai tombol Reveal diklik), Jump-to-Datetime WIB (`O(log N)`), dan evaluasi head-to-head **Human vs Copilot**.
2. **SPV Directive #2 — Live Trading Command Center:**
   - **Live Data Proxy Server (`GET /api/live-xauusd`):** Prioritas 1 TwelveData API, Prioritas 2 Zero-Config Fallback ke Yahoo Finance (`XAUUSD=X` -> `GC=F`) dengan auto-resample `H1 -> H4` di server, plus **Auto-Live Polling (60 detik)** dan timestamp WIB.
   - **Multi-Strategy Selector (`web/engine/strategies.ts`):** `V3_SCALP` (Core TPIE Pencopet), `HARMONIC_SCALP` (XABCD Gartley/Bat/Butterfly/Crab + AB=CD pada M5/M15), `INTRADAY_SWING` (H4 + Fibonacci 38.2–61.8 + SNR), dan `CUSTOM` Strategy Builder.
   - **Open Position Tracker (`OpenPositionCard.tsx`):** Melacak posisi MT5/broker secara manual atau sync dari Paper Simulator, lengkap dengan floating poin/USD, jarak SL/TP, serta rekomendasi (`HOLD`, `AMANKAN SL KE BEP`, `TAKE PARTIAL`, `WASPADA REVERSAL`).
   - **In-App AI Partner — Bro GS (`POST /api/gemini`):** Multi-turn chat memakai `gemini-2.5-flash` yang otomatis membaca seluruh konteks live (harga, 4 strategi, Harmonic PRZ, Market Map, Open Position, Lifecycle, Trader Profile, Journal) + tombol **Copy Live Report (for Bro AG / SPV)**.
3. **Phase 0 Audit Lengkap — Migrasi Penuh ke Arsitektur Python FastAPI + React Trading OS:**
   - Audit menyeluruh terhadap seluruh repo Python (`src/xaucopilot/`, `src/strategies/personas/`, `src/tpie/`, `scripts/`, `tests/`, `experiments/`) dan menghasilkan 4 dokumen spesifikasi & roadmap Fase 1–7 di `docs/`.
   - Mengidentifikasi **11 risiko teknis nyata** (`R1`–`R11`) termasuk `src/tpie/models/` yang ter-ignore Git (`R1`) dan duplikasi otak TS vs Python (`R2`).
4. **Security & Production Hardening Terbaru:**
   - Seluruh panggilan Gemini API dipindahkan/dikunci 100% di sisi server (`process.env.GEMINI_API_KEY` via **Settings > Secrets**), menghapus field input Gemini Key di browser, memperbarui `/metadata.json` (`MAJOR_CAPABILITY_SERVER_SIDE_GEMINI_API`), serta menambahkan `favicon.ico`.

---

## Bagian 1 — Arsitektur Teknis & Inventaris File yang Dibangun

### 1.1 Stack Runtime Saat Ini
- **Backend Proxy (`server.js`):** Node.js + Express (`port 3000`), melayani:
  - `GET /api/health` — Cek status server serta ketersediaan server env `GEMINI_API_KEY` & `TWELVEDATA_API_KEY`.
  - `GET /api/live-xauusd?tf=M5,M15,H1,H4` — Fetch live OHLCV XAUUSD (Prioritas 1 TwelveData via server env / header `x-twelvedata-key`; Prioritas 2 Yahoo Finance `XAUUSD=X` lalu fallback `GC=F`, dengan `resampleBarsServer(h1, 14400)` untuk `H4`).
  - `POST /api/gemini` — Menjalankan `@google/genai` (`gemini-2.5-flash`) di server memakai `process.env.GEMINI_API_KEY` dengan `User-Agent: aistudio-build`. Mendukung multi-turn `messages` dan `systemInstruction` dinamis.
  - Vite dev middleware pada mode development, dan static `dist/` fallback pada production (`NODE_ENV=production`).
- **Frontend SPA (`web/`):** React 19 + TypeScript + Vite 6 + `lightweight-charts` (`^4.2.3`) + `lucide-react` (`^0.475.0`).
- **Persistency Layer (Browser):**
  - **IndexedDB (`web/services/barStore.ts`):** Database `xaucopilot_db_v1`, object store `datasets`, key `active_dataset` untuk menyimpan dataset CSV/TSV besar + hasil resample `M5/M15/H1/H4` agar tahan refresh.
  - **`localStorage` (`web/services/storage.ts`):** Menyimpan `settings` (`dataSource`, `twelveDataKey`, `twelveDataSymbol`, `balance`, `sessionPnlPct`, `bigWinFlag`, `selectedStrategy`, `autoPollEnabled`), `profile`, `lifecycle`, `trades` (Paper Sim), `journal`, `labCases`, `customStrategy`, dan `openPosition` — lengkap dengan fitur **Export/Import Backup JSON**.

### 1.2 Peta Modul Aplikasi (`web/`)
| File | Peran & Tanggung Jawab |
|---|---|
| `web/App.tsx` | Orchestrator state global, startup auto-restore IndexedDB atau auto-fetch `/api/live-xauusd`, Auto-Live Polling 60s, auto-check SL & Exit Engine v2 untuk Paper Sim, serta manajemen 5 tab utama (`Kartu Aksi Live`, `Daily Market Map`, `Trading Lab`, `Memory & Journal`, `Bro GS (Gemini AI)`). |
| `web/engine/tpie.ts` | Porting TS dari TPIE Phase 2–3: `evaluateH4`, `evaluateH1`, `evaluateM15`, `evaluateBehavior` (Jan-29 patch), `decideState`. |
| `web/engine/decisionV3.ts` | Single Brain TS (`computeDecision`): scoring `0–100`, M5 trigger (`rejection`/`reclaim`), zona pullback/invalidasi M15, dan action (`BUY_PLAN`, `SELL_PLAN`, `WAIT`, `NO_TRADE`, `HOLD`). |
| `web/engine/analyst.ts` | Market Analyst Map (`buildMarketMap`): Character (`TRENDING_BULL/BEAR`, `RANGE`, `REVERSAL_RISK`), ATR(14) percentile regime, Aggression `1–5`, Fibonacci impulse `38.2–61.8`, dan kluster SNR `M15+H1`. |
| `web/engine/exitEngine.ts` | Exit Engine v2: `1 poin = $0.01`, Survival `< $500` -> `TP_SCALP +150 poin ($1.50)` close 100%; Attack (`>= $500` + tren kuat agresi `>= 4`) -> `TP_PARTIAL +150 poin` close 50% + runner. |
| `web/engine/lifecycle.ts` | Lifecycle Gate: `DAILY_OPEN_CAP = 6`, cooldown (`45m` normal, `15m` strong trend, `15m` after SL), dan Zone Lock / Opportunity ID (`±$0.50` buffer). |
| `web/engine/strategies.ts` | Multi-Strategy Engine (`V3_SCALP`, `HARMONIC_SCALP`, `INTRADAY_SWING`, `CUSTOM`), Harmonic XABCD/AB=CD scanner, `analyzeOpenPosition`, dan `buildLiveReportMarkdown`. |
| `web/engine/dataFeed.ts` | Parser & validator OHLCV multi-format (CSV/MT5 TSV/semicolon/BOM), dedupe/sort, auto-detect TF, resample, sample generator (`2400` bar M5), dan client caller `/api/live-xauusd`. |
| `web/engine/labUtils.ts` | Helper Trading Lab: `computeLabBounds`, `sliceLabWindow` (strict no-peek), binary search `findNearestBarIndexForWib`, dan `stepCursorBySeconds`. |
| `web/components/ActionCardTab.tsx` | Live Command Center: Strategy Selector 4 tab, Hero Action Card + Score Breakdown, Harmonic Scanner box, Custom Strategy Builder, Lightweight CandleChart + overlay lines, Open Position Tracker, Lifecycle & Paper Simulator, dan sidebar Bro GS Live Assistant. |
| `web/components/CandleChart.tsx` | TradingView Lightweight Charts dengan switch TF (`M5/M15/H1/H4`) dan dynamic `PriceLine` (Entry Zone, SL, TP1/TP2, PRZ, Open Position, Paper Trade). |
| `web/components/DataManagerModal.tsx` | Modal Drag & Drop upload CSV/TSV + laporan validasi + kontrol IndexedDB. |
| `web/components/TradingLabTab.tsx` | Workspace No-Peek M5 Replay (`Adjie vs Copilot`), step `-1d/-1h/-1bar/+1bar/+1h/+1d`, jump datetime WIB, Lock Plan -> Reveal +24 bar, SL-first outcome scorer. |
| `web/components/MarketMapTab.tsx` | Tampilan Daily Market Map (Character, Plan Mix, Fibonacci Area, Support/Resistance levels). |
| `web/components/MemoryJournalTab.tsx` | Pengaturan `balance`, `sessionPnlPct`, `bigWinFlag`, profile weaknesses, form Journal disiplin, statistik pelanggaran (`Violate ADD`, `Violate SL`, `Boredom/FOMO`), dan Export/Import JSON. |
| `web/components/OpenPositionCard.tsx` | Form tracking posisi live/MT5, tombol `Isi Harga Live`, tombol `Sync dari Paper`, dan panel rekomendasi posisi real-time. |
| `web/components/LiveChatbotPanel.tsx` & `BroGsTab.tsx` | Panel chat multi-turn Bro GS, 4 Quick Prompts, tombol `Copy Live Report (for Bro AG)`, serta ringkasan live context. |

---

## Bagian 2 — Cara Kerja Trading System (Logika, Parameter, dan Aturan Main)

### 2.1 Core Decision Engine v3 (`computeDecision`)
Seluruh evaluasi inti mengikuti alur top-down multi-timeframe **H4 -> H1 -> M15 -> M5** tanpa indikator oscillator:

1. **H4 Thesis — Penentu Arah Utama (Bobot maksimal `25/25`):**
   - Menghitung `EMA20` pada bar `H4` (minimal butuh **25 bar H4**; jika kurang -> `UNCLEAR` -> `NO_TRADE`).
   - `H4 close > EMA20` -> **`BULL`** | `H4 close < EMA20` -> **`BEAR`** | Sama -> `UNCLEAR`.
   - Jika bar terakhir menyilang `EMA20` dibanding bar sebelumnya, `flipHint = true` (memicu sinyal `EXIT` pada state machine bila sedang memegang posisi).

2. **H1 Early Warning — Filter Konflik Momentum (Bobot maksimal `20/20`):**
   - Menghitung rata-rata range 14 bar H1 (`ATR14`) dan `signed_sum3` = jumlah `(close - open) / ATR` pada 3 bar H1 terakhir.
   - **Fighting (`CAUTION`, 0 pts, penalti `-8`):** Jika `H4 = BULL` tetapi `signed_sum3 < -0.5`, atau `H4 = BEAR` tetapi `signed_sum3 > +0.5`. Sistem otomatis **memblokir ADD baru (`blocksAdd = true`)**.
   - **Agree (`OK`, 20 pts):** `signed_sum3` searah atau candle H1 terakhir searah H4.
   - **Mixed (`SOFT`, 10 pts):** Transisi/ragu-ragu; tidak aggressive ADD.

3. **M15 Location & Anti-FOMO Guard (Bobot M15 `20/20` + Structure `10/10`):**
   - Menganalisis window **20 bar M15 terakhir**: `loc = (close - low20) / (high20 - low20)` (`0.0` di dasar, `1.0` di puncak).
   - Deteksi candle ekstrem (`big = rangeBar > 1.8 * medianRange20`).
   - **Untuk `BULL`:**
     - `PULLBACK_AREA` (20 pts): Ada bar bearish pada bar ke `-2`, `-3`, atau `-4` **dan** `loc < 0.65`.
     - `CHASE` (0 pts, penalti `-10`): `big == true` **dan** `loc > 0.85` -> Dilarang FOMO.
   - **Untuk `BEAR`:**
     - `PULLBACK_AREA` (20 pts): Ada bar bullish pada bar ke `-2`, `-3`, atau `-4` **dan** `loc > 0.35`.
     - `CHASE` (0 pts, penalti `-10`): `big == true` **dan** `loc < 0.15` -> Dilarang FOMO.
   - `MID_RANGE`: `0.35 <= loc <= 0.65` (8 pts). Selain itu -> `EXTENDED`.
   - **Zona Entry & Invalidasi (dari 20 bar M15):**
     - `BUY`: Zona `[lo, lo + 0.25 * span]`, Invalidasi/SL `lo - 0.15 * span`.
     - `SELL`: Zona `[hi - 0.25 * span, hi]`, Invalidasi/SL `hi + 0.15 * span`.

4. **M5 Execution Trigger (Bobot maksimal `20/20`):**
   - Memeriksa 2 bar M5 terakhir:
     - **BUY Trigger OK:** Candle close bullish (`close > open`) dengan lower wick `>= 35%` dari range (**Rejection**), **ATAU** `close > prev.high` dengan body bullish (**Reclaim**).
     - **SELL Trigger OK:** Candle close bearish (`close < open`) dengan upper wick `>= 35%` dari range (**Rejection**), **ATAU** `close < prev.low` dengan body bearish (**Reclaim**).
   - Jika belum trigger tetapi harga berada di `35%` area ekstrem 20 bar M5 (`locNearLow` / `locNearHigh`), mendapat skor parsial `10/20`.

5. **Behavioral Guard (Jan-29 Overconfidence Patch):**
   - Jika `sessionPnlPct >= 50%` **atau** `bigWinFlag == true`, sistem memaksa mode **`PROTECT -> WAIT`** (atau `HOLD` jika ada posisi) dan memblokir entry/add baru untuk mencegah overconfidence pasca kemenangan besar.

6. **Kualifikasi Action Final (`BUY_PLAN` / `SELL_PLAN`):**
   - Hanya muncul apabila **SEMUA** terpenuhi: `H4` jelas (`BULL`/`BEAR`) + `H1` tidak fighting + `M15 == PULLBACK_AREA` (tidak chase) + `M5 trigger OK` + **`Setup Score >= 70/100`** + tidak terkena `forceProtectWait`.
   - Catatan penting: *Setup Score bukanlah persentase winrate.*

---

### 2.2 Multi-Strategy Engine (`Live Command Center`)
Pengguna dapat berpindah antar **4 strategi** di Mode Live tanpa mengubah core `computeDecision()`:

| Strategi | Timeframe & Logika | Aturan Entry / Validasi | SL & Target TP |
|---|---|---|---|
| **1. `V3_SCALP` (Default)** | Core TPIE `H4 -> H1 -> M15 -> M5` | `BUY_PLAN` / `SELL_PLAN` dari `computeDecision()` (`Score >= 70`) | SL: Invalidasi M15<br>TP: **+150 poin (`$1.50`)** Exit Engine v2 |
| **2. `HARMONIC_SCALP`** | Scan pivot alternating (`lr=3`, fallback `lr=2`) pada 180 bar **M15 & M5** untuk pola **XABCD (Gartley, Bat, Butterfly, Crab)** & **AB=CD** (titik D selesai dalam `<= 14` bar / `<= 12` bar untuk AB=CD) | Harga dekat **PRZ (`±$1.50`)**, `confluenceScore >= 70`, dan searah `H4` (atau `H4 == UNCLEAR`).<br>Toleransi rasio:<br>- **Gartley:** `B/XA 0.55–0.69`, `D/XA 0.73–0.84`, `D/BC 1.13–1.72` (D di dalam X)<br>- **Bat:** `B/XA 0.36–0.55`, `D/XA 0.84–0.94`, `D/BC 1.55–2.70` (D di dalam X)<br>- **Butterfly:** `B/XA 0.71–0.85`, `D/XA 1.20–1.36`, `D/BC 1.55–2.70` (D tembus X)<br>- **Crab:** `B/XA 0.36–0.65`, `D/XA 1.52–1.72`, `D/BC 2.15–3.70` (D tembus X)<br>- **AB=CD:** `C/AB 0.55–0.82`, `D/BC 1.15–1.72`, `CD/AB 0.86–1.16` | SL: Proyeksi luar titik X (`1.05x–1.80x XA` / `0.25x AB`)<br>TP1: `0.382 AD` (min `$1.50`)<br>TP2: `0.618 AD` (min `$2.50`) |
| **3. `INTRADAY_SWING`** | Wajib `H4 != UNCLEAR`, gabungkan `H1 agree`, **Fibonacci 38.2–61.8** H1/M15, **SNR terdekat (`±$3.00`)**, dan M15 location | Tidak `H1 fighting`, tidak `M15 chase`, minimal ada 1 konfluensi (`inFib` / `nearSnr` / `PULLBACK_AREA`), dan `Score >= 70` | SL: Swing High/Low H1/Fib (`±0.50` buffer)<br>TP: **300–600 poin (`$3.00–$6.00`)** ke SNR terdekat |
| **4. `CUSTOM`** | Builder interaktif tersimpan otomatis: pilih Trigger TF (`M5`/`M15`/`H1`), Mode (`SCALP`/`INTRADAY`), toggle `requireH4Align`, toggle `useHarmonic` | Rejection (`wick >= 30%`) / Reclaim candle pada Trigger TF + filter H4/Harmonic opsional + tidak `M15 chase` + `Score >= 70` | SL: kustom `50–2000 poin`<br>TP: kustom `50–2000 poin` |

---

### 2.3 Daily Market Map (`analyst.ts`)
- **Market Character & Aggression (`1–5`):**
  - `TRENDING_BULL` / `TRENDING_BEAR`: H4 jelas dan H1 tidak fighting (agresi naik ke `4` bila `ATR14` percentile `>= 75%` = `HIGH` dan lokasi bukan chase).
  - `RANGE`: H4 `UNCLEAR` (`agresi 2`, fokus SNR bolak-balik).
  - `REVERSAL_RISK`: H1 fighting (`agresi 2`, atau `agresi 1` jika disertai `M15 chase`).
- **Fibonacci Area (`38.2% – 61.8%`):** Dihitung dari impulse 40 bar H1 (fallback 60 bar M15). Ditandai eksplisit sebagai **AREA pantauan**, bukan jaminan bounce.
- **SNR Clustering:** Menggabungkan swing pivot M15 (`2,2`) dan H1 (`3,3`) dengan toleransi kluster `max(0.5, ATR14 * 0.25)` dan skor kekuatan `1–10` berbasis jumlah sentuhan + kedekatan harga saat ini.

---

### 2.4 Exit Engine v2, Lifecycle Gate & Open Position Tracker
1. **Exit Engine v2 (`exitEngine.ts`):**
   - `1 poin = $0.01` pada harga XAUUSD (`100 poin = $1.00`).
   - **Fase `SURVIVAL` (`balance < $500`, default `$300`):** Mode **`SCALP (pencopet)`** -> target `TP_SCALP = +150 poin ($1.50)`, langsung close **100%**.
   - **Fase `CUSHION` (`balance >= $500`):** Tetap `SCALP` kecuali `aggression >= 4` dan market `TRENDING_BULL`/`TRENDING_BEAR`, maka aktif mode **`ATTACK`**: pada `+150 poin` (`TP_PARTIAL`), close **50%** dan sisanya dibiarkan runner.
2. **Lifecycle Gate (`lifecycle.ts`):**
   - **Daily Cap:** Maksimal **6 open per hari** (berbasis tanggal WIB).
   - **Cooldown Timer:** `45 menit` setelah close normal; `15 menit` jika kondisi Strong Trend; `15 menit` setelah kena SL.
   - **Zone Consumption Lock:** Menggunakan `opportunityId` (`YYYY-MM-DD|SIDE|lo-hi` dibulatkan ke `0.50`) — melarang re-entry di zona TP yang sama sebelum harga keluar sejauh `±$0.50`.
3. **Open Position Tracker (`analyzeOpenPosition`):**
   - Menghitung floating poin, floating USD (`floatingPoints * lots`), serta jarak ke SL dan TP.
   - Urutan prioritas rekomendasi real-time:
     1. **`TAKE PARTIAL`** jika floating sudah `>= +150 poin`.
     2. **`WASPADA REVERSAL`** jika terdeteksi `H1 fighting`, posisi berlawanan dengan `H4 thesis`, `Market Character == REVERSAL_RISK`, atau muncul pola Harmonic berlawanan arah.
     3. **`AMANKAN SL KE BEP`** jika floating `>= +80 poin` dan SL masih di belakang harga entry.
     4. **`HOLD`** jika struktur H4 & H1 masih selaras.

---

### 2.5 Trading Lab — Protokol No-Peek Replay
- **Window Aman:** Slider dibatasi pada `[minIdx, maxIdx]` di mana `maxIdx = totalBars - 24 - 1`, sehingga selalu menyisakan minimal `24 bar` masa depan tertutup.
- **Alur Kerja (`Lock-First`):**
  1. Scrub bar / Step (`±1 Bar`, `±1 Jam`, `±1 Hari`) / Lompat tanggal-jam WIB.
  2. Trader wajib mengisi prediksi (`BUY`/`SELL`/`WAIT`), `Confidence 1–5`, dan alasan sebelum bisa melihat hasil.
  3. Klik **Lock Plan & Run Copilot**: baru saat ini `buildFramesFromM5(asOfM5)` dan `computeDecision()` dihitung tepat di bar kursor (menjaga scrubbing tetap instan meski data 10.000+ bar).
  4. Klik **Reveal 24 Bar ke Depan**: membuka 24 bar masa depan dan menilai outcome **SL-first** (`LOSS` lebih dulu diperiksa jika SL & TP tersentuh di bar yang sama, lalu `WIN` pada +150 poin, atau `TIMEOUT` pada bar ke-24).

---

## Bagian 3 — Audit Phase 0 & Roadmap Migrasi Penuh (Python FastAPI + React Trading OS)

Selain prototype SPA yang sudah berjalan, tim telah menyelesaikan **Phase 0 Audit lengkap** terhadap seluruh repositori Python asli (`src/xaucopilot/`, `src/strategies/personas/`, `src/tpie/`, `scripts/`, `experiments/`). Hasilnya terdokumentasi di:
- `docs/REACT_PLATFORM_ARCHITECTURE.md`
- `docs/REACT_FEATURE_INVENTORY.md`
- `docs/REACT_API_CONTRACT.md`
- `docs/REACT_MIGRATION_ROADMAP.md`

### 3.1 Temuan Risiko Kritis dari Audit Repo Nyata (`R1`–`R11`)
| Kode | Severity | Temuan Terverifikasi di Repo | Rencana Mitigasi |
|---|---|---|---|
| **R1** | **CRITICAL** | `src/tpie/models/` hilang dari Git karena `.gitignore` baris 15 menulis `models/` tanpa anchor | Ubah ke `/models/` dan restore `src/tpie/models/` dari mesin lokal (memblokir `tpie.research`, `backtest`, dan 13 script) |
| **R2** | **CRITICAL** | Duplikasi logic antara TS (`web/engine/*.ts`) vs Python (`src/xaucopilot/decision/engine_v3.py`) serta strategi tambahan (`HARMONIC_SCALP`, `INTRADAY_SWING`, `CUSTOM`) yang belum melalui hipotesis tervalidasi Python | Pada Fase 1–3, jadikan FastAPI Python `compute_decision()` satu-satunya otoritas keputusan (Single Brain Rule) dan putuskan nasib strategi tambahan bersama SPV |
| **R3** | **HIGH** | Latent `NameError` di `src/strategies/personas/capital_sim.py:215` (`uncertainty_buffer` undefined) & broken import di `tests/test_phase1_5_and_phase2.py:17` dan `scripts/run_phase1_tests.py` | Perbaiki sebelum membangun Persona Lab UI di Phase 5 (atas approval SPV) |
| **R4** | **HIGH** | `lab/sim_stats.py` belum memotong spread, sedangkan `agent/costs.py` memakai `DEFAULT_SPREAD_USD = 0.25` | Selaraskan cost model di Lab Monitor + tampilkan disclaimer spread |
| **R5** | **HIGH** | `MetaTrader5` IPC khusus Windows vs container Linux/Cloud Run | Pisahkan worker MT5 collector (`MT5_AVAILABLE` guard) agar FastAPI berjalan di Windows VPS maupun Cloud viewer |
| **R6** | **HIGH** | SQLite `lab/store.py` & `db/repo.py` belum memakai WAL mode + `busy_timeout`, plus runtime `ALTER TABLE` di `journal/store.py` | Aktifkan `PRAGMA journal_mode=WAL`, `busy_timeout=10000`, `timeout=30.0`, dan startup schema migration |
| **R7–R11** | **MEDIUM–HIGH** | `data/` kosong di Git (`.gitkeep`), risiko heartbeat collector mati (`>90s`), unscoped `get_open_trade()` di `agent/simulator.py`, selisih native vs resampled H4, dan Python deps container belum terinstall | Graceful empty-state API (`tape_available: false`), staleness banner, filter `account_mode`, dan packaging Docker/venv |

### 3.2 Ringkasan Fase 1–7 (Estimasi ~18–25 Hari Engineering)
- **Phase 1 (3–4 hari):** FastAPI Backend (`src/xaucopilot/api/`), Bearer/Cookie Auth, SQLite WAL hardening, fix bug terverifikasi (`R3`), dan pytest parity & DEMO-only guard (`trade_mode == 2` hard block).
- **Phase 2 (2–3 hari):** React + Tailwind + shadcn/ui + React Router + TanStack Query App Shell & Reusable Charts (`TradingCandleChart`, `ReplayCandleChart`, `EquityCurveChart`).
- **Phase 3 (2–3 hari):** Live Intelligence Views (`CommandCenterPage`, `DailyMapPage`, `LiveFeedPage`) berbasis Python FastAPI 100%.
- **Phase 4 (3–4 hari):** Execution Agent Desk, Exit v2 progress, Radar, Trader Memory, Journal, dan Collector Heartbeat alert.
- **Phase 5 (4–5 hari):** Complete Trading Lab (`Adjie vs Copilot`, `Adjie with Copilot`), Lab Monitor, dan Persona Lab (`Adjie` vs `Franz` Handgun/Sniper + Capital Sim + Monte Carlo) via background job polling.
- **Phase 6 (2–3 hari):** Research Center (`experiments/index.csv` 75 run explorer + `PRE-HARDEN` badge, Findings Ledger H1–H13/MRIE NULL, TPIE Pipeline status).
- **Phase 7 (2–3 hari):** Backup/Sync Center (`copilot.db` + `lab.db` + `journal.jsonl`), Data Health, Deployment packaging, dan **15 Mandatory Acceptance Tests** via Pytest + Playwright sebelum cutover penuh.

---

## Bagian 4 — Status Verifikasi & Kualitas Terbaru

Seluruh perubahan terbaru pada workspace saat ini telah diverifikasi:
- **Unit Tests (`tsx --test`):** **14/14 Passed**:
  - `web/engine/dataFeed.test.ts` (5/5 pass — MT5 TSV parsing, auto-detect M1/M5/M15, H4 < 25 warning, dedupe/sort, Single Brain parity).
  - `web/engine/labUtils.test.ts` (4/4 pass — bounds, WIB jump binary search, step delta, strict no-peek slice).
  - `web/engine/strategies.test.ts` (5/5 pass — Bullish Gartley, Bearish Bat, evaluasi 4 strategi + markdown report, Open Position recommendations, Yahoo parser & H1->H4 resampler).
- **TypeScript Check & Production Build:**
  - `npm run lint` (`tsc --noEmit`) — **Passed**.
  - `npm run build` (`tsc && vite build`) — **Passed**.
- **Browser E2E Check (`playwright-cli` pada `http://localhost:3000`):**
  - First paint desktop `1440x900` bersih tanpa console error, live feed Yahoo (`GC=F`) aktif, chart TradingView & panel Bro GS ter-render utuh.
  - Settings drawer terverifikasi tanpa input Gemini API key; permintaan ke `POST /api/gemini` berjalan murni di server menggunakan `process.env.GEMINI_API_KEY`.

---

## Bagian 5 — Poin Keputusan untuk SPV (Bro GPT)

Untuk melangkah ke **Phase 1**, mohon arahan dan approval SPV atas 4 poin berikut:
1. **Deployment Topology:** Pilih **Topology A** (Co-located Windows VPS: MT5 + Collector + FastAPI + React di 1 mesin Windows) atau **Topology B** (Split Cloud Viewer + sync DB dari VPS Windows).
2. **Kebijakan Single Brain vs Multi-Strategy Prototype:** Apakah pada migrasi FastAPI nanti `HARMONIC_SCALP`, `INTRADAY_SWING`, `CUSTOM`, serta fallback Yahoo/TwelveData dihapus total demi strict **Single Brain Python (`compute_decision`)**, atau dipisahkan sebagai *Experimental Research Tools* non-execution?
3. **Approval Perbaikan Prasyarat Repo Python:** Izin untuk mengeksekusi perbaikan bug yang terdeteksi di audit (`R1` `.gitignore` + restore `src/tpie/models/`, `R3` `capital_sim.py:215` & broken test imports, dan `R4` spread cost alignment di `lab/sim_stats.py`).
4. **Aset Lokal (`data/` & `src/tpie/models/`):** Konfirmasi ketersediaan file Parquet `data/lab/xauusd_*.parquet` dan folder `src/tpie/models/` dari workstation lokal agar Phase 5–6 bisa langsung diuji pada data historis nyata.
