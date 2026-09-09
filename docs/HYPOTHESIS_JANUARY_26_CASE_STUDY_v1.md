# Pre-registered — JANUARY_26_CASE_STUDY_v1

Status: **LOCKED** (2026-09-09)  
Mode: **Observational case study** — not a trading hypothesis gate for deploy.  
Prior: MRIE v1/v2 forecast **NULL**. No MRIE v3 threshold fishing.

## Purpose

Document measurable characteristics of user win window **2026-01-26 … 2026-01-28** versus random historical days, on a **frozen** feature list aligned with user DNA (H4/H1 structure, ATR, location, morning behavior).

Also describe **2026-01-29** (reported loss / no-SL day) as contrast — **not** used to invent rules.

## Non-goals

- Not optimizing entries  
- Not claiming statistical “edge proven”  
- Not Challenge sizing  
- Verdict language: **PORTRAIT** (with optional weak flags if case days sit in extreme tails on ≥K pre-registered features)

## Case / control (FROZEN)

| Set | Definition |
|-----|------------|
| Case win days | UTC dates `2026-01-26`, `2026-01-27`, `2026-01-28` |
| Contrast day | `2026-01-29` (descriptive only) |
| Control | `N=100` UTC dates uniform from `2020-01-01`…`2025-12-31`, seed=42, excluding case+contrast dates; require enough M15 bars |

## Features (FROZEN) — computed per UTC day

### Daily (full UTC day)

- `rng`, `signed`, `eff` (same ATR defs as MRIE)  
- `atr_pctile` (60d)  
- `close_loc_20` = (C − low20) / (high20 − low20) over prior 20 daily closes’ excursion using day’s H/L vs 20d prior high/low  
- `dist_pdh_atr` = (C − prev_day_high) / atr_d  
- `dist_pdl_atr` = (C − prev_day_low) / atr_d  

### Morning window 00:00–03:00 UTC (07–10 WIB)

- `morn_rng`, `morn_signed`, `morn_eff`, `morn_bull_share`  
- `break_pdh`, `break_pdl`  

### H1 structure (UTC hours 0–13 = user day)

- `h1_signed_sum` = sum of hourly (C−O)/atr over hours with data  
- `h1_bull_hours` = count hours with C>O  
- `h1_eff_mean` = mean hourly efficiency  

### H4 structure (from M15 resample)

- `h4_signed_sum` over H4 bars whose start falls on that UTC date in 00:00–14:00  
- `h4_trend_proxy` = +1 if last H4 close > H4 EMA20 else −1 (EMA on H4 close series ending that day)  
- `h4_hhhl` = 1 if last 3 H4 highs ascending and lows ascending (bull structure sketch), else 0  

## Reporting (FROZEN)

For each feature and each case day: value, control median, percentile rank in control (0–100).  
Summary table: features where **all three** win days are ≥ p80 or ≤ p20 of control (same side).  

**PORTRAIT_FLAG** (descriptive, not deploy gate): if ≥ 3 pre-registered features show all-three extreme same-side agreement.  
Else **PORTRAIT_MIXED**.

No accuracy / emp_p trading gate.

## Forbidden

Feature shopping after seeing ranks; turning portrait into silent strategy; MRIE v3.
