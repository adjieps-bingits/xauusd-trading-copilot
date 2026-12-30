# REACT API CONTRACT — FastAPI `/api/v1` Specification

**Phase:** 0 — API Contract Proposal  
**Status:** PROPOSAL FOR SUPERVISOR APPROVAL  
**Backend Stack:** Python 3.11+, FastAPI, Pydantic v2, Uvicorn, Existing SQLite Repositories (`copilot.db`, `lab.db`)

---

## 1. Global API Conventions

- **Base Path:** `/api/v1`
- **Auth:** HMAC-signed `HttpOnly; SameSite=Lax` cookie (`copilot_session`) **or** `Authorization: Bearer <token>`. Required on all endpoints except `GET /api/v1/health` and `POST /api/v1/auth/login`.
- **Method Hygiene:**
  - `GET` endpoints are **strictly read-only** (never write snapshots, trigger orders, or mutate DB state).
  - State mutations, live recalculations, manual position/flag updates, reveals, and background compute jobs use `POST` / `PUT`.
- **Timezone:** All timestamps serialized in UTC ISO-8601 (`ts_utc`) alongside Asia/Jakarta WIB display strings (`ts_wib`) matching `xaucopilot.config.WIB`.
- **Standard Error Envelope:**
```json
{
  "ok": false,
  "error": {
    "code": "VALIDATION_ERROR | UNAUTHORIZED | LIVE_ACCOUNT_FORBIDDEN | TAPE_MISSING | FUTURE_BAR_LOCKED | JOB_NOT_FOUND",
    "message": "Human-readable explanation",
    "detail": {}
  }
}
```

---

## 2. Authentication & System Endpoints

| Method | Path | Purpose | Backing Python |
|---|---|---|---|
| `GET` | `/api/v1/health` | Process liveness, DB connectivity, MT5 availability, tape availability | `db/repo.py`, `lab/replay.py` |
| `POST` | `/api/v1/auth/login` | Validate `password` against `COPILOT_UI_PASSWORD` / secrets; issue session | Replaces `streamlit_app.py:require_login` |
| `POST` | `/api/v1/auth/logout` | Clear session cookie | New |
| `GET` | `/api/v1/auth/me` | Return authenticated flag & role | New |
| `GET` | `/api/v1/system/config` | Read-only runtime constants (`cooldown`, `daily_cap=6`, `scalp_points=150`, `symbol_candidates`, `trade_mode_policy="DEMO_ONLY"`) | `xaucopilot/config.py`, `lifecycle/gate.py`, `exit_engine.py` |
| `GET` | `/api/v1/system/data-status` | Row counts per TF in `copilot.db:bars`, last poll UTC/WIB, `lab.db` case counts, Parquet tape bounds | `db/repo.py`, `lab/replay.py:tape_bounds` |
| `POST` | `/api/v1/system/validate-feed` | Run MT5 feed validation (returns structured `503 MT5_UNAVAILABLE` on Linux/Cloud) | `collect/validate_feed.py:run_validation` |
| `POST` | `/api/v1/system/backup` | Trigger snapshot of `copilot.db`, `lab.db`, `exports/`, `journal.jsonl`, `trade_snapshots/` | `copilot_agent_export.py` + `backup_phase1.py` |
| `GET` | `/api/v1/system/backups` | List available backups with size & timestamp | New |
| `GET` | `/api/v1/system/backups/{backup_id}/download` | Stream zip archive (scrubbed of any secrets/passwords) | New |

---

## 3. Live Intelligence Endpoints (`copilot.db` Only)

| Method | Path | Polling | Purpose & Backing Python |
|---|---|---|---|
| `GET` | `/api/v1/live/decision` | 5–10s | Latest Action Card (`load_latest_decision()`): `action`, `label_action_id`, `setup_score` (explicitly labeled `"checklist_completeness_not_win_probability"`), `score_parts`, `h4/h1/m15/trigger`, `zone`, `reasons_id`, `plan_id`, `lifecycle` block info |
| `POST` | `/api/v1/live/decision/evaluate` | On-demand | Recompute `build_live_decision(has_open_position=...)` explicitly on latest `bars` (never triggers order) |
| `GET` | `/api/v1/live/candles?tf=M5&limit=250` | 10s | Read `bars` from `copilot.db` (`tpie/data.py:load_tf`) for Lightweight Charts |
| `GET` | `/api/v1/live/market-map` | 15–30s | Read/compute `analyst/engine.py:build_market_map()` (`character`, `aggression`, `plan_mix`, `fibonacci`, `snr`, `astro_context` with `trigger_allowed: false`) |
| `GET` | `/api/v1/live/feed?limit=40` | 10s | Read recent `snapshots` rows via `decision/observe.py:list_live_feed(limit)` |
| `GET` | `/api/v1/live/lifecycle` | 5–10s | Read `lifecycle/gate.py:snapshot()` + `opens_today`, `daily_cap=6`, `cooldown_until`, `consumed` zones, `post_state`, `win_streak`, `loss_streak` |
| `GET` | `/api/v1/live/radar` | 15s | Phase 2 state machine (`tpie/engine.py:build_snapshot` + `morning_brief` format) |
| `POST` | `/api/v1/live/behavior-flags` | Mutation | Set `session_pnl_pct` and `big_win_flag` in `copilot.db:meta` (Phase 2/3 behavior override) |

