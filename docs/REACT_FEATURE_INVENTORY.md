# REACT FEATURE INVENTORY — XAUUSD Time–Price Intelligence Platform

**Phase:** 0 — Comprehensive Feature, Module & Python Function Inventory  
**Status:** AUDIT COMPLETE (Verified directly from repository files)

---

## 1. Existing 24-Feature Matrix & React Mapping

Status Legend:
- `WORKS (PY)` — Implemented and verified in Python/Streamlit backend.
- `PARTIAL (PY)` — Exists in Python with known caveats/limitations (documented).
- `PROTOTYPE (WEB)` — Rewritten in interim `web/*.ts` prototype (must be replaced by FastAPI/Python).
- `MISSING / BLOCKED` — Missing module (`src/tpie/models/`), missing dataset (`data/`), or requires new FastAPI job/UI.

### A. Command Center (Live Intelligence)

| # | Feature | Existing Python / Streamlit Source | Existing `web/` Status | Target FastAPI Endpoint(s) | Target React Route & Component | Status |
|---|---|---|---|---|---|---|
| 1 | **Action Card Live** (`BUY_PLAN`/`SELL_PLAN`/`WAIT`/`HOLD`/`NO_TRADE`, setup score 0–100, H4/H1/M15/M5 checklist, zone, Indonesian reasons/plan, lifecycle gate) | `streamlit_app.py:page_action_card`, `decision/live.py:build_live_decision`, `decision/engine_v3.py:compute_decision`, `lifecycle/gate.py:apply_lifecycle`, `decision/observe.py:load_latest_decision` | `ActionCardTab.tsx` (uses TS `decisionV3.ts` + unauthorized `strategies.ts`) | `GET /api/v1/live/decision`, `GET /api/v1/live/candles` | `/live/command` (`CommandCenterPage.tsx`) | `WORKS (PY)` · Replace TS brain with FastAPI |
| 2 | **Daily Market Map** (Market character, Aggression 1–5, Plan Mix, Fibonacci 38.2–61.8 area, SNR supports/resistances, Astro NULL card) | `streamlit_app.py:page_daily_map`, `analyst/engine.py:build_market_map`, `analyst/{character,fibonacci,snr,astro_context}.py` | `MarketMapTab.tsx` (uses TS `analyst.ts`) | `GET /api/v1/live/market-map` | `/live/map` (`DailyMapPage.tsx`) | `WORKS (PY)` · Replace TS port with FastAPI |
| 3 | **Live Feed** (Chronological `snapshots` table with WIB clock, price, H4/H1/M15/state/score/reasons) | `streamlit_app.py:page_live_feed`, `decision/observe.py:list_live_feed` | None | `GET /api/v1/live/feed` | `/live/feed` (`LiveFeedPage.tsx`) | `WORKS (PY)` · New React page needed |

### B. Trading Operations

