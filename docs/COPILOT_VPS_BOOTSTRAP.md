# Navacloud — setup Copilot dari NOL (Windows console)

Repo private: https://github.com/adjieps99/xauusd-trading-copilot  

Tujuan Phase 0.5–1: **MT5 hidup → validasi feed → isi SQLite `bars`**.  
Belum ada dashboard / signal / RSI.

---

## STEP 0 — Buka Exness MT5 dulu

1. Install / buka **MetaTrader 5** (Exness) di Navacloud.  
2. Login akun trading.  
3. Pastikan symbol gold ada di Market Watch (`XAUUSD` / `XAUUSDm` / `GOLD`).  
4. Biarkan MT5 **tetap terbuka** selama Python jalan.

Kalau MT5 ditutup, collector akan error IPC.

---

## STEP 1 — Install tools (sekali saja)

Di **CMD** atau PowerShell Navacloud:

### 1a. Git

Kalau `git --version` gagal → install Git for Windows:  
https://git-scm.com/download/win  
Centang “Git from the command line”.

### 1b. Miniconda / Anaconda (Python)

Kalau belum ada:

https://docs.conda.io/en/latest/miniconda.html  

Install, lalu **buka “Anaconda Prompt”** / CMD baru.

---

## STEP 2 — Clone repo (private)

Pilih **satu** cara.

### Cara A — browser login (paling aman)

```bat
cd %USERPROFILE%\Desktop
git clone https://github.com/adjieps99/xauusd-trading-copilot.git
cd xauusd-trading-copilot
```

Kalau minta login: pakai akun **adjieps99** (browser / Git Credential Manager).

### Cara B — Personal Access Token (kalau clone 404)

Jangan commit token. Classic token scope `repo`:

```bat
cd %USERPROFILE%\Desktop
git clone https://adjieps99:ISI_TOKEN_DISINI@github.com/adjieps99/xauusd-trading-copilot.git
cd xauusd-trading-copilot
git remote set-url origin https://github.com/adjieps99/xauusd-trading-copilot.git
```

---

## STEP 3 — Buat environment Python

```bat
cd %USERPROFILE%\Desktop\xauusd-trading-copilot
conda create -y -n xauusd python=3.11
conda activate xauusd
python -m pip install -U pip
pip install -r requirements.txt
pip install MetaTrader5
```

Cek:

```bat
python -c "import MetaTrader5 as m; print('MT5 package OK', m.__version__)"
```

---

## STEP 4 — Phase 0.5 validasi feed

MT5 harus sudah **buka + login**.

```bat
cd %USERPROFILE%\Desktop\xauusd-trading-copilot
conda activate xauusd
set PYTHONPATH=src
python scripts\copilot_validate_feed.py
```

Sukses kalau:

- CMD print `"verdict": "VALID"`
- File `docs\DATA_VALIDATION_REPORT.md` terisi symbol + sample OHLC

Kalau error **IPC / MT5 not found**:

```bat
python scripts\copilot_validate_feed.py --mt5-path "C:\Program Files\MetaTrader 5\terminal64.exe"
```

(Sesuaikan path Exness MT5 lo — cari `terminal64.exe`.)

---

## STEP 5 — Phase 1 collector (sekali)

```bat
conda activate xauusd
set PYTHONPATH=src
python scripts\copilot_collect.py --once
```

Harus muncul block `COPILOT COLLECTOR` dengan M5/M15/H1/H4 + `last=... c=...`

DB: `data\copilot\copilot.db`

---

## STEP 6 — Collector jalan terus (opsional)

```bat
conda activate xauusd
set PYTHONPATH=src
python scripts\copilot_collect.py
```

Poll tiap ~30 detik. Stop: `Ctrl+C`.

Atau pakai helper:

```bat
scripts\copilot_run_collect.cmd
```

---

## Checklist “sudah jalan”

| Cek | OK? |
|-----|-----|
| MT5 terbuka + login | |
| `verdict: VALID` | |
| `copilot_collect.py --once` tanpa error | |
| Ada `data\copilot\copilot.db` | |

Kalau 4 itu OK → lanjut Phase 2 di bawah.

---

## PHASE 2 — TPIE Brain + Market Radar

Di Navacloud (setelah Phase 1 OK):

```bat
cd %USERPROFILE%\Desktop\xauusd-trading-copilot
git pull
conda activate xauusd
set PYTHONPATH=src
pip install streamlit
python scripts\copilot_snapshot.py
python scripts\copilot_dashboard.py
```

Atau: `scripts\copilot_run_radar.cmd`

Buka browser: `http://127.0.0.1:8501` (atau `http://IP_VPS:8501`)

Radar menampilkan: H4 thesis · H1 warning · M15 location · STATE · ADD blocked atau tidak.  
**Bukan** auto BUY. Behavior: isi Session PnL % / Big win flag di UI.

