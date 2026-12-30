# REACT PLATFORM ARCHITECTURE — XAUUSD Time–Price Intelligence Platform

**Phase:** 0 — Repository Audit & Architecture Proposal  
**Status:** PROPOSAL FOR SUPERVISOR APPROVAL (No React/FastAPI implementation started)  
**Source of Truth:** Actual repository inspection (`src/xaucopilot/`, `src/strategies/personas/`, `src/tpie/`, `scripts/`, `tests/`, `web/`, `server.js`)

---

## 1. Executive Summary & Architectural Mandate

This document defines the target architecture to migrate the **XAUUSD Time–Price Intelligence Engine & Trading Copilot** from dual Streamlit applications (`streamlit_app.py`, `lab_app.py`) and an interim Node/TypeScript prototype (`server.js` + `web/`) into a unified, production-grade **Trading Operating System**:

- **Live Intelligence Environment:** Real-time MT5 market collection, Python Decision Engine v3 (`compute_decision`), Analyst Market Map, Trader Memory, Lifecycle Gate, Execution Agent (Simulator / MT5 DEMO only), Trade Journal, and Performance Monitoring.
- **Research Intelligence Environment:** Strict causal Historical Trading Lab (`Adjie vs Copilot`, `Adjie with Copilot`), Full-Tape Monitor, Persona Lab (`AdjieCopilotPersona` vs `FranzPersona` + Capital Simulator + Monte Carlo), TPIE Research Pipeline, Experiment Registry, and Research Findings.

### Non-Negotiable Architecture Rules
1. **Single Brain Rule:** `src/xaucopilot/decision/engine_v3.py:compute_decision()` is the **sole** canonical decision engine. All JavaScript/TypeScript re-implementations (`web/engine/decisionV3.ts`, `tpie.ts`, `analyst.ts`, `exitEngine.ts`, `lifecycle.ts`) and unvalidated strategy engines (`web/engine/strategies.ts`) must be retired from decision authority and replaced by FastAPI responses backed directly by Python.
2. **Preserve Trading Safeguards:** All existing thresholds (score $\ge 70$, cooldowns 45m/15m, daily cap 6, zone overlap buffer `0.50`, `SURVIVAL < $500` +150-point scalp TP, mandatory SL, and `assert_demo_account()` blocking `trade_mode == 2` REAL accounts) remain unchanged in Python.
3. **Database Isolation:** Live operational state (`data/copilot/copilot.db`) and historical research/replay state (`data/lab/lab.db`) remain physically separate SQLite files.
4. **No Future Leak:** Trading Lab never exposes bars `> cursor_ts` or `future_m5` before explicit human lock & reveal.

---

## 2. Target System Architecture

```text
================================================================================
                        LIVE INTELLIGENCE RUNTIME
================================================================================
[Exness MT5 Terminal (Windows Host)]
        │ (IPC: copy_rates_from_pos / symbol_info_tick / order_send DEMO-only)
        ▼
[MT5 Collector & Agent Worker]  (scripts/copilot_live_loop.py / decoupled worker)
  ├── src/xaucopilot/collect/mt5_poll_loop.py   (M5/M15/H1/H4 -> bars)
  ├── src/xaucopilot/decision/live.py           (compute_decision + apply_lifecycle)
  ├── src/xaucopilot/analyst/engine.py          (character, Fib, SNR, astro context)
  └── src/xaucopilot/agent/simulator.py         (paper / MT5 DEMO + Exit Engine v2)
        │ (WAL SQLite + busy_timeout)
        ▼
[data/copilot/copilot.db]  <─── Read/Write via FastAPI ───>  [FastAPI Backend (:8000)]
  (bars, meta, snapshots, agent_trades,                         ├── Pydantic v2 schemas
   agent_events, agent_equity, journal,                         ├── Bearer Token Auth
   decision_history, positions_manual)                          └── Background Job Runner
                                                                        │
========================================================================│=======
                       RESEARCH INTELLIGENCE RUNTIME                    │
========================================================================▼=======
[Historical Parquet Tape]  (data/lab/xauusd_{m1,m5,m15,h1,h4}.parquet)  │
        │                                                               │
        ├──> src/xaucopilot/lab/replay.py       (strict ts <= cursor)   │
        ├──> src/strategies/personas/runner.py  (Adjie / Franz / Sim)   │
        ├──> src/xaucopilot/lab/sim_stats.py    (full-tape sim)         │
        └──> src/tpie/* + experiments/*         (research registry)     │
                │                                                       │
                ▼                                                       │
        [data/lab/lab.db]  <────────────────────────────────────────────┘
          (market_replay_sessions, human_predictions,
           copilot_predictions, case_results)
                                                                        │
                                  HTTP/JSON (/api/v1/*)                 │
                                  Polling via TanStack Query            ▼
                                                  [React 19 + TS + Vite SPA (:5173/:3000)]
                                                   ├── Tailwind CSS + shadcn/ui + Lucide
                                                   ├── React Router v7
                                                   ├── Lightweight Charts (OHLC + levels)
                                                   └── Zero business/trading logic in JS
```

