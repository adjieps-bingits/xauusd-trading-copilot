# XAUUSD Trading Intelligence Platform v1 — Architecture Proposal

**Status:** SPV REVIEW · **NO CODE** until roadmap approved  
**Date:** 2026-09-14  
**Role of this doc:** architecture lock, not a strategy claim  

Product is **not** a signal bot and **not** a holy grail.  
It is a **Trading Operating System** with two runtimes that share one decision brain.

---

## One sentence

Live Copilot decides in the present. Trading Lab replays the past without peeking. Both write a personal edge database so the system stops repeating the same mistake.

---

## PART 1 — Current system

### Modules that exist

| Module | Location | What it does |
|--------|----------|----------------|
| MT5 collector | `collect/mt5_poller.py`, `mt5_poll_loop.py` | Poll M5/M15/H1/H4 into SQLite `bars` |
| Live loop | `scripts/copilot_live_loop.py` | Heart + desk print + agent step (~60s) |
| Decision engine v3 | `decision/engine_v3.py` | BUY_PLAN / SELL_PLAN / WAIT / NO_TRADE / HOLD |
| Market Analyst | `analyst/*` | Character, Fib area, SNR map, astro **context only** |
| Execution agent | `agent/simulator.py`, `mt5_demo.py` | Paper or DEMO order (LIVE blocked) |
| Exit engine v2 | `agent/exit_engine.py` | Survival: +150 points full close. Attack: 50% then runner |
| Dashboard | `app/streamlit_app.py` | Action card, Daily Map, Live Feed, Agent Desk, Journal |
| Journal | `journal/store.py` + `agent_trades` | Human journal + agent eval logs |
| Memory | `memory/trader_memory.py` | Profile warnings; big-win only if **manual** flag / session PnL meta |

Research history (TPIE chapter) is a **separate** M15 corpus (Dukascopy M1→M15 / MT5 M15). It is **not** the live Copilot DB.

### Feature status

| Feature | Status | Note |
|---------|--------|------|
| Live MT5 feed M5–H4 | STABLE | Needs terminal open |
| Decision v3 checklist | STABLE | Score ≥ 70 + pullback + M5 trigger |
| SL on open | STABLE | Missing SL rejected |
| DEMO gate (no LIVE) | STABLE | `trade_mode` check |
| TP pencopet bot-watched | STABLE | Not pre-set on MT5 ticket |
| Analyst map | STABLE as display | **Does not gate orders** |
| Agent journal / export | STABLE as log | Not used as a decision input |
| Decision lifecycle | **MISSING** | Flat after TP = eligible again next cycle |
| Anti-overtrade | **MISSING** | No cooldown, daily cap, zone lock |
| Post-profit memory | **MISSING** | Agent TP does not set PROTECT/WAIT |
| Trade history → next decision | **MISSING** | History is written, not read |
| Opportunity ID | **MISSING** | Same zone can be harvested repeatedly |
| Hidden-future replay | **MISSING** | Lab does not exist |
| Human vs copilot cases | **MISSING** | |
| VPS-independent backup | **WEAK** | SQLite sits on VPS; no sync contract |

### What is stable vs weak

**Stable:** data path, permission≠entry checklist, one position, SL, demo-only orders, verbose desk, eval logs.

**Weak:** after exit the brain resets to “no position + snapshot still green.” That is the BUY→TP→BUY loop. It is designed behavior, not a random bug. See prior audit: lifecycle gap.

---

## PART 2 — Platform concept

```text
                    DATA LAYER
         (M5 backbone Lab + live MT5 bars)
                         |
          ------------------------------
          |                            |
    LIVE COPILOT                  TRADING LAB
    now, one shot                 past, no peek
          |                            |
          --------------+---------------
                        |
              PERSONAL EDGE DATABASE
         (what you did vs what copilot did
          vs what price actually did)
```

### How they connect

| Shared | Not shared |
|--------|------------|
| Same decision function (`compute_decision`) | Lab never calls `order_send` |
| Same exit rules (eval only in Lab) | Lab hides bars after the cursor |
| Same spread model (~0.20–0.30) | Live may use broker fill |
| Same journal schema family | Lab rows tagged `source=lab` |

Live writes “what we did with real demo fills.”  
Lab writes “what we would have thought if we could not see the future.”  
Edge DB compares them. Neither side is a profit claim.

**Rule:** Lab must import the live decision function. A second brain is forbidden.

---

## PART 3 — Trading Lab v1 design

### Purpose

Train the trader and evaluate the copilot. Not to discover a new indicator.

### Workflow