| # | Feature | Existing Python / Streamlit Source | Existing `web/` Status | Target FastAPI Endpoint(s) | Target React Route & Component | Status |
|---|---|---|---|---|---|---|
| 4 | **Execution Agent Desk** (Paper Simulator vs Exness DEMO status, active position, Exit v2 `+X/150 pts` progress, Equity Phase `SURVIVAL/CUSHION/ATTACK`, `eval_summary`, `agent_events`, Force Flat DEMO/orphan cleanup, Trade Journal export) | `streamlit_app.py:page_agent_desk`, `agent/simulator.py`, `agent/exit_engine.py`, `agent/log_store.py`, `agent/mt5_demo.py`, `scripts/copilot_agent_{report,flat,export}.py` | Partial paper sim inside `ActionCardTab.tsx` & `OpenPositionCard.tsx` (client-only) | `GET /api/v1/agent/status`, `GET /api/v1/agent/trades`, `GET /api/v1/agent/events`, `POST /api/v1/agent/flatten`, `GET /api/v1/agent/export` | `/live/agent` (`AgentDeskPage.tsx`) | `WORKS (PY)` · New API + React page |
| 5 | **MT5 Live Collector Control & Status** (M5/M15/H1/H4 bar counts, last poll UTC/WIB, symbol, spread, MT5 IPC health; note MT5 runs on Windows host) | `collect/mt5_poller.py`, `collect/mt5_poll_loop.py`, `collect/validate_feed.py`, `scripts/copilot_live_loop.py` | `server.js` Yahoo/TwelveData proxy (`LIVE`/`CSV`/`SAMPLE`) | `GET /api/v1/system/collector-status`, `POST /api/v1/system/validate-feed` | `/system/data-health` + TopStatusBar | `PARTIAL (PY)` · Decouple MT5 Windows worker vs Cloud API |
| 6 | **Automated Trade Journal & Cost Attribution** (Spread entry/exit, bid/ask, commission, slippage, Gross R vs Net R, MFE/MAE R, Category A–E post-analysis, `trade_snapshots/*.png`, formatted text) | `agent/costs.py`, `agent/journal_format.py`, `agent/snapshot_chart.py`, `agent/log_store.py` | Partial simple closed trades list | `GET /api/v1/agent/trades/{id}`, `GET /api/v1/agent/trades/{id}/snapshot/{kind}` | `/live/agent` trade inspector drawer | `WORKS (PY)` · New API + UI |
| 7 | **Lifecycle & Risk Safeguards Monitor** (Cooldown countdown 45m/15m, post-SL 15m, daily cap `opens_today / 6`, consumed zones list, win/loss streak, `POST_PROFIT_WAIT` state) | `lifecycle/gate.py`, `scripts/copilot_lifecycle_check.py` | Partial `lifecycle.ts` in `localStorage` | `GET /api/v1/live/lifecycle` | `/live/command` & `/live/agent` banner | `WORKS (PY)` · Replace client state with SQLite `meta` |

### C. Trader Intelligence

| # | Feature | Existing Python / Streamlit Source | Existing `web/` Status | Target FastAPI Endpoint(s) | Target React Route & Component | Status |
|---|---|---|---|---|---|---|
| 8 | **Radar & Behavior Gate (Phase 2)** (`build_snapshot()`, `morning_brief()`, `session_pnl_pct`, `big_win_flag` forcing `PROTECT -> WAIT`) | `streamlit_app.py:page_radar`, `tpie/engine.py`, `tpie/behavior_warn.py`, `tpie/state_machine.py` | Behavior flags inside `MemoryJournalTab.tsx` | `GET /api/v1/live/radar`, `POST /api/v1/live/behavior-flags` | `/live/radar` (`RadarPage.tsx`) | `WORKS (PY)` · New API + React page |
| 9 | **Trader Memory & Human Discipline Journal (Phase 3)** (`trader_profile.json` editor, manual `journal` + `decision_history` entry with violation checkboxes `violate_sl`, `violate_add`, `boredom_entry`, `violate_revenge`, `violate_fomo`, `violation_stats`) | `streamlit_app.py:page_memory`, `page_journal`, `memory/trader_memory.py`, `journal/store.py` | `MemoryJournalTab.tsx` (in `localStorage`, missing `revenge`/`fomo`) | `GET/PUT /api/v1/memory/profile`, `GET/POST /api/v1/journal` | `/live/memory` (`MemoryPage.tsx`), `/live/journal` (`JournalPage.tsx`) | `WORKS (PY)` · Migrate from `localStorage` to SQLite + JSON |

### D. Trading Lab (Research Intelligence)

