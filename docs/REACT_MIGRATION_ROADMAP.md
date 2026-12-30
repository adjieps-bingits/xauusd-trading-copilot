# REACT MIGRATION ROADMAP — Phases 1–7, Risks, Efforts & Acceptance Tests

**Phase:** 0 — Migration Plan & Risk Register  
**Status:** PROPOSAL FOR SUPERVISOR APPROVAL  
**Guiding Principle:** Preserve Python Decision Engine v3 (`compute_decision`) & all execution safeguards while upgrading UX, architecture, and observability incrementally with strict regression gates.

---

## 1. Pre-Migration Findings & Critical Technical Risks

Audit of the actual codebase identified **11 concrete risks** that must be tracked and mitigated:

| # | Severity | Risk / Defect Verified in Repo | Impact | Mitigation in Roadmap |
|---|---|---|---|---|
| R1 | **CRITICAL** | **`src/tpie/models/` missing from Git** due to unanchored `models/` line 15 in `.gitignore` | `tpie/research.py`, `backtest.py`, `analyze.py`, `cli.py`, `tests/test_splits_analyze.py`, and 13 scripts fail with `ModuleNotFoundError: No module named 'tpie.models'` | Phase 1/6: Fix `.gitignore` (`models/` -> `/models/`), recover `src/tpie/models/` from local workstation repo |
| R2 | **CRITICAL** | **Existing `web/` + `server.js` duplicate TS decision brain & unvalidated strategies** (`web/engine/decisionV3.ts`, `strategies.ts`) | Violates Single Brain Rule (`compute_decision` in JS causes drift; `HARMONIC_SCALP` / `INTRADAY_SWING` lack pre-registered hypothesis) | Phase 2–3: Route all decisions through FastAPI Python `compute_decision()`; freeze/remove TS brain & non-approved strategies upon Supervisor approval |
| R3 | **HIGH** | **Latent `NameError` in `src/strategies/personas/capital_sim.py:215`** (`round(uncertainty_buffer, 2)` undefined) + **broken imports in `tests/test_phase1_5_and_phase2.py:17` & `scripts/run_phase1_tests.py:156,208`** | Persona Lab Capital Sim and Phase 1.5/2 test suite crash immediately when called | Phase 1 prerequisite fix (with Supervisor approval): fix `uncertainty_buffer` calculation & test imports before Phase 5 Persona UI |
| R4 | **HIGH** | **Spread / Cost mismatch between `lab/sim_stats.py` and `agent/costs.py`** (`sim_stats.py` omits spread deduction) | Lab Monitor winrate/USD appears inflated vs Execution Agent (`~$0.25` Exness spread) | Phase 5: Align Lab Monitor cost model with `agent/costs.py` (`DEFAULT_SPREAD_USD=0.25`) + display mandatory simulator disclaimer |
| R5 | **HIGH** | **MT5 IPC is Windows-only (`terminal64.exe`)** while cloud/AI Studio runtime is Linux | FastAPI cannot call `MetaTrader5` inside Linux/Docker container | Phase 1: Decouple Collector/Agent worker from FastAPI (`MT5_AVAILABLE` guard); run co-located on Windows VPS OR sync `copilot.db` snapshot to Cloud viewer |
| R6 | **HIGH** | **SQLite concurrency & runtime `ALTER TABLE` drift** (`lab/store.py` lacks WAL mode; `db/repo.py` uses 5s default timeout; `journal/store.py` runs `ALTER TABLE` on reads) | `sqlite3.OperationalError: database is locked` under concurrent FastAPI + `copilot_live_loop.py` polling | Phase 1: Enable `PRAGMA journal_mode=WAL;`, `busy_timeout=10000`, `timeout=30.0`, and startup schema migrations |
| R7 | **HIGH** | **No Parquet tape / SQLite DBs in Git (`data/` contains `.gitkeep` only)** | Trading Lab, Persona Lab, and Live Feed start empty in fresh environments | Phase 1 & 7: Graceful empty-state API responses (`tape_available: false`) + authenticated tape/DB health check & upload/sync runbook |
| R8 | **MEDIUM** | **Bot-watched +150pt TP (`exit_engine.py`) stops working if `copilot_live_loop.py` exits** | Broker SL exists on DEMO ticket, but TP/BE/H1 thesis exit will not execute | Phase 4: Topbar heartbeat staleness alert (>90s without collector tick -> red warning banner in React) |
| R9 | **MEDIUM** | **Live native MT5 timeframe bars vs Lab M5-resampled H4/H1 can drift** | Same timestamp could yield different H4 EMA20 between Live & Lab | Documented invariant check; expose bar timestamps & resample parity diagnostics in `/system/data-health` |
| R10 | **MEDIUM** | **Unscoped `log_store.get_open_trade()` calls in `agent/simulator.py:256,315`** | Switching between `simulator` and `demo` modes could match a residual open trade from the other mode | Phase 4: Always filter `account_mode` in FastAPI agent queries + retain `force_flat_all` safety tool |
| R11 | **MEDIUM** | **Container Python environment lacks PyPI packages** (`pandas`, `fastapi`, `pytest`, etc. missing in current base OS) | Python tests and FastAPI cannot run until Python virtualenv / `requirements.txt` deps are installed | Phase 1: Pin `requirements.txt` + Docker/venv setup script verified cleanly |