### Key Pydantic Schema: `DecisionCardResponse`
```python
class ScorePartsDTO(BaseModel):
    h4: int
    h1: int
    m15: int
    m5: int
    structure: int
    penalty: int

class LifecycleStatusDTO(BaseModel):
    post_state: str
    opens_today: int
    daily_cap: int = 6
    cooldown_until: str | None = None
    cooldown_kind: str | None = None
    blocked: bool
    block_code: str | None = None
    block_reason: str | None = None
    win_streak: int
    loss_streak: int

class DecisionCardResponse(BaseModel):
    ts_utc: str
    ts_wib: str
    symbol: str
    price: float | None
    action: Literal["BUY_PLAN", "SELL_PLAN", "WAIT", "NO_TRADE", "HOLD"]
    label_action_id: str
    setup_score: int
    setup_score_disclaimer: str = "Kelengkapan checklist — bukan probabilitas menang"
    score_parts: ScorePartsDTO
    bias: str
    h4: dict
    h1: dict
    m15: dict
    trigger: dict
    zone: dict
    reasons_id: list[str]
    plan_id: list[str]
    blocks_add: bool
    lifecycle: LifecycleStatusDTO
```

---

## 4. Trading Operations & Execution Agent Endpoints

| Method | Path | Polling | Purpose & Backing Python |
|---|---|---|---|
| `GET` | `/api/v1/agent/status` | 5s | Open trade (`get_open_trade()`), current balance, equity, `eval_summary()`, Exit Engine v2 personality (`SURVIVAL`/`CUSHION`/`ATTACK`, `+150 pts` target, progress), active mode (`simulator`/`demo`), MT5 terminal status |
| `GET` | `/api/v1/agent/trades?limit=50&status=&mode=` | 15s | `log_store.py:list_trades(limit)` with cost/spread/gross R/net R/MFE/MAE/category A–E |
| `GET` | `/api/v1/agent/trades/{trade_id}` | On-demand | Single trade + rendered `journal_format.py:format_trade_journal()` |
| `GET` | `/api/v1/agent/trades/{trade_id}/snapshot/{kind}` | On-demand | Stream PNG (`entry` or `exit`) generated by `snapshot_chart.py` (`404` if absent) |
| `GET` | `/api/v1/agent/events?limit=80` | 10s | `log_store.py:list_events(limit)` |
| `GET` | `/api/v1/agent/equity?limit=500` | 30s | Read `agent_equity` table rows for equity & drawdown chart |
| `POST` | `/api/v1/agent/flatten` | Mutation | Body `{ "mode": "simulator" \| "demo", "confirm": true }`. In `demo` mode calls `assert_demo_account()` + `close_position_by_ticket()` (`LiveAccountForbidden` -> `403`); cleans orphan paper rows via `close_orphan_paper_trades()` / `force_flat_all()` |
| `GET` | `/api/v1/agent/export?format=csv\|json` | Download | Export `agent_trades` in CSV or JSON |

### Safety Invariants Enforced on Agent Routes
- **No direct `/api/v1/agent/order` arbitrary open endpoint:** Orders are opened solely by the live Python agent loop (`agent_step()`), enforcing `assert_demo_account()`, `sl is not None`, daily cap, and cooldown gates.
- **Any `--demo` check returning `trade_mode == 2` (REAL)** raises `LiveAccountForbidden` -> HTTP `403 LIVE_ACCOUNT_FORBIDDEN`.

---

## 5. Trader Memory & Journal Endpoints (`copilot.db`)

| Method | Path | Purpose & Backing Python |
|---|---|---|
| `GET` | `/api/v1/memory/profile` | Read `config/trader_profile.json` + `memory/trader_memory.py:memory_context()` + `journal/store.py:violation_stats()` |
| `PUT` | `/api/v1/memory/profile` | Validate and persist `config/trader_profile.json` via `save_profile()` |
| `GET` | `/api/v1/journal?limit=50` | `journal/store.py:list_journal(limit)` + `decision_history` summary |
| `POST` | `/api/v1/journal` | `journal/store.py:insert_journal(row)` (including `violate_sl`, `violate_add`, `boredom_entry`, `violate_revenge`, `violate_fomo`) |