| # | Feature | Existing Python / Streamlit Source | Existing `web/` Status | Target FastAPI Endpoint(s) | Target React Route & Component | Status |
|---|---|---|---|---|---|---|
| 10 | **Causal Historical Replay — Adjie vs Copilot** (M5 cursor, H4/H1/M15/M5 resampled strictly `<= cursor_ts`, human prediction lock before Copilot preview, immutable `lab.db` persistence) | `app/lab_app.py`, `lab/replay.py`, `lab/store.py`, `app/tv_chart.py` | `TradingLabTab.tsx` (uses `computeDecision` in TS + `localStorage`) | `GET /api/v1/lab/tape/bounds`, `GET /api/v1/lab/replay/frames`, `POST /api/v1/lab/replay/sessions` | `/research/lab` (`TradingLabPage.tsx`) | `PARTIAL (PY)` · Needs local Parquet tape + causal FastAPI barrier |
| 11 | **Causal Historical Replay — Adjie with Copilot** (Copilot read shown at cursor before human commits plan; same `lab.db` lock & reveal rules) | `app/lab_app.py`, `lab/replay.py:day_plans` | None | `POST /api/v1/lab/replay/preview`, `POST /api/v1/lab/replay/sessions` | `/research/lab` mode switcher | `PARTIAL (PY)` · Same tape dependency |
| 12 | **Future Reveal & Outcome Scoring** (12-bar M5 reveal, SL-first scoring, lesson capture, Fib/SNR overlay, recent `lab.db` cases table) | `lab/replay.py:future_m5, score_plan`, `lab/store.py:save_results` | Partial 12-bar reveal in `TradingLabTab.tsx` | `POST /api/v1/lab/replay/sessions/{id}/reveal`, `GET /api/v1/lab/cases` | `/research/lab` reveal drawer + cases table | `WORKS (PY)` · Enforce server-side reveal gate |
| 13 | **Full-Tape Copilot Simulation Monitor** (100k+ M5 cursor walkthrough, equity curve, win rate, DD; **CRITICAL**: `sim_stats.py` does NOT deduct spread!) | `app/lab_app.py:_monitor_trades`, `lab/sim_stats.py`, `scripts/run_copilot_sim.py` | None | `GET /api/v1/lab/monitor`, `POST /api/v1/lab/simulations` (async job) | `/research/monitor` (`LabMonitorPage.tsx`) | `PARTIAL (PY)` · Must add spread cost alignment + loud cost disclosure |
| 14 | **Persona Lab (Adjie vs Franz Framework + Capital Sim)** (Dual persona replay `adjie_copilot` vs `franz_framework`, Handgun/Sniper config, M1 lifecycle validation, Capital Simulator, Monte Carlo, Regime Attribution, Head-to-Head Matrix) | `app/persona_lab_panel.py`, `src/strategies/personas/*` (15 files) | None | `POST /api/v1/lab/persona-runs` (async job), `GET /api/v1/jobs/{job_id}` | `/research/personas` (`PersonaLabPage.tsx`) | `PARTIAL (PY)` · Fix `capital_sim.py:215` NameError first! |

### E. Research Center (TPIE Scientific Engine)

| # | Feature | Existing Python / Streamlit Source | Existing `web/` Status | Target FastAPI Endpoint(s) | Target React Route & Component | Status |
|---|---|---|---|---|---|---|
| 15 | **TPIE Feature & Dataset Pipeline** (Ingest M1/M15, build `technical`, `fibonacci`, `cycle`, `gann`, `astro` features into bronze/silver/gold) | `tpie/cli.py`, `tpie/pipeline.py`, `tpie/features/*`, `tpie/dukascopy.py`, `tpie/mt5_data.py` | None | `GET /api/v1/research/datasets`, `POST /api/v1/research/jobs/{stage}` | `/research/pipeline` (`TpiePipelinePage.tsx`) | `PARTIAL (PY)` · Needs local data files |
| 16 | **Label Semantics & Triple-Barrier Proof** (`first_hit_v1` reversal labels, `barrier_v2` next-open barriers, `label_grid.py`, `policy_grid.py`, `expectancy_map.py`) | `tpie/labels/{reversal,barrier}.py`, `tpie/{label_grid,policy_grid,expectancy_map}.py` | None | `GET /api/v1/research/configs` | `/research/pipeline` | `BLOCKED` · Blocked on missing `src/tpie/models/` |
| 17 | **Model Ablation & Walk-Forward / Shuffle** (Model ladder A–E, XGBoost, valid-locked selection, gap-aware purge, permutation test) | `tpie/research.py`, `tpie/analyze.py` -> imports `tpie.models.*` | None | `GET /api/v1/research/experiments` | `/research/experiments` | `BLOCKED` · `src/tpie/models/` missing from Git! |
| 18 | **Experiment Registry & Report Viewer** (Browse `experiments/index.csv` 75 runs, `STATUS.md`, `REPORT.md`, `metrics.json`, `artifacts/`, `PRE-HARDEN` badges) | `tpie/experiment_log.py`, `experiments/{STATUS.md,LATEST.txt,index.csv}` | None | `GET /api/v1/research/experiments`, `GET /api/v1/research/experiments/{run_id}` | `/research/experiments` (`ExperimentsPage.tsx`) | `NEW_API_UI` · `index.csv` & `STATUS.md` exist |
| 19 | **Research Findings & Hypothesis Ledger** (Locked verdicts: `locked_rule_v2` FAIL, Lunar H1–H5 CLOSED/NULL, MRIE NULL, H9/H12 compression phenomenon-only) | `docs/TPIE_v1_FINAL_FINDINGS.md`, `LUNAR_CHAPTER_CLOSED.md`, `config/locked_rule*.yaml`, `docs/LEARNINGS.md` | None | `GET /api/v1/research/findings` | `/research/findings` (`FindingsPage.tsx`) | `NEW_API_UI` · Essential guard against re-mining NULL paths |
| 20 | **Post-Research Real-Time Model Inference (`tpie.realtime`)** (Legacy ML inference from `models/best_model.joblib` — strictly separate from Decision v3) | `tpie/realtime.py`, `tpie/risk/engine.py`, `scripts/realtime_monitor.py` | None | Optional read-only inspection only | Mark Legacy / Frozen | `LEGACY / FROZEN` · No deployable ML model exists |

