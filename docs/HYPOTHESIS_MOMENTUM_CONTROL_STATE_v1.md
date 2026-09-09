# Pre-registered — MOMENTUM_CONTROL_STATE_v1

Status: **NULL** (2026-09-09) — run `20260909_074308_momentum_control_state_v1`  
acc_valid≈0.341 < majority DECAY≈0.376; emp_p=0.31; FLIP precision≈0.27.  
Do not retune from Jan projection.

## Claim

**Conditional on a frozen BACKGROUND ENVIRONMENT being ON at H1 bar `t`, frozen observables at `t` predict the CONTROL STATE of the next 3 H1 bars (CONTINUE / DECAY / FLIP) better than (a) majority class, (b) simple persistence baseline, and (c) label-shuffle null on validation 2025.**

## Splits (FROZEN)

| Split | Use |
|-------|-----|
| Discovery 2020–2024 | Fit quantiles + train classifier |
| Validation 2025 | Primary gates |
| 2026 | Descriptive / sealed projection (incl. Jan 26–29 **after** eval) |

## Grain (FROZEN)

Build **H1** bars from M15 (OHLC first/max/min/last; `atr` = mean M15 ATR in hour).

## A — BACKGROUND ENVIRONMENT (FROZEN)

At H1 timestamp `t` (hour start):

```text
atr_pctile_t = percentile of atr_t vs prior 60 H1 atrs
h4_trend_t   = +1 if last completed H4 close > H4 EMA20 else −1
dir3_t       = sum_{k=0..2} (close[t-k]-open[t-k]) / atr[t-k]   # need t>=2
```

Discovery-only freeze:

```text
P70_ATR = 70th percentile of atr_pctile on discovery H1 rows with finite atr_pctile
```

```text
ENV_BULL = (atr_pctile_t >= P70_ATR) AND (h4_trend_t == +1) AND (dir3_t > 0)
ENV_BEAR = (atr_pctile_t >= P70_ATR) AND (h4_trend_t == −1) AND (dir3_t < 0)
ENV_ON   = ENV_BULL OR ENV_BEAR
env_dir  = +1 if ENV_BULL else −1 if ENV_BEAR
```

Rows with `ENV_ON == False` excluded from train/valid primary.

If discovery ENV_ON rate < 5% or > 80%, report pathology and **stop** (NULL_PATHOLOGY).

## B — FORWARD CONTROL TARGET (FROZEN)

Horizon **H = 3** H1 bars after `t` (uses `t+1…t+3` closes/opens; require bars exist).

```text
fwd_signed = (close[t+3] − close[t]) / atr[t]
path = sum_{i=1..3} |close[t+i] − close[t+i−1]| / atr[t]
fwd_eff = |fwd_signed| / max(path, 1e-12)
aligned = fwd_signed * env_dir
```

Discovery-only absolute locks (not Jan-tuned):

```text
CONTINUE = (aligned >= 0.50) AND (fwd_eff >= 0.35)
FLIP     = (aligned <= −0.50) AND (fwd_eff >= 0.35)
DECAY    = otherwise (among ENV_ON rows with finite forward)
```

If any class share on discovery ENV rows ∉ (5%, 85%), report pathology; if a class < 5%, verdict **NULL_PATHOLOGY** (do not redefine silently).

## C — FEATURES AT `t` (FROZEN) — no lookahead

1. `h1_signed` = (C−O)/atr  
2. `h1_eff` = |C−O|/(H−L)  
3. `signed_sum_3` = dir3_t  
4. `eff_mean_3` = mean h1_eff over t…t−2  
5. `bull_share_3` = fraction of last 3 H1 with C>O  
6. `align_now` = h1_signed * env_dir  
7. `atr_pctile`  
8. `h4_trend` (= h4_trend_t)  
9. `above_pdh` = 1 if close > prior UTC day high else 0  
10. `below_pdl` = 1 if close < prior UTC day low else 0  
11. `hour_utc` one-hot (0–23) — optional compact: use `hour_utc` numeric scaled  

## Classifier (FROZEN)

LogReg C=1.0, class_weight=balanced, lbfgs, max_iter=2000; StandardScaler on train continuous cols.  
Train discovery ENV rows; score valid ENV rows.

## Baselines (FROZEN)

1. **Majority:** always predict discovery majority class  
2. **Persistence:**  
   - if `align_now >= 0.25` → CONTINUE  
   - elif `align_now <= −0.25` → FLIP  
   - else DECAY  

## Null (FROZEN)

N_NULL=100, seed=42: shuffle **train labels**, refit, score valid accuracy.  
`emp_p = fraction(acc_null ≥ acc_real)`.

## Gates → verdict

**CANDIDATE** only if all hold on valid 2025:

1. `acc_real > majority_acc`  
2. `acc_real > persistence_acc`  
3. `emp_p < 0.01`  
4. No NULL_PATHOLOGY  
5. Year stability: for each discovery year with ≥50 ENV rows, balanced accuracy of a model trained on other discovery years ≥ majority on that year **or** report WEAK if pooled passes but year fails  

Else **WEAK** if (1)+(3) but fails persistence or year soft-fail.  
Else **NULL**.

Also report (not sole gate): precision/recall per class; **P(true CONTINUE | pred CONTINUE)**; **P(true FLIP | pred FLIP)**.

## January projection (AFTER eval only)

Apply frozen P70_ATR + trained discovery model to 2026-01-26…29 H1 ENV rows.  
Descriptive: sequence of predicted control states.  
**Do not** retune to make Jan 29 look good.

## Forbidden

Jan-derived thresholds; multi-horizon shopping; entry rules; using h4_hhhl.