1. User picks symbol `XAUUSD`, date, start time, replay grain **M5** (scalp default).
2. Engine loads history **up to and including** the as-of bar only.
3. Future OHLC is not passed to UI or decision code.
4. User submits **human prediction** before reveal:
   - direction BUY / SELL / WAIT
   - character TREND / RANGE / REVERSAL
   - entry, SL, TP (optional if WAIT)
   - reason, confidence (subjective 1–5, **not** a win probability model)
5. Copilot runs the **same** live decision + analyst map on the truncated frame:
   - bias, reasons H4/H1/M15/M5, suggested entry/SL/TP logic (pencopet 150 points if scalp)
6. Next bar(s) unlock. Outcome is scored against the **pre-committed** plans (TP/SL/manual), not a rewritten story.
7. Persist case. Optional lesson text.

### Leak controls (non-negotiable)

- Query: `ts <= cursor`. No “limit N from the end of the file.”
- Charts: only bars `<= cursor`.
- Copilot snapshot stored **before** next-bar reveal (immutable row).
- Human row also immutable after submit.
- Tests must fail if a function reads `iloc[-1]` from a frame that includes future.

### Modes (priority)

1. **Scalp** — step M5, context from resampled M15/H1/H4. **Build this first.**
2. Intraday — step M15, later.
3. Swing — step H1, later.

---

## PART 4 — Data requirement

### Today

| Store | Grain | Use |
|-------|-------|-----|
| Research parquet | M15 (from M1 dukascopy) | Closed research chapter |
| Copilot `bars` | Native M5, M15, H1, H4 from MT5 | Live only, short lookback |

Live already has M5. Lab cannot honestly replay scalp entry from M15-only bars.

### Recommendation: **M5 backbone for Lab**

Raw store: **M5**. Derive M15, H1, H4 by resampling completed bars only (right-labeled, drop incomplete bucket).

| | M15 only | M5 backbone |
|--|----------|-------------|
| Matches research corpus | Yes | Need a bridge, not a rewrite of old papers |
| Scalp replay | **Cannot** see M5 trigger | Yes |
| H4/H1 consistency | Native or resample | One clock, no broker-TF mismatch |
| Volume / storage | Smaller | ~3× M15 rows; still modest for years of one symbol |
| Leak risk | Lower temptation to “guess” trigger | Higher if resample uses the forming bar — **must close the bucket** |

**Final:** Lab = M5 backbone + resample. Live may keep native MT5 TF reads for now, but decision inputs in Lab must come from resample so “what copilot would have said” is reproducible. Later, optionally align live to the same resample so Live and Lab cannot drift.

Do **not** reopen Dukascopy research fishing. Use history only as a replay tape.

Acquisition: MT5 history export of M5 (years), stored outside the hot live DB if needed (`data/lab/xauusd_m5.parquet`).

---

## PART 5 — Database design (Lab)

Separate file recommended: `data/lab/lab.db` so a Lab wipe cannot corrupt live `copilot.db`.

### `market_replay_sessions`

`id`, `symbol`, `grain` (M5), `mode` (scalp|intraday|swing), `start_ts`, `cursor_ts`, `end_ts`, `status`, `created_at`

### `human_predictions`

`id`, `session_id`, `asof_ts` (cursor when submitted),  
`direction`, `character`, `entry`, `sl`, `tp`, `reason`, `confidence_1_5`,  
`h4_note`, `h1_note`, `m15_note`, `m5_note` (optional free text),  
`created_at` — **immutable**

### `copilot_predictions`

`id`, `session_id`, `asof_ts`,  
`action` (BUY_PLAN/SELL/WAIT/NO_TRADE), `setup_score`, `bias`,  
`h4`, `h1`, `m15`, `m5_trigger`, `reasons_json`, `score_parts_json`,  
`suggested_entry`, `suggested_sl`, `tp_logic`, `character`, `aggression`,  
`decision_json` — **immutable**, written before reveal

### `trade_simulations`

`id`, `session_id`, `actor` (human|copilot|agent_rule),  
`side`, `entry`, `sl`, `tp`, `lot`, `spread_usd`,  
`exit_ts`, `exit_price`, `exit_reason` (TP_SCALP|SL_HIT|MANUAL|THESIS),  
`result_points`, `result_gross_r`, `result_net_r`, `balance_after`,  
`mae_points`, `mfe_points`

### `journal_entries` (lab)

`id`, `session_id`, `asof_ts`, `lesson`, `mistake_tag`  
(overtrade, early_exit, late_entry, ignored_wait, chased, spread_eaten)

### `learning_patterns`

Aggregates, not a model trainer in v1:  
`pattern_key` (e.g. `human_BUY_copilot_WAIT_outcome_up`), `n`, `notes`  
Filled by a batch job. **No online learning that changes live thresholds.**

### Outcome fields (required on case close)