---

## 6. Trading Lab & Persona Lab Endpoints (`lab.db` + Parquet)

### 6.1 Causal Historical Replay (Strict Zero-Leak Contract)
| Method | Path | Purpose & Backing Python |
|---|---|---|
| `GET` | `/api/v1/lab/tape/bounds` | Return `{ available, start_utc, end_utc, start_wib, end_wib, counts, source }` from `lab/replay.py:tape_bounds()` |
| `GET` | `/api/v1/lab/replay/frames?cursor_utc=...&tf=M5` | Return OHLC bars **strictly `<= snap_m5(cursor_utc)`** + brief Fib/SNR context via `replay.py:frames_asof`, `_brief_fib`, `_brief_snr`. **NEVER returns future bars.** |
| `POST` | `/api/v1/lab/replay/preview` | Allowed **only** when `mode == "adjie_with_copilot"`; computes `replay.py:day_plans(cursor)` (`compute_decision` + `suggest_scalp`). Returns `403` if caller requests preview for an unrevealed `adjie_vs_copilot` session before human lock |
| `POST` | `/api/v1/lab/replay/sessions` | Lock human prediction + immutable Copilot snapshot into `lab.db` via `lab/store.py:open_case()`. Returns `{ session_id, status: "LOCKED", copilot_decision }` |
| `POST` | `/api/v1/lab/replay/sessions/{session_id}/reveal` | Body `{ horizon_bars: 12, lesson: str }`. Validates session exists (`status == "LOCKED"`), loads `future_m5(cursor, horizon_bars)`, scores both plans via `score_plan()` (SL-first tie-break), saves to `case_results` (`save_results()`), sets `status = "REVEALED"`, and returns `future_bars`, `human_result`, `copilot_result` |
| `GET` | `/api/v1/lab/cases?limit=50` | Read joined `market_replay_sessions` + `human_predictions` + `copilot_predictions` + `case_results` from `lab.db` |

### 6.2 Full-Tape Monitor & Persona Lab (Async Background Jobs)
| Method | Path | Purpose & Backing Python |
|---|---|---|
| `GET` | `/api/v1/lab/monitor` | Read cached full-tape summary (`copilot_sim.json`) + explicit cost-model warning (`spread_deducted: bool`) |
| `POST` | `/api/v1/lab/simulations` | `202 Accepted` -> enqueue background job running `sim_stats.py:write_sim()` (with aligned spread config) |
| `POST` | `/api/v1/lab/persona-runs` | `202 Accepted` -> enqueue background job running `strategies/personas/runner.py:run_replay()` + `capital_sim.py:simulate_capital()` + `simulate_monte_carlo()` + `comparison.py:compare_personas()` |
| `GET` | `/api/v1/jobs/{job_id}` | Poll job progress (`PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`), `progress_pct`, `message`, and `result` payload |
| `POST` | `/api/v1/jobs/{job_id}/cancel` | Request cooperative cancellation of long-running simulation/pipeline job |

---

## 7. Research Center Endpoints (`experiments/` & `src/tpie/`)

| Method | Path | Purpose & Backing Python |
|---|---|---|
| `GET` | `/api/v1/research/experiments` | Parse `experiments/index.csv` + `experiments/STATUS.md` + `experiments/LATEST.txt` with `PRE-HARDEN / INVALID FOR EVIDENCE` classifications |
| `GET` | `/api/v1/research/experiments/{run_id}` | Read `REPORT.md`, `metrics.json`, `config_snapshot.yaml`, and artifact list under `experiments/{run_id}/` (with path-traversal validation) |
| `GET` | `/api/v1/research/findings` | Structured ledger from `docs/TPIE_v1_FINAL_FINDINGS.md`, `LUNAR_CHAPTER_CLOSED.md`, `config/locked_rule*.yaml`, and `analyst/astro_context.py` (`RESEARCH_NULL`, `H9/H12` candidate phenomenon disclaimer) |
| `GET` | `/api/v1/research/status` | Pipeline readiness check: dataset file presence (`raw`, `bronze`, `silver`, `gold`), `tpie.models` availability, locked config `experiment.yaml` summary |
| `POST` | `/api/v1/research/jobs/{stage}` | Optional async job trigger (`validate`, `build`, `label`) when prerequisites exist; **blocks** auto-retune on consumed TEST rules (`locked_rule_v2: TEST_FAIL_DO_NOT_DEPLOY`) |