---

## 3. Repository & Asset Reality Assessment

### 3.1 Existing Partial React Prototype Conflict (`web/` + `server.js`)
Audit of the workspace reveals an earlier Node/Express + React SPA prototype already present on disk (`package.json`, `server.js`, `vite.config.ts`, `Dockerfile`, `web/*`):
- **What it currently does:**
  - `server.js` (Express on port `3000`/`8080`) proxies `/api/live-xauusd` (TwelveData / Yahoo Finance fallback) and `/api/gemini` (Gemini AI chat).
  - `web/engine/*.ts` manually ported Python logic (`decisionV3.ts`, `tpie.ts`, `analyst.ts`, `exitEngine.ts`, `lifecycle.ts`) to browser-side TypeScript, and `web/engine/strategies.ts` added unverified strategies (`HARMONIC_SCALP`, `INTRADAY_SWING`, `CUSTOM`).
  - Browser state is stored in `localStorage` and `IndexedDB` (`web/services/storage.ts`, `barStore.ts`).
  - `package.json` currently **lacks** Tailwind CSS, shadcn/ui, React Router, and TanStack Query (uses custom `web/styles.css`).
- **Resolution Required in Migration:**
  - Retire `web/engine/*.ts` decision/strategy computation so Python FastAPI becomes the **only** source of truth.
  - Keep `lightweight-charts` (`^4.2.3`) and `lucide-react` (`^0.475.0`) patterns from `web/` (e.g., `CandleChart.tsx` component concepts) while rebuilding the frontend against the target stack (**React + TypeScript + Vite + Tailwind CSS + shadcn/ui + React Router + TanStack Query + Lightweight Charts + Lucide Icons**).
  - Supervisor decision needed on whether to remove/archive `server.js` + `web/engine/strategies.ts` (`HARMONIC_SCALP` / `INTRADAY_SWING` / `CUSTOM`) and Yahoo/TwelveData fallback vs MT5-only feed.

### 3.2 Historical Dataset Inventory (`data/` & `experiments/`)
Based on direct filesystem inspection (`find data -maxdepth 3` and `.gitignore`):
- **In Git / Container Workspace Right Now:** `data/{raw,bronze,silver,gold}` contain **only `.gitkeep`**. No `.parquet`, `.csv`, or `.db` files are committed because `.gitignore` excludes `data/raw/*`, `data/lab/*`, `data/bronze/*`, `data/silver/*`, `data/gold/*`, `data/copilot/*.db`, and `experiments/**` (except `STATUS.md`, `LATEST.txt`, `index.csv`).
- **Tracked Experiment Registry Present:**
  - `experiments/STATUS.md` — Marks pre-harden runs as `PRE-HARDEN / INVALID FOR EVIDENCE`.
  - `experiments/index.csv` — 75 logged research runs (`20260907_*` through `20260908_*`).
  - `experiments/LATEST.txt` — Points to Windows path `D:\Antigravity\Project\Random\XAUUSD TIME–PRICE INTELLIGENCE ENGINE\experiments\20260908_101449_gold_tail_capture_execution_v1`.
