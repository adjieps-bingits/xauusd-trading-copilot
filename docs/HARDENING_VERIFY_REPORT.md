# Hardening verification report

Date: 2026-09-07  
Scope: static audit + tiny smoke only (no large research runs).  
Request: ChatGPT verify checklist before rebaseline.

---

## A. PASS

### 1. TEST LOCK — PASS (after harden)
- `run_ablation` selects best model from `split=="valid"` AUC only (`src/tpie/models/ablation.py`).
- Persisted meta includes `selection_split: valid` (`best_features.json`).
- Test metrics are still **computed for reporting** (allowed) but do not choose the saved model.
- `analyze_ablation` now reports “dikunci dari VALID” separately from test report-only.

### 2. XGBOOST EVAL_SET — PASS (walk-forward)
- `walk_forward` uses inner holdout from **end of train** only; fold-test is not passed to `fit_classifier` (`src/tpie/models/walk_forward.py`).
- Ablation uses VALID as `eval_set` (correct for fitting; not TEST).

### 3. LABEL PURGE — PASS (after fix in this verify pass)
- Horizon config: `horizon_bars: 16` = 16×M15 = 4h of **bars**.
- Purge now keeps row `i` only if `datetime[i+horizon] <= period_end` on the full series (**gap/weekend-aware**).
- WF uses `purge_bars` defaulting to label horizon between train and test.
- Tiny smoke: `scripts/smoke_purge.py`.

### 4. FEATURE LEAKAGE — PASS (with notes)
| Family | Verdict |
|--------|---------|
| technical (`price.py`) | Rolling/EMA/ATR on past+current bar — OK for decision at close `t`. |
| fibonacci | Swing high/low rolling including `t` — OK. |
| cycle | `shift(lag)` / `std().shift(1)` — OK. |
| gann | Price modulus + `idx % cycle` — OK (index rhythm; not future OHLC). |
| astrology | Ephemeris at timestamp `t` — OK if sky treated as exogenous at `t`. |
| Labels | Future high/low only in label module after features — OK. |

### 5. LABEL SEMANTICS — documented (see FAIL for ambiguity)
- Reference: `close[t]`.
- ATR: from technical features at `t` (Wilder-style in price features).
- Approach: sign(close[t]-close[t-approach]) with min ATR filter; flat→0.
- `y_reversal=1` if **opposing** approach side reaches `atr_multiple` within `t+1…t+H` (max excursion), else 0.
- Incomplete horizon → NaN (dropped in train).
- `first_touch` computed for aux / flat mode; main `y_reversal` path is **not** purely first-hit.

### 6. ENTRY TIMING — PASS (after fix in this verify pass)
- Was: enter at `close[i]` same bar as signal — lookahead risk.
- Now: signal at bar `i` close → entry at **`open[i+1]`**; management from `i+2`; `signal_time` recorded.

### 8 / journal history — PASS (partial)
- Runs append under `experiments/<id>/`; not overwritten.
- Config snapshot + notes + metrics + artifacts exist.

---

## B. FAIL / BUG (remaining or fixed-this-pass)

### FIXED this pass
1. **HIGH** — purge used wall-clock `16*15min` → wrong across weekends. **Fixed** to `datetime[i+h]`.
2. **CRITICAL** — backtest entry at signal close. **Fixed** to next open.

### STILL OPEN

1. **CRITICAL / BLOCKER — Label dual-hit semantics not locked**  
   - File: `src/tpie/labels/reversal.py`  
   - If UP and DOWN both reach threshold in horizon, `y_reversal` can still be 1 whenever the **opposing** side’s max excursion hits — **not** “first hit only”, and **not** “exclude ambiguous”.  
   - Same-bar both hits: `first` can stay `0` (neither `<` wins).  
   - Proposed: lock Option A first-hit (with same-bar tie rule) **or** Option B exclude ambiguous — **before label grid / rebaseline**. Do not change silently mid-study.

2. **HIGH — Experiment reproducibility incomplete**  
   - File: `src/tpie/experiment_log.py`  
   - Missing: git commit / source hash, dataset hash, explicit seed, purge config echo, status enum.  
   - Proposed: extend `start_run`/`finalize_run` metadata; add `status` column.

3. **MEDIUM — Journal status taxonomy missing**  
   - No `VALID / INVALID / EXPLORATORY / SUPERSEDED / PRE-HARDEN`.  
   - Proposed: `experiments/STATUS.csv` + mark all runs before harden as `PRE-HARDEN / INVALID FOR EVIDENCE`.

4. **MEDIUM — research metrics still emphasize `best_auc_test`**  
   - File: `src/tpie/research.py`  
   - Selection is valid-locked, but journal field name can mislead.  
   - Proposed: write `best_auc_valid` + `best_auc_test_report_only`.

5. **MEDIUM — Ablation uses VALID both for early-eval and selection**  
   - Not TEST leakage, but valid is “burned” for model pick + XGB eval.  
   - Acceptable if we never retune on test; optional nested holdout later.

6. **LOW — Gann `idx % bars`**  
   - Depends on dataframe row index continuity after filters. Fine on full M15 chain; be careful if rows dropped upstream.

7. **LOW — Backtest realism**  
   - Fixed spread, SL-first on dual hit, no slippage distribution — baseline only (known).

---

## C. BLOCKER BEFORE REBASELINE

Must do before any “official” baseline / label-grid evidence:

1. **Lock label dual-hit rule** (first-hit vs exclude ambiguous) in config + code + docs — explicit, not silent.  
2. **Stamp pre-harden experiments** as `PRE-HARDEN / INVALID FOR EVIDENCE` (keep files).  
3. Prefer adding **repro metadata** (git hash, data hash, seed) before claiming locked baseline.  
4. Rename/clarify valid vs test AUC in journal fields.

Do **not** treat Model A as winner — only control after label grid on VALID.

---

## D. SAFE TO RUN?

### Partial — label rebuild + smoke OK; official rebaseline still wait for label-grid lock.

After **first_hit_v1** lock (2026-09-07 evening):
- YES: `scripts/smoke_*.py`, `python -m tpie label` (rebuild gold)
- YES next milestone: label-grid on VALID only (separate task)
- NO: treat Model A as final winner; NO open TEST for decisions; NO full trading optimize yet

Label dual-hit BLOCKER: **cleared** (Option A first-hit + same-bar exclude + neither exclude).


---

## Note for ChatGPT thread

Prior astrology pilot + all pre-harden trading grids remain on disk as history. They must be tagged **PRE-HARDEN / INVALID FOR EVIDENCE**, not deleted. After blockers above, next milestone = **label grid on VALID only** (not “baseline A final”).