### F. System & Operations

| # | Feature | Existing Python / Streamlit Source | Existing `web/` Status | Target FastAPI Endpoint(s) | Target React Route & Component | Status |
|---|---|---|---|---|---|---|
| 21 | **Password / Session Authentication Gate** | `streamlit_app.py:require_login` (`COPILOT_UI_PASSWORD` / `st.secrets`) | None (open SPA) | `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` | `AuthGate.tsx` | `NEW_API_UI` · Required for public access |
| 22 | **Database & Tape Health / Data Upload** (DB row counts, Parquet tape bounds, CSV/Parquet upload or sync check, feed validation report) | `collect/validate_feed.py`, `db/repo.py`, `lab/replay.py:tape_bounds` | `DataManagerModal.tsx` (IndexedDB CSV uploader) | `GET /api/v1/system/health`, `GET /api/v1/system/data-status`, `POST /api/v1/system/upload-tape` | `/system/data-health` (`DataHealthPage.tsx`) | `NEW_API_UI` · Replaces client-side IndexedDB store |
| 23 | **Resilient Backup & Export** (Snapshot `copilot.db`, `lab.db`, `agent_trades` CSV/JSON, `trade_snapshots/*.png`, append-only `journal.jsonl`) | `scripts/copilot_agent_export.py`, `scripts/backup_phase1.py` | JSON export in `MemoryJournalTab.tsx` | `POST /api/v1/system/backup`, `GET /api/v1/system/backups`, `GET /api/v1/system/backups/{id}/download` | `/system/backups` (`BackupsPage.tsx`) | `NEW_API_UI` · Satisfies VPS resiliency spec |
| 24 | **System Configuration & Guardrails Inspector** (Read-only view of active thresholds: cooldown 45/15m, daily cap 6, TP +150 pts, DEMO gate status, symbol candidates, WIB TZ) | `xaucopilot/config.py`, `config/experiment.yaml`, `lifecycle/gate.py` | Settings drawer in `App.tsx` (editable balance/keys) | `GET /api/v1/system/config` | `/system/settings` (`SettingsPage.tsx`) | `NEW_API_UI` · Enforce read-only thresholds |

---

## 2. Active vs. Legacy Module Inventory

### Active Core (`src/xaucopilot/` & `src/strategies/personas/`)
- **Live Copilot Brain & State:** `config.py`, `db/{repo.py, schema.sql}`, `decision/{engine_v3.py, live.py, observe.py}`, `lifecycle/gate.py`, `memory/trader_memory.py`, `journal/store.py`, `analyst/{engine.py, character.py, fibonacci.py, snr.py, astro_context.py}`, `tpie/{data.py, thesis_h4.py, warning_h1.py, location_m15.py, behavior_warn.py, state_machine.py, engine.py}`.
- **Execution Agent & MT5:** `collect/{mt5_poller.py, mt5_poll_loop.py, validate_feed.py}`, `agent/{mt5_demo.py, exit_engine.py, simulator.py, log_store.py, costs.py, journal_format.py, snapshot_chart.py}`.
- **Trading Lab & Personas:** `lab/{tape.py, store.py, replay.py, sim_stats.py}`, `strategies/personas/{__init__.py, base_persona.py, adjie_persona.py, franz_persona.py, franz_config.py, franz_regime.py, franz_weapon.py, franz_pattern.py, franz_score.py, franz_lifecycle.py, franz_report.py, capital_sim.py, comparison.py, mtf_data.py, runner.py}`.
- **UI Modules Being Replaced (keep until Phase 7 cutover):** `app/{streamlit_app.py, lab_app.py, persona_lab_panel.py, tv_chart.py}`.