---

## PHASE 3 — Trader Memory + Journal

```bat
cd %USERPROFILE%\Desktop\xauusd-trading-copilot
git pull
conda activate xauusd
set PYTHONPATH=src
python scripts\copilot_dashboard.py
```

Sidebar pages: **Radar** | **Trader Memory** | **Journal**

### Public access (HP / luar VPS)

Lihat `docs/COPILOT_PUBLIC_ACCESS.md` — port **8501** + password.

```bat
set COPILOT_UI_PASSWORD=password-kuat-lo
netsh advfirewall firewall add rule name="XAUUSD Copilot 8501" dir=in action=allow protocol=TCP localport=8501
python scripts\copilot_dashboard.py
```

Buka: `http://IP_PUBLIC_VPS:8501`

### Realtime BUY/SELL/WAIT (v3)

**2 jendela CMD di VPS:**

```bat
REM Jendela A — jantung realtime (verbose trading desk tiap 60s)
conda activate xauusd
set PYTHONPATH=src
python scripts\copilot_live_loop.py --interval 60

REM Jendela B — UI (tanpa password OK)
set PYTHONPATH=src
python scripts\copilot_dashboard.py
```

Di UI:
- **Kartu Aksi Live** — baca keputusan terakhir dari live loop (auto-refresh ~8s)
- **Live Feed** — history timestamp / harga / ACTION

CMD A harus cetak block `COPILOT LIVE UPDATE` + heartbeat `COPILOT ALIVE` tiap interval.
Kalau timestamp diam → MT5 / loop bermasalah (bukan UI).

Live loop juga menjalankan **Execution Agent** (default **SIMULATOR**):
- paper BUY/SELL dari `BUY_PLAN`/`SELL_PLAN` + SL wajib
- journal lengkap: bid/ask/spread/cost/**net R**/post-category A–E + snapshot chart
- UI: **Agent Desk** · export: `python scripts\copilot_agent_export.py`
- Matikan agent: `--no-agent`

**DEMO auto-trade (Exness DEMO only):**
```bat
python scripts\copilot_live_loop.py --interval 60 --demo --lot 0.01
```
- Akun **LIVE ditolak keras**
- No martingale / grid / ADD / fixed TP 2R
- Evaluasi minimal **30 hari atau ~100 trade** (jangan jubir dari +$5 hari pertama)

Spec decision: `docs/XAUUSD_COPILOT_DECISION_ENGINE_v3_SPEC.md`  
Spec agent: `docs/XAUUSD_COPILOT_EXECUTION_AGENT_v1_SPEC.md`  
Spec analyst: `docs/XAUUSD_MARKET_ANALYST_v1_SPEC.md`  
Spec exit: `docs/XAUUSD_EXIT_ENGINE_v2_SPEC.md`

### Exit Engine v2 (TP pencopet = core)

Sesuai cerita Januari: pencopet dulu → cushion → attack.

| Phase | Kapan TP |
|-------|----------|
| SURVIVAL (&lt;$500) | **+150 poin** (= harga +1.50) → close 100% (`TP_SCALP`) |
| CUSHION | sama scalp default |
| ATTACK (cushion + aggr≥4 + trend) | 50% @ +150, sisa runner |

1 poin = `0.01` harga XAUUSD. Log HOLD tampil `+X/150 poin`.

### Market Analyst (V2 layer — di atas V1)

Live loop mencetak **DAILY / LIVE MAP** tiap cycle:
- Market Character (TREND / RANGE / REVERSAL_RISK)
- Aggression 1–5
- Fibonacci area + SNR map
- Astro = context only (bukan trigger)

UI: halaman **Daily Map**  
**Tidak** longgarkan auto-entry V1 di fase ini — map untuk rencana human + bandingkan 2–4 minggu.

Design Signal Lab indikator: `docs/XAUUSD_COPILOT_DECISION_ENGINE_v2_DESIGN.md`

---

## Jangan dulu

- RSI / MACD soup / Phase 4 Signal Lab sampai Memory dipakai  
- Auto buy/sell live (demo OK)  
- No-TP ekstrem di Survival (pakai Exit Engine v2)

---

## Troubleshooting singkat

| Gejala | Perbaikan |
|--------|-----------|
| `Repository not found` saat clone | Login GitHub `adjieps99` / pakai token `repo` |
| `IPC initialize failed` | Buka MT5 x64; coba `--mt5-path` |
| `No module named MetaTrader5` | `conda activate xauusd` lalu `pip install MetaTrader5` |
| Symbol not found | Tambah XAUUSD ke Market Watch |
| `PYTHONPATH` | Harus `set PYTHONPATH=src` tiap CMD baru |