- **Expected Local/Production Tape (documented in `CHATGPT_SPV_HANDOVER_PROMPT.md` & `src/xaucopilot/lab/tape.py`):**
  - Source raw CSV: `data/raw/XAUUSDm_M1_2015_2026.csv` (trimmed at `2017-05-01` UTC; 2015–2017-04 excluded due to daily sparsity).
  - Lab Parquet files: `data/lab/xauusd_{m1,m5,m15,h1,h4}.parquet` + `data/lab/tape_meta.json` (M1 ≈ 3.30M rows, M5 ≈ 662k rows, M15 ≈ 221k rows, H1 ≈ 55.5k rows, H4 ≈ 14.9k rows up to `2026-09-14 08:24 UTC`).
  - **Architecture implication:** FastAPI must gracefully report `tape_available: false` / `db_empty: true` when deployed without local Parquet/SQLite volumes rather than crashing at import or page load, and must provide an authenticated upload/sync/health status workflow for `.parquet` / `.db` artifacts or Windows-host sync.

### 3.3 Critical Missing Package Discovery (`src/tpie/models/`)
- `.gitignore` line 15 contains an **unanchored** rule: `models/`.
- Consequently, `src/tpie/models/` (`ablation.py`, `walk_forward.py`, `chronological_split`, `apply_label_horizon_purge`, `summarize_walk_forward`) was **excluded from Git** and is **missing from the repository**.
- 8+ `src/tpie/*.py` files, `tests/test_splits_analyze.py`, and 13 `scripts/*.py` fail to import `tpie.models` until `.gitignore` is fixed (`models/` -> `/models/`) and `src/tpie/models/` is restored from the local Windows repo.

---

## 4. SQLite Schema & Concurrency Assessment

### 4.1 `data/copilot/copilot.db` (`src/xaucopilot/db/schema.sql`)
10 tables exist:
1. `bars(symbol, tf, ts_utc, open, high, low, close, tick_vol, spread_pts, ingested_at)` — PK `(symbol, tf, ts_utc)`, index `idx_bars_tf_ts`.
2. `meta(key, value, updated_at)` — Key/value store for live state (`last_action_card`, `last_decision_json`, `lifecycle_state_json`, `agent_sim_balance`, `session_pnl_pct`, `big_win_flag`, etc.).
3. `snapshots(ts_utc, price, h4_thesis, h1_warning, m15_location, state, reasons_json, compression_flag, ingested_at)`.
4. `decision_history(id, ts_utc, copilot_state, copilot_action, user_action, result_r, violation, notes)`.
5. `journal(id, trade_date, balance, h4, h1, setup, entry, sl, risk_usd, state, result_r, violate_sl, violate_add, boredom_entry, notes)` + **runtime `ALTER TABLE` drift** in `src/xaucopilot/journal/store.py:migrate_journal()` adding `m15`, `side`, `mode`, `tp`, `violate_revenge`, `violate_fomo`, `copilot_state`, `created_at`.
6. `positions_manual(id, side, entry, sl, opened_at, note)`.
7. `signals(...)` — Phase 4 experimental table (`experimental=1`).
8. `agent_trades(...)` — 70+ columns covering entry/exit fills, bid/ask/spread, gross/net R & USD, MFE/MAE, exit personality, snapshot paths, post-trade category A–E, and `mt5_ticket`. Runtime migrations also exist in `log_store.py:ensure_agent_tables()`.
9. `agent_events(...)` — Audit trail (`OPEN`, `CLOSE`, `REJECT`, `PARTIAL_TP`, `MARKET_MAP`, `DEMO_SYNC`).
10. `agent_equity(...)` — Equity curve snapshots per step.

### 4.2 `data/lab/lab.db` (`src/xaucopilot/lab/store.py`)
4 tables (created inline via `SCHEMA` in `store.py`):
1. `market_replay_sessions(id, symbol, grain, mode, cursor_ts, status, created_at)` — `status` in `('LOCKED', 'REVEALED')`.
2. `human_predictions(id, session_id, asof_ts, direction, character, entry, sl, tp, reason, confidence_1_5, created_at)`.
3. `copilot_predictions(id, session_id, asof_ts, action, setup_score, bias, reasons_json, suggested_entry, suggested_sl, suggested_tp, character, decision_json, created_at)`.
4. `case_results(id, session_id, actor, result, status, detail_json, lesson, created_at)`.