### Research / Frozen / Legacy (`src/tpie/` & `scripts/`)
- **Active Research Tooling (Read-only / Audit):** `tpie/{cli.py, pipeline.py, experiment_log.py, validate.py, schema.py, splits.py, utils.py, logging_util.py, labels/reversal.py, labels/barrier.py}`.
- **Broken Due to Missing `src/tpie/models/`:** `tpie/{research.py, backtest.py, analyze.py, label_grid.py, policy_grid.py, expectancy_map.py}`.
- **Frozen / Legacy ML Inference:** `tpie/{realtime.py, risk/engine.py, dukascopy.py, mt5_data.py, features/*}` (Astro/Gann/Cycle/ML ladder E produced NULL incremental edge).
- **Scripts — Active Operational (`scripts/copilot_*.py`, `build_lab_tape.py`, `run_copilot_sim.py`, `backup_phase1.py`, `run_phase1_tests.py`):** 14 active entrypoints.
- **Scripts — Frozen/Closed Hypothesis & Pre-Harden Studies (`scripts/*_v1.py`, `lunar_*`, `mercury_*`, `sun_mars_*`, `asia_*`, `locked_rule*`, `january_*`, `01_ingest.py`..`08_backtest.py`):** 60+ historical research scripts — **must NOT be promoted to live features or re-run to retune TEST**.
- **Interim Web Prototype (`server.js`, `web/`):** 26 files — interim JS port to be retired/superseded by FastAPI + React target architecture.

---

## 3. Exhaustive Python Function & Class Inventory

