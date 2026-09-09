# Pre-registered hypothesis — REGIME_INTRADAY_TRANSITION_v1 (MRIE v2)

Status: **NULL** (2026-09-09) — run `20260909_073139_regime_intraday_transition_v1`  
emp_p=0.17; acc_valid≈0.288 < majority≈0.321. QUIET never appears under lock.  
Do not retune windows/thresholds in place.

## Locked claim

**Features computed from the first 3 hours of the user trading day (07:00–10:00 WIB) predict the regime of the remainder of that day (10:00–21:00 WIB) better than chance under label-permutation nulls on validation 2025.**

## Clock (FROZEN)

| Window | WIB | UTC | Role |
|--------|-----|-----|------|
| Morning | 07:00–10:00 | 00:00–03:00 | Features only |
| Remainder | 10:00–21:00 | 03:00–14:00 | Ex-post label |

Grain: M15 bars whose `datetime` falls in window; day key = UTC date of the morning window start.

Skip days with < 10 morning bars or < 20 remainder bars.

## Remainder labels (FROZEN) — new taxonomy

On remainder OHLC + `atr_rem` = mean M15 ATR in remainder:

```text
rng   = (H-L) / atr_rem
signed = (C-O) / atr_rem
eff   = |C-O| / max(H-L, eps)
```

`morn_signed` = morning window (C-O)/atr_morn.

Priority:

1. **CHAOS** — `rng ≥ 2.0` AND `eff < 0.30`  
2. **REVERSAL** — `sign(signed) ≠ sign(morn_signed)` AND `|signed| ≥ 0.80` AND `|morn_signed| ≥ 0.50` (both signs ≠ 0)  
3. **TREND_BULL** — `signed ≥ 0.80` AND `eff ≥ 0.45`  
4. **TREND_BEAR** — `signed ≤ −0.80` AND `eff ≥ 0.45`  
5. **QUIET** — `rng < 1.50` AND `|signed| < 0.50`  
6. **MIXED** — else (exclude from primary accuracy)

## Morning features (FROZEN)

From morning window:

- `morn_rng`, `morn_signed`, `morn_eff`  
- `morn_bull_share` = fraction M15 close > open  
- `morn_body_ratio` = mean \|C−O\|/(H−L)  
- `break_pdh` = 1 if morning high ≥ prior UTC day high  
- `break_pdl` = 1 if morning low ≤ prior UTC day low  

Prior day (UTC calendar day before this morning):

- `prev_rng`, `prev_signed`, `prev_eff`, `prev_atr_pctile`, `prev_trend_ema`  
- `dow` of the trading date  

## Classifier / splits / null (FROZEN)

Same spirit as MRIE v1:

- Discovery train: mornings with date 2020–2024  
- Valid: 2025  
- Holdout: 2026 descriptive  
- LogReg C=1.0, balanced, lbfgs, max_iter=2000; StandardScaler on train  
- Primary labels only (no MIXED)  
- N_NULL=100, seed=42: shuffle train labels  
- **CANDIDATE** if emp_p < 0.01 AND acc_valid > majority_baseline  
- **WEAK** if emp_p < 0.01 but balanced_acc ≤ max(majority, 0.25)  
- else **NULL**

## Forbidden

- Silent retune of MRIE v1 daily thresholds  
- Expanding morning window after peek  
- Entry/SL/TP/Challenge in this script  

## Explicitly closed

Celestial/time reopen; H13 retune.