---

## 2. Existing Test Suite Assessment

| Test File / Script | What It Covers | Current Execution Blockers | Migration Disposition |
|---|---|---|---|
| `tests/test_core.py` | `angular_distance`, `add_reversal_labels` (self-contained) | Needs `pandas`, `numpy`, `pyyaml`, `pytest` installed | Keep + expand into CI gate |
| `tests/test_splits_analyze.py` | `resolve_split_bounds`, `chronological_split`, `analyze_ablation` | **Blocked:** imports missing `tpie.models.ablation` | Restore `src/tpie/models/` |
| `tests/test_franz_persona.py` | Persona registry, Franz/Adjie contracts, `frames_mtf` no-future-leak | Requires `data/lab/xauusd_m5.parquet` (`tape_bounds()`) | Keep + add synthetic Parquet fixture for CI |
| `tests/test_phase1_stabilization.py` | Limit-fill state machine, `fill_prices`, unresolved trade isolation, replay | Last test requires `data/lab` tape | Keep + run with fixture |
| `tests/test_weapon_execution_policy.py` | HANDGUN `NEXT_BAR_MARKET` vs SNIPER `PATIENT_LIMIT` | Replay tests require `data/lab` tape | Keep + run with fixture |
| `tests/test_phase1_5_and_phase2.py` | M1 dynamic window, severity 0–3, Capital Sim, Monte Carlo, Comparison | **Broken imports** (`capital_sim` vs `franz_lifecycle`) + **`capital_sim.py:215` `NameError`** | Fix before Phase 5 |
| `scripts/copilot_lifecycle_check.py` | Phase 1 cooldown, consumed zone overlap, daily cap=6, open-pos preservation | Uses stdlib + stubs (can run cleanly once deps present) | Port into pytest suite + run every build |
| `scripts/run_phase1_tests.py` | Aggregated runner | Same broken import + missing `test_6_weapon_execution_policies` | Clean up or unify under `pytest` |

---

## 3. Phased Implementation Plan (Phases 1–7)

### Phase 1 — FastAPI Backend Foundation & Stabilized Engine Prerequisites
- **Goals:** Establish authenticated FastAPI service wrapping existing Python DB/engine modules without changing trading rules; harden SQLite concurrency; fix verified bugs (`capital_sim.py:215` & test imports upon Supervisor approval).
- **Deliverables:**
  - `src/xaucopilot/api/` (`main.py`, `deps.py`, `auth.py`, `schemas.py`, `jobs.py`, `routers/{system,live,agent,memory,lab,research}.py`)
  - SQLite WAL + `busy_timeout=10000` + startup schema migration unification (`copilot.db` + `lab.db`)
  - Updated `requirements.txt` (`fastapi`, `uvicorn[standard]`, `pydantic`, `python-multipart`, `pytest`, `httpx`)
  - Pytest suite for FastAPI health, auth, lifecycle check, DEMO-only guard (`LiveAccountForbidden -> 403`), and zero-future-leak lab barrier
- **Dependencies:** None (starts immediately on Supervisor approval of Phase 0).
- **Estimated Effort:** 3–4 days.

### Phase 2 — React + Tailwind + shadcn/ui Design System & App Shell
- **Goals:** Stand up production React 19 + TS + Vite frontend using Tailwind CSS, shadcn/ui, React Router, TanStack Query, Lightweight Charts, and Lucide Icons with a cohesive Trading OS dark-room aesthetic.
- **Deliverables:**
  - Target `frontend/` workspace (or upgraded `web/` after archival decision) with `vite.config.ts` `/api/v1` proxy
  - `AppShell.tsx` (Live Intelligence vs Research Intelligence sidebar navigation), `TopStatusBar.tsx` (live price, WIB clock, collector heartbeat, DEMO/SIM badge), `AuthGate.tsx`
  - Core `shadcn/ui` primitives + typed `api/client.ts` & TanStack Query provider
  - Reusable `TradingCandleChart.tsx` (Lightweight Charts v4 + Entry/SL/TP/Zone overlays + EMA20 toggle) and `EquityCurveChart.tsx`