### `src/xaucopilot/`
- `config.py`: `db_path`, `schema_path`, `ensure_data_dir`
- `db/repo.py`: `connect`, `init_db`, `set_meta`, `get_meta`, `upsert_bars`, `bar_count`, `latest_bar`
- `decision/engine_v3.py`: `_m5_trigger`, `loc_near_low`, `loc_near_high`, `_zone`, `compute_decision`, `format_action_card_id`
- `decision/live.py`: `build_live_decision`
- `decision/observe.py`: `_wib_now`, `_wib_clock`, `format_heartbeat`, `format_desk_terminal`, `load_latest_decision`, `list_live_feed`
- `lifecycle/gate.py`: `_now`, `_parse`, `_wib_date`, `_round_half`, `opportunity_id`, `is_strong_trend`, `_load_map_strength`, `_read`, `_write`, `_roll_day`, `snapshot`, `note_open`, `note_exit`, `_zone_still_active`, `_zones_overlap`, `classify_block`, `block_reason`, `apply_lifecycle`
- `tpie/data.py`: `load_tf`, `resolve_symbol`, `load_market`
- `tpie/thesis_h4.py`: `_ema`, `evaluate_h4`
- `tpie/warning_h1.py`: `evaluate_h1`
- `tpie/location_m15.py`: `evaluate_m15`
- `tpie/behavior_warn.py`: `load_trader_profile`, `evaluate_behavior`
- `tpie/state_machine.py`: `decide`
- `tpie/engine.py`: `_meta_float`, `build_snapshot`, `morning_brief`
- `analyst/character.py`: `_atr_percentile`, `evaluate_character`
- `analyst/fibonacci.py`: `_swing_impulse`, `evaluate_fib`
- `analyst/snr.py`: `_pivots`, `_cluster`, `evaluate_snr`
- `analyst/astro_context.py`: `evaluate_astro_context`
- `analyst/engine.py`: `build_market_map`, `format_market_map`
- `memory/trader_memory.py`: `memory_context`, `save_profile`
- `journal/store.py`: `migrate_journal`, `insert_journal`, `list_journal`, `violation_stats`
- `collect/mt5_poller.py`: `mt5_tf`, `fetch_tf`, `fetch_all_tfs`
- `collect/mt5_poll_loop.py`: `poll_once`, `run_loop`, `main`
- `collect/validate_feed.py`: `_expected_delta`, `_gap_stats`, `run_validation`, `write_markdown`, `main`
- `agent/costs.py`: `estimate_spread_usd`, `fill_prices`, `compute_results`, `categorize_trade`
- `agent/exit_engine.py`: `points_to_price`, `price_to_points`, `favorable_points`, `equity_phase`, `resolve_exit_personality`, `evaluate_exit`
- `agent/mt5_demo.py`: `class LiveAccountForbidden`, `assert_demo_account`, `get_tick`, `_filling_modes`, `_normalize_sl`, `_find_position`, `market_order`, `close_position_by_ticket`, `get_account_balance`, `sync_open_from_mt5`
- `agent/log_store.py`: `_now`, `_j`, `ensure_agent_tables`, `log_event`, `get_open_trade`, `close_orphan_paper_trades`, `insert_trade`, `update_trade`, `close_trade`, `touch_excursions`, `record_equity`, `list_trades`, `list_events`, `eval_summary`
- `agent/journal_format.py`: `format_trade_journal`
- `agent/snapshot_chart.py`: `_snap_dir`, `save_trade_snapshot`
- `agent/simulator.py`: `_current_balance`, `_market_character_hint`, `_remember_exit`, `_broker_close`, `json_dumps_safe`, `_price`, `_intended_sl`, `_ctx`, `format_agent_desk`, `_open_sim_or_demo`, `agent_step`
- `lab/tape.py`: `load_usable_m1`, `resample_closed`, `write_tape`
- `lab/store.py`: `connect`, `_now`, `_num`, `open_case`, `save_results`
- `lab/replay.py`: `_load`, `tape_bounds`, `snap_m5`, `bars_asof`, `history_asof`, `frames_asof`, `decide`, `day_plans`, `suggest_scalp`, `future_m5`, `score_plan`, `_hit`, `_brief_fib`, `_brief_snr`, `lab_dir`
- `lab/sim_stats.py`: `_asof`, `joined_features`, `_build_features`, `signal_frame`, `simulate_taken`, `summarize`, `write_sim`
- `app/tv_chart.py`: `render_chart`
- `app/streamlit_app.py`: `_auto_refresh`, `page_action_card`, `page_live_feed`, `page_daily_map`, `page_agent_desk`, `_expected_password`, `require_login`, `page_radar`, `page_memory`, `page_journal`, `main`
- `app/lab_app.py`: `configure_page`, `_wib_to_utc_naive`, `_unix`, `_markers`, `_active_copilot`, `_price_lines`, `_map_lines`, `_show_copilot`, `_load_sim`, `_monitor_trades`, `_tape_dates`, `_clip_wib`, `_sim_panel`, `render`, `_f`, `main`
- `app/persona_lab_panel.py`: `_tape_dates`, `_bucket`, `_persona_result`, `render_persona_lab`

### `src/strategies/personas/`
- `__init__.py`: `get_persona`
- `base_persona.py`: `class PersonaDecision`, `class BasePersona(decide)`
- `adjie_persona.py`: `class AdjieCopilotPersona(decide)`
- `franz_config.py`: `class HandgunConfig`, `class SniperConfig`, `class FranzConfig(to_dict)`
- `franz_regime.py`: `_oscillation_score`, `detect_regime`
- `franz_weapon.py`: `select_weapon`
- `franz_pattern.py`: `atr`, `detect_extreme`, `detect_market_shake`, `detect_final_push`
- `franz_score.py`: `compute_confidence`
- `franz_lifecycle.py`: `compute_m1_atr`, `resolve_dynamic_window`, `validate_m1_reaction`
- `franz_persona.py`: `class FranzPersona(__init__, decide, _resolve_bias, _risk_zones, _resolve_action)`
- `franz_report.py`: `_drawdown_net_r`, `_bucket_verdict`, `_bucket_stats`, `build_report`
- `capital_sim.py`: `simulate_capital`, `_build_regime_attribution`, `simulate_monte_carlo`, `_empty_capital_result`
- `comparison.py`: `compare_personas`
- `mtf_data.py`: `_resample_right`, `_synthetic_full`, `_asof_slice`, `frames_mtf`
- `runner.py`: `run_replay`, `_build_unfilled_record`