`price_path_summary`, `hit_tp` 0/1, `hit_sl` 0/1, `pnl_net`, `lesson`

Live `agent_trades` stays the demo-fill log. Do not overload it with replay fiction.

---

## PART 6 — Simulation engine

**Input (defaults, not a profit target):**

- Balance $100
- Lot 0.01 fixed (no auto lot-up in v1)
- Spread 0.25 USD (range 0.20–0.30 sensitivity later, fixed first)
- Point lock: 1 point = 0.01 price; scalp TP = 150 points = 1.50 price
- SL from decision invalidation; reject if SL missing

**Process:** walk cursor; if actor says directional plan and flat, open; each new bar checks SL then TP then thesis flatten. Same priority as Exit Engine v2.

**Output:** equity curve, trade list, max DD (R and $), winrate, avg R **net of spread**, trade count, time-in-market.

**Priority:** scalping mode only in first cut. Intraday/swing = same engine, coarser step, later.

**Not in v1 sim:** martingale, grid, auto ADD, ML sizing, “target $5000.”

---

## PART 7 — Human vs Copilot analytics

A case is comparable only if both predictions exist at the **same** `asof_ts`.

Example labels (descriptive, not strategy):

| Human | Copilot | Path after N bars | Tag |
|-------|---------|-------------------|-----|
| BUY | WAIT | continued up without SL | Copilot conservative |
| BUY | BUY | SL hit | Shared wrong context |
| WAIT | BUY | SL hit | Copilot aggressive |
| WAIT | WAIT | chop | Agreement, correct inactivity |

### Metrics (report, do not optimize)

- Human directional accuracy vs a **pre-registered** horizon (e.g. next 12 M5 bars: sign of close-to-close) — crude, disclose it
- Copilot accuracy on the same horizon, **only when action is BUY_PLAN/SELL_PLAN** (WAIT is scored as “no directional claim”)
- Agreement rate
- Conditional table: character × location × who was right
- Worst setup = highest count of joint losses
- Best setup = highest count of joint non-losses **and** adequate n (minimum n before display, e.g. 30)

Do not rank a “winner personality” on n &lt; 30.

---

## PART 8 — Position of engines (TPIE-safe)

| Engine | Role | Allowed as |
|--------|------|------------|
| H4 thesis / H1 warning / M15 location / M5 trigger | Permission + timing | **Decision** |
| Setup score | Completeness of checklist | **Not** win probability |
| Market character | Map of day type | Context now; gate only after lifecycle exists |
| SNR | Location | Area, not bounce prophecy |
| Fibonacci | Location | Area, not trigger |
| Trade memory / post-win | Behavior lock | **Must** become a live gate (Phase 1) |
| Pressure / compression | Research: fatter range after compression, **not** direction | Optional context flag only. Never BUY |
| Harmonic patterns | Not validated here | **Out of Lab v1.** Do not add in Phase 4 until a pre-registered null test exists |
| Astro / lunar / cycle | Research NULL as predictor | Context card “do not trigger” or omit |
| Indicator soup (RSI/MACD/…) | Rejected | Out |

Phase 4 in the user brief lists harmonic and a “pressure engine.”  
**Adjusted recommendation:** pressure = optional context inherited from compression research. Harmonic = **not scheduled** until someone writes a frozen hypothesis. Otherwise we rebuild the soup we already buried.

---

## PART 9 — VPS resiliency

Nevacloud outage = live loop dies. That must not erase the learning set.

| Control | Spec |
|---------|------|
| Canonical copy | Lab parquet + `lab.db` also on laptop path in this repo’s `data/` (gitignored) |
| Export job | Daily `copilot_agent_export` + copy `copilot.db` to `data/backups/YYYYMMDD/` |
| Journal sync | JSONL append-only `data/backups/journal.jsonl` written on every agent close and every lab submit |
| Snapshots | `trade_snapshots/*.png` included in the backup folder |
| Restore | Documented: copy backup DB, do not rely on VPS disk |
| Live continues | If VPS is down, Lab can still run **locally** on exported history |

Do not put broker passwords or UI secrets in the backup commit.

---

## PART 10 — Roadmap (implementation order)

### PHASE 1 — Lifecycle (do this before Lab UI)

Goal: stop BUY→TP→BUY on the same opportunity.

SPV lock 2026-09-14 (code: `src/xaucopilot/lifecycle/gate.py`):

- After TP: **45 menit** normal, **15 menit** if strong trend (trending + aggression ≥ 4 + ATR high). Win streak ≥ 3 forces 45 menit.
- After SL: 15 menit anti-revenge. Zone tetap consumed.
- Opportunity ID = tanggal WIB + sisi + zona (bulat 0.5). Harga masih di zona yang sama = bukan setup baru.
- Memory dibaca keputusan: last side, exit reason, R, MFE/MAE, streak, opens today.
- Cap harian: **6** entry terarah.