- **Dependencies:** Phase 1 `/api/v1/health`, `/api/v1/auth/*`, `/api/v1/system/config`.
- **Estimated Effort:** 2–3 days.

### Phase 3 — Live Intelligence Views (Command Center, Daily Map, Live Feed)
- **Goals:** Replace Streamlit `Kartu Aksi Live`, `Daily Map`, and `Live Feed` pages with real-time TanStack Query views backed exclusively by Python `compute_decision()`, `build_market_map()`, and `snapshots`.
- **Deliverables:**
  - `CommandCenterPage.tsx` (Action Card, 0–100 Setup Score checklist breakdown + explicit "not win probability" label, H4/H1/M15/M5 reasons/plan, Lifecycle Gate cooldown/cap badge, synced Lightweight Chart)
  - `DailyMapPage.tsx` (Character, Aggression 1–5 gauge, Plan Mix bar, Fibonacci 38.2–61.8 zone, SNR strength table, Astro Research-NULL non-trigger banner)
  - `LiveFeedPage.tsx` (Filterable `snapshots` table + decision timeline)
- **Dependencies:** Phase 1 Live endpoints + Phase 2 Chart/UI shell.
- **Estimated Effort:** 2–3 days.

### Phase 4 — Trading Operations & Trader Intelligence (Agent Desk, Radar, Memory, Journal)
- **Goals:** Full operational parity for Execution Agent monitoring, Exit Engine v2 (+150pt tracking), trade cost/category inspection, Radar, Trader Memory, and Human Discipline Journal.
- **Deliverables:**
  - `AgentDeskPage.tsx` (Open position + Exit v2 personality/progress bar, Equity Curve, `agent_trades` grid with Gross vs Net R, Cost USD, MFE/MAE, Category A–E badge, Trade Detail Drawer with formatted journal text & entry/exit PNG snapshots, authenticated Force Flat modal with DEMO confirmation, CSV/JSON export)
  - `RadarPage.tsx` (Phase 2 TPIE `morning_brief` + `session_pnl_pct` / `big_win_flag` controls)
  - `MemoryPage.tsx` & `JournalPage.tsx` (Profile JSON editor, violation statistics dashboard, Journal submission dual-writing `journal` + `decision_history`)
  - Collector staleness alert (>90s without MT5 heartbeat warns prominently)
- **Dependencies:** Phase 1 Agent/Memory/Journal endpoints + Phase 3 shell.
- **Estimated Effort:** 3–4 days.

### Phase 5 — Complete Trading Lab & Persona Lab
- **Goals:** Deliver causal historical replay (`Adjie vs Copilot`, `Adjie with Copilot`), Full-Tape Monitor, and Persona Lab (`Adjie` vs `Franz` + Capital Simulator + Monte Carlo) with async background job polling.
- **Deliverables:**
  - `TradingLabPage.tsx` (Tape bounds picker in WIB, `Adjie vs Copilot` lock-first workflow, `Adjie with Copilot` preview workflow, `ReplayCandleChart.tsx` enforcing `ts <= cursor_ts`, immutable reveal button unlocking 12-bar `future_m5` + SL-first outcome scoring + lesson persistence, past `lab.db` cases review)
  - `LabMonitorPage.tsx` (Async simulation runner, equity curve, clear net-of-spread / cost alignment badge)
  - `PersonaLabPage.tsx` (Config controls for Franz Handgun/Sniper, balance/sizing/risk%, async job progress bar, Head-to-Head Comparison Matrix, Regime Attribution, Monte Carlo Ruin/P95 DD cards)
- **Dependencies:** Phase 1 background job runner, `capital_sim.py:215` fix, Phase 2 charts.
- **Estimated Effort:** 4–5 days.

### Phase 6 — Research Center (Experiments Registry, Findings Ledger, TPIE Pipeline Status)
- **Goals:** Surface the quantitative research memory cleanly so nobody repeats already-falsified ideas, and inspect `experiments/` safely.
- **Deliverables:**
  - `ExperimentsPage.tsx` (Interactive `index.csv` 75-run explorer with `PRE-HARDEN / INVALID FOR EVIDENCE` badges, run detail `REPORT.md` & `metrics.json` viewer)
  - `FindingsPage.tsx` (Locked Hypothesis Ledger: H1–H5 Lunar CLOSED/NULL, `locked_rule_v2` `TEST_FAIL_DO_NOT_DEPLOY`, MRIE NULL, H9/H12 Compression Candidate Phenomenon-only rules)
  - `TpiePipelinePage.tsx` (Dataset status across `raw/bronze/silver/gold`, `experiment.yaml` split bounds, `src/tpie/models/` recovery check, read-only/gated diagnostic runner)