### `src/tpie/`
- `cli.py`: `_read_table`, `_print_frame_summary`, `cmd_ingest`, `cmd_fetch_dukascopy`, `cmd_fetch_mt5`, `cmd_features`, `cmd_enrich_astro`, `cmd_label`, `cmd_policy_grid`, `cmd_expectancy_map`, `cmd_barrier_proof`, `cmd_build`, `cmd_label_grid`, `cmd_ablation`, `cmd_walk_forward`, `cmd_shuffle_test`, `cmd_analyze`, `cmd_realtime`, `cmd_backtest`, `cmd_research`, `cmd_journal`, `build_parser`, `main`
- `pipeline.py`: `read_ohlcv`, `write_frame`, `build_dataset`, `reality_gates`, `parse_families`
- `validate.py`: `validate_ohlcv`
- `schema.py`: `class DatasetSchema(all_static_columns)`
- `splits.py`: `resolve_split_bounds`
- `utils.py`: `angular_distance`, `distance_to_aspect`, `true_range`, `atr`, `ema`, `rsi`, `load_config`
- `logging_util.py`: `ts`, `log`, `log_block`, `write_json`
- `dukascopy.py`: `_day_url`, `_decode_m1_bi5`, `_fetch_day`, `resample_m1_to_m15`, `fetch_xauusd_m15`
- `mt5_data.py`: `_import_mt5`, `init_mt5`, `shutdown_mt5`, `resolve_symbol`, `rates_to_df`, `fetch_m15_history`, `fetch_m15_latest`
- `features/__init__.py`: `build_feature_matrix`
- `features/price.py`: `_macd`, `_adx`, `add_technical_features`
- `features/fibonacci.py`: `add_fibonacci_features`
- `features/cycle.py`: `add_cycle_features`
- `features/gann.py`: `add_gann_features`
- `features/time_features.py`: `add_time_features`
- `features/astro.py`: `_load_swe`, `_longitude_at`, `_compute_planet_frame_swe`, `_compute_planet_frame_skyfield`, `compute_planet_frame`, `add_aspect_features`, `add_orb_flags`, `add_astro_features`, `has_astro_columns`, `shuffle_astro_block`
- `labels/reversal.py`: `_first_touch_dir`, `add_reversal_labels`
- `labels/barrier.py`: `_side_short`, `_scan_barriers_v1`, `_scan_barriers_v2`, `_scan_barriers`, `add_barrier_labels`
- `label_grid.py`: `load_label_grid_config`, `_label_stats`, `_passes_constraints`, `select_winner`, `run_label_grid`, `apply_recommended_label`
- `policy_grid.py`: `load_policy_grid_config`, `_eligible`, `select_policy`, `run_policy_grid`, `run_barrier_proof_pass`
- `expectancy_map.py`: `load_expectancy_config`, `_mask_stratum`, `_summarize_r`, `run_expectancy_map`
- `backtest.py`: `load_best_model`, `_session_ok`, `_min_fib_dist`, `_simulate`, `_summarize`, `run_backtest`, `print_backtest_report`
- `analyze.py`: `_pct`, `analyze_ablation`, `analyze_walk_forward`, `analyze_backtest`, `_compare_to_previous_runs`, `print_simple_report`
- `research.py`: `_read_table`, `run_research_pass`
- `experiment_log.py`: `_now_stamp`, `_git_hash`, `_file_sha256`, `start_run`, `latest_run_dir`, `save_artifact`, `write_metrics`, `append_note`, `finalize_run`, `list_runs`, `print_journal`
- `risk/engine.py`: `size_from_probability`
- `realtime.py`: `_load_model`, `_append_file_log`, `format_snapshot`, `run_realtime`
- **MISSING (`models/`):** `run_ablation`, `walk_forward`, `chronological_split`, `apply_label_horizon_purge`, `summarize_walk_forward` (excluded by `.gitignore`).
