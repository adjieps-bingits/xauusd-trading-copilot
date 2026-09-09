# Pre-registered hypothesis — REGIME_DISCOVERY_v1 (MRIE Phase 1)

Status: **NULL** (2026-09-09) — run `20260909_072449_regime_discovery_v1`  
emp_p=0.07; acc_valid≈0.268 < majority≈0.321. RANGE nearly empty under lock.  
Do not retune in place — new hyp lock if taxonomy changes.

## Locked claim

**Ex-post UTC trading days on XAUUSD can be labeled into a frozen set of regimes; a frozen ex-ante feature set (known at prior day close) predicts the next day’s regime better than chance under label-permutation nulls on the validation year.**

## Splits (FROZEN)

| Split | Dates |
|-------|--------|
| Discovery (train) | 2020-01-01 … 2024-12-31 |
| Validation | 2025-01-01 … 2025-12-31 |
| Holdout | 2026-01-01 … (descriptive only) |

Grain: **UTC calendar day** from M15 gold panel.

## Ex-post regime labels (FROZEN)

Daily: `O,H,L,C`, `atr_d` = mean M15 ATR that day.

```text
rng   = (H - L) / atr_d
signed = (C - O) / atr_d
eff   = |C - O| / max(H - L, eps)
```

Priority (first match wins):

1. **CHAOS** — `rng ≥ 2.5` AND `eff < 0.30`  
2. **REVERSAL** — `sign(C−O) ≠ sign(C_prev−O_prev)` AND `|signed| ≥ 1.0` AND `|signed_prev| ≥ 0.8`  
3. **TREND_BULL** — `signed ≥ 1.0` AND `eff ≥ 0.50`  
4. **TREND_BEAR** — `signed ≤ −1.0` AND `eff ≥ 0.50`  
5. **RANGE** — `rng < 1.25` AND `|signed| < 0.60`  
6. **MIXED** — else (excluded from primary accuracy; reported as share)

## Ex-ante features (FROZEN) — prior day only

At decision time for day `t`, only day `t−1` (and earlier) allowed:

- `prev_rng`, `prev_signed`, `prev_eff`  
- `prev_atr_pctile` (60d rank of `atr_d`)  
- `prev5_signed_sum` = sum of signed over t−5…t−1  
- `prev_trend_ema` = +1 if daily close EMA20 > EMA50 else −1 (daily closes)  
- `dow` = day-of-week of `t` (known at open; calendar)

No astrology / lunar / cycle shopping. No H9 filter in this hyp.

## Classifier (FROZEN)

- Multinomial **LogisticRegression** (`C=1.0`, `max_iter=2000`, `class_weight=balanced`)  
- Train on discovery rows with label ∈ {CHAOS, REVERSAL, TREND_BULL, TREND_BEAR, RANGE}  
- One-hot `dow`; standardize continuous features with train-set mean/std only  

## Primary test (FROZEN)

On **validation 2025** (MIXED excluded):

1. `acc_real` = accuracy  
2. Also report **balanced accuracy**  
3. Null: **N_NULL = 100**, seed=42 — shuffle **training labels**, refit, score valid; `emp_p = fraction(acc_null ≥ acc_real)`  
4. Pass **CANDIDATE** if `emp_p < 0.01` AND `acc_real > majority_baseline`  
5. **WEAK** if emp_p < 0.01 but balanced accuracy ≤ majority or year-unstable  
6. Else **NULL**

Holdout 2026: descriptive accuracy only (no retune).

## Secondary (report only)

- Confusion matrix valid  
- Label base rates by year  
- Mean `rng`/`signed` by label (sanity; partly by construction — not gate)

## Forbidden

- Changing label thresholds after peek  
- Feature/EMA period search  
- Entry/SL/TP rules in this script  
- Claiming Challenge readiness  

## Explicitly closed for this phase

TPIE celestial/time reopen; H13 retune.