- **Dependencies:** Phase 1 Research endpoints; `src/tpie/models/` restoration required for live TPIE execution (not required for read-only registry/findings views).
- **Estimated Effort:** 2–3 days.

### Phase 7 — Security Hardening, Backup/Sync, Integration Verification & Deployment Cutover
- **Goals:** Harden production packaging, resilient backup/export, end-to-end automated & Playwright verification, and controlled Streamlit -> React cutover.
- **Deliverables:**
  - `DataHealthPage.tsx`, `BackupsPage.tsx` (one-click `copilot.db` + `lab.db` + `journal.jsonl` + PNG snapshots backup & download), `SettingsPage.tsx`
  - Unified production startup scripts (`copilot_api.py` / updated `Dockerfile` / Windows VPS `.cmd` launchers keeping `copilot_live_loop.py` independent)
  - Full Playwright + Pytest E2E suite covering all **15 mandatory acceptance tests**
  - Parity sign-off checklist before deprecating `streamlit_app.py` / `lab_app.py` and removing interim `web/` + `server.js`
- **Dependencies:** Phases 1–6 complete.
- **Estimated Effort:** 2–3 days.

**Total Estimated Effort (Phases 1–7):** ~18–25 engineering days.

---

## 4. Mapping to 15 Mandatory Acceptance Tests

| Acceptance Test | Automated Verification Target |
|---|---|
| 1. Decision Engine parity (`compute_decision` vs Streamlit) | Phase 1 & 3 pytest comparing `/api/v1/live/decision` JSON field-for-field against direct Python `compute_decision()` on identical DB snapshot |
| 2. Setup score >= 70 & pullback/trigger gating | Phase 1 pytest verifying `BUY_PLAN`/`SELL_PLAN` vs `WAIT`/`HOLD`/`NO_TRADE` conditions |
| 3. Cooldown enforcement (45m normal, 15m strong, 15m SL) | `scripts/copilot_lifecycle_check.py` + Phase 1 API test verifying `BLOCK_COOLDOWN -> WAIT` |
| 4. Zone consumption & `opportunity_id` duplicate block | Phase 1 API test: `BUY_PLAN -> TP_SCALP -> same-zone BUY_PLAN` returns `WAIT` (`BLOCK_OPPORTUNITY`) |
| 5. Daily entry cap = 6 enforcement | Phase 1 pytest verifying `opens_today == 6` forces `BLOCK_DAILY` |
| 6. MT5 REAL account (`trade_mode == 2`) hard-blocked | Phase 1 pytest mocking `account_info().trade_mode = 2` -> `LiveAccountForbidden` / HTTP `403` before `order_send` |
| 7. Order without SL rejected | Phase 1 pytest calling `mt5_demo.market_order(..., sl=None)` -> raises `ValueError` |
| 8. Exit Engine v2 (+150 pts `TP_SCALP` Survival vs Attack partial) | Phase 1 pytest asserting `< $500` uses `+150 pts` 100% close; Attack closes 50% + runner |
| 9. `copilot.db` vs `lab.db` isolation | Phase 1 & 5 test: running Lab replay/reveal/wipe never touches `copilot.db` tables or mtime |
| 10. Trading Lab strict no-future-leak | Phase 1 & 5 test: `GET /api/v1/lab/replay/frames` max bar `<= cursor_ts`; pre-reveal session contains zero future bars; `future_m5` only via explicit `/reveal` |
| 11. `Adjie vs Copilot` hides Copilot before human lock | Phase 5 Playwright + API test verifying `/preview` returns `403` in `adjie_vs_copilot` before human submit |
| 12. Persona Lab (`Adjie` vs `Franz` + Capital Sim + Monte Carlo) | Phase 1 & 5 test after `capital_sim.py:215` fix, verifying Handgun/Sniper fill rules, Regime Attribution, and JSON serialization |
| 13. Auth gate & zero broker secrets in frontend | Phase 1 & 7 test: unauthenticated `/api/v1/live/decision` returns `401`; built React bundle contains zero secrets/passwords |
| 14. Read-only `GET` endpoints (no side-effect writes) | Phase 1 test confirming DB `PRAGMA data_version` / row counts unchanged after `GET` sweep |
| 15. Backup/export completeness & UI Playwright smoke | Phase 7 test verifying backup archive contains `copilot.db`, `lab.db`, exports, and Playwright verifies zero console/network errors across all routes |