### 4.3 Required SQLite Hardening for FastAPI
- Currently, `xaucopilot.db.repo.connect()` opens `sqlite3.connect(str(p))` with default timeout (`5.0s`) and `lab/store.py` opens `sqlite3.connect(DB_PATH)` **without WAL mode** or `busy_timeout`.
- Under FastAPI + concurrent collector/worker writes:
  - Set `timeout=30.0`, `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, `PRAGMA busy_timeout=10000;`, and `PRAGMA foreign_keys=ON;` on both `copilot.db` and `lab.db`.
  - Consolidate runtime `ALTER TABLE` columns from `migrate_journal()` and `ensure_agent_tables()` into explicit idempotent migration hooks invoked once on FastAPI startup (not on every `list_journal()` call).
  - Run DB reads/writes via FastAPI threadpool (`run_in_threadpool` or sync endpoints) so SQLite I/O never blocks the async event loop.

---

## 5. Dependency & Environment Assessment

| Layer | Current Repo State | Target Platform Requirement | Action Needed |
|---|---|---|---|
| **Python Runtime** | Python 3.11.2 stdlib only in container (`requirements.txt` has pandas, numpy, xgboost, streamlit, skyfield, etc.) | Python 3.11+ with FastAPI, Uvicorn, Pydantic v2, existing ML/Quant stack | Add `fastapi>=0.115`, `uvicorn[standard]>=0.30`, `pydantic>=2.7`, `python-multipart` to `requirements.txt` |
| **MT5 Integration** | `MetaTrader5>=5.0.45` (Windows IPC only; commented out in `requirements.txt`) | Windows VPS runs MT5 + Collector/Agent worker; Cloud/Linux runs read-only or synced DB cleanly | Abstract MT5 availability probe; never require `import MetaTrader5` for FastAPI API startup |
| **Frontend Runtime** | Node 22 / React 19 / Vite 6 / `lightweight-charts` 4.2 / `lucide-react` 0.475 | Add `tailwindcss`, `@tailwindcss/vite`, `react-router-dom`, `@tanstack/react-query`, `shadcn/ui` primitives, `clsx`, `tailwind-merge` | Update `package.json` cleanly in Phase 2 |
| **Dev Proxy & Build** | `Dockerfile` & `package.json` run Node `server.js` | Vite dev server proxies `/api/v1/*` -> FastAPI `:8000`; Production FastAPI serves `dist/` or Nginx/FastAPI single origin | Update Vite proxy + Docker multi-stage build (Node builds `dist/`, Python FastAPI serves API + static `dist/`) in Phase 7 |

### Deployment Topology Options (For Supervisor Approval)
- **Topology A (Co-located Windows VPS — Recommended Primary):** MT5 Terminal + `copilot_live_loop.py` worker + FastAPI (`uvicorn :8000`) + built React SPA run on Navacloud Windows VPS. Zero DB sync lag, instant DEMO control, accessible remotely via HTTPS reverse proxy (Caddy/Cloudflare Tunnel/Nginx) with auth.
- **Topology B (Split Cloud Viewer + VPS Collector):** FastAPI + React run on Linux/Cloud Run, receiving scheduled/event-driven SQLite WAL snapshots / journal JSONL sync from VPS (`MT5 -> VPS Collector -> Sync -> Cloud API`). In Topology B, live MT5 DEMO order execution commands are disabled/read-only unless bridged via secure VPS agent tunnel.

---

## 6. Security Model

1. **Authentication & Session Gate:**
   - Replace Streamlit `COPILOT_UI_PASSWORD` + `st.secrets` gate with FastAPI `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me`.
   - Use HMAC-signed HTTP-only `SameSite=Lax` session cookie (or `Authorization: Bearer` token for CLI/scripts) backed by `COPILOT_UI_PASSWORD` / hashed password env var (`COPILOT_AUTH_SECRET`).
   - All `/api/v1/*` routes except `/api/v1/health` and `/api/v1/auth/login` require valid authentication.
2. **Broker & Secret Hygiene:**
   - Zero MT5 credentials, passwords, or `.streamlit/secrets.toml` values ever sent to React or stored in `localStorage`.
   - Keep `.env` and `data/` excluded from git and backups (`scripts/copilot_backup.py`).
3. **Execution Guardrails:**
   - `assert_demo_account()` (`trade_mode == 2` hard error `LiveAccountForbidden`) stays enforced in Python.
   - No Trading Lab endpoint can import or invoke `mt5_demo.market_order`.
   - Any action mutating live state (e.g., `POST /api/v1/agent/flatten`, `POST /api/v1/memory/flags`) requires explicit `POST` + authenticated session + audit event written to `agent_events`.

---

## 7. Final Proposed React Frontend Folder Structure

```text
frontend/                          # Replaces interim web/ after parity verified
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts                 # Proxies /api/v1 -> http://127.0.0.1:8000
└── src/
    ├── main.tsx
    ├── App.tsx                    # QueryClientProvider + RouterProvider + AuthGate
    ├── index.css                  # @import "tailwindcss"; + dark trading OS tokens
    ├── api/
    │   ├── client.ts              # Fetch wrapper, auth header/cookie, typed error handler
    │   ├── queries.ts             # TanStack Query keys & hooks (live, map, agent, lab, research)
    │   └── types.ts               # TypeScript DTOs mirroring Pydantic v2 schemas 1:1
    ├── components/
    │   ├── ui/                    # shadcn/ui primitives (button, card, badge, dialog, table, tabs, select, input, alert, sheet)
    │   ├── layout/
    │   │   ├── AppShell.tsx       # Persistent sidebar (Live vs Research nav) + top status bar
    │   │   ├── TopStatusBar.tsx   # Symbol, XAUUSD price, WIB clock, collector heartbeat, mode badge
    │   │   └── AuthGate.tsx       # Login screen replacing Streamlit password gate
    │   └── charts/
    │       ├── TradingCandleChart.tsx   # Lightweight Charts wrapper (OHLC, Entry/SL/TP/Zone lines, EMA20)
    │       ├── ReplayCandleChart.tsx    # Strict causal replay chart + reveal bar marker
    │       └── EquityCurveChart.tsx     # Agent / Capital Sim / Monitor equity & drawdown chart
    ├── pages/
    │   ├── live/
    │   │   ├── CommandCenterPage.tsx    # Action Card Live + Chart + Checklist + Lifecycle Status
    │   │   ├── DailyMapPage.tsx         # Character, Aggression, Fib area, SNR, Astro NULL card
    │   │   ├── LiveFeedPage.tsx         # Snapshot history & decision timeline
    │   │   ├── AgentDeskPage.tsx        # Open position, Exit v2 +150pt progress, Agent Events, Equity, Flatten/Export
    │   │   ├── RadarPage.tsx            # Phase 2 TPIE state machine view + Morning Brief + Manual flags
    │   │   ├── MemoryPage.tsx           # Trader Profile editor + violation stats + behavior gate flags
    │   │   └── JournalPage.tsx          # Human journal form + violation audit + decision_history
    │   ├── research/
    │   │   ├── TradingLabPage.tsx       # Adjie vs Copilot & Adjie with Copilot (causal lock -> reveal -> score)
    │   │   ├── LabMonitorPage.tsx       # Full-tape copilot sim metrics & equity (spread disclosure!)
    │   │   ├── PersonaLabPage.tsx       # Adjie vs Franz runner, Capital Sim, Monte Carlo, Regime Attribution
    │   │   ├── TpiePipelinePage.tsx     # TPIE Research status, dataset validation, locked rules (read-only/job trigger)
    │   │   ├── ExperimentsPage.tsx      # experiments/index.csv, STATUS.md, run REPORT.md & metrics viewer
    │   │   └── FindingsPage.tsx         # Hypothesis ledger (H1-H13, MRIE NULL, H9/H12 phenomenon only)
    │   └── system/
    │       ├── DataHealthPage.tsx       # MT5 feed validation, Parquet tape bounds, DB row counts, sync
    │       ├── BackupsPage.tsx          # Export/backup copilot.db + lab.db + journal.jsonl + snapshots
    │       └── SettingsPage.tsx         # Read-only runtime config, thresholds, DEMO safety status
    └── lib/
        ├── utils.ts               # shadcn cn() helper
        └── format.ts              # WIB datetime, R-multiple, USD, points formatters
```

*(Note: During Phases 2–6, `frontend/` can be developed cleanly alongside legacy `web/` or replace `web/` in-place under Supervisor approval; existing `web/components/CandleChart.tsx` patterns for Lightweight Charts v4 will be reused in `TradingCandleChart.tsx`.)*