Files later: new `src/xaucopilot/lifecycle/`, wire `decision/engine_v3.py` + `agent/simulator.py`.

### PHASE 2 — Trading Lab core

Replay cursor, hidden future, human form, copilot snapshot, case journal.  
No order_send. Scalp grain only.

### PHASE 3 — Simulation

$100 / 0.01 / spread 0.25, equity curve, net R. Human plan and copilot plan as separate actors.

### PHASE 4 — Analysis deepening

SNR + Fib **inside** the replay card (already exist; show them, don’t new-signal them).  
Pressure = context flag only.  
Harmonic = not in this phase unless a new frozen test is approved.

---

## Final output

### 1. Architecture

Two products, one brain, one edge DB. Live executes (demo). Lab remembers without peeking. Lifecycle gate sits **above** the checklist so a green snapshot cannot immediately re-enter.

### 2. Folders to create (when approved)

```text
docs/XAUUSD_TRADING_INTELLIGENCE_PLATFORM_v1.md   (this file)
src/xaucopilot/lifecycle/          # Phase 1
src/xaucopilot/lab/replay.py       # Phase 2
src/xaucopilot/lab/schema.sql
src/xaucopilot/lab/simulate.py     # Phase 3
scripts/copilot_lab.py
scripts/copilot_backup.py          # Phase 1 or 2, cheap, do early
data/lab/                          # gitignored
data/backups/                      # gitignored
```

Do not fork `engine_v3` into a lab-only copy.

### 3. Design risks

- Building Lab while the live loop still overtrades → garbage comparison (“copilot always BUY”).
- Future leak via loading the full frame then slicing in the UI only.
- Live native H4 vs Lab resampled H4 disagree → false “copilot changed its mind.”
- Optimizing cooldown length on the same January tape (overfit). Lock the number before looking at results.
- Treating Lab winrate as expectancy. It is a training score under a toy fill model.
- Scope creep into harmonic/astro.

### 4. Implementation priority

1. Lifecycle + backup export  
2. Lab replay + dual prediction  
3. Simulation report  
4. Location context in the lab card (Fib/SNR already built)  

### 5. Do not

- Add indicators to “fix” overtrading  
- Auto-order from Lab  
- Claim a path from $100 to a dollar target  
- Publish win probability  
- Reopen astro/cycle as a trigger  
- Change live thresholds to chase Lab scores  
- Code Phase 2 before Phase 1 is in demo and observed for several sessions  

---

## Approval gate

SPV **APPROVED Phase 1** (2026-09-14), dynamic cooldown included. Do not start Trading Lab until demo shows WAIT after TP instead of instant re-entry.

### SPV lock 2026-09-14 — two worlds, one brain

Do not mix these.

| | Live world | Research world |
|--|------------|----------------|
| Where | MT5 + Exness + VPS | Laptop only |
| Needs | Broker connection | Historical XAUUSD M5, replay, `data/lab/lab.db`, simulator |
| Job | Real-time demo execution and position management | Learn, replay, evaluate, personal edge |
| If VPS dies | Live stops | Lab keeps running |

Trading Lab v1: no `order_send`, no MT5 API, no VPS. Database stays `data/lab/lab.db`.

**One decision engine.** Lab imports the live `compute_decision`. Live reads the current bar. Lab reads history truncated at the cursor. A second brain (`logic A` live / `logic B` lab) is forbidden — results would not be comparable.

Do not code Phase 2 until Step 1 and Step 2 pass:

1. Local lifecycle test: BUY → TP → checklist still BUY must become `WAIT` / `BLOCK_COOLDOWN`, not BUY again.
2. Demo forward test for several sessions: entries/day, overtrade gone, not so scared that good opportunities die, opportunity gate not eating real pullbacks.
3. Only then build Lab v1: date/time/XAUUSD, replay H4/H1/M15/M5, human plan vs copilot plan from the same engine, reveal WIN/LOSS + lesson. No new indicators.

### Lab play modes — lock 2026-09-14

Same tape. Same `compute_decision`. Not a second brain. No new indicators. Setup score stays checklist completeness, not a win probability.

| Mode | Status | Who sees analysis when |
|------|--------|------------------------|
| **Adjie vs Copilot** | built, local, selectable | Adjie locks BUY/SELL/WAIT, entry, SL, TP first. Copilot card appears only after lock. Then reveal. |
| **Adjie with Copilot** | built, local, selectable | As soon as the cursor is opened, copilot shows the full read: H4/H1/M15/M5, trend/character, location, reasons, setup score. Adjie then chooses buy or sell, TP, and SL. |
