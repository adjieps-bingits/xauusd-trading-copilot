# Pre-registered hypothesis — LUNAR_CONTINUOUS_STATE_v1 (H4)

Status: **LOCKED** (2026-09-08)  
Framework: `docs/ASTRO_HYPOTHESIS_FRAMEWORK_v2.md`  

## Locked claim

**Continuous lunar phase position (Sun–Moon elongation φ ∈ [0,360)) is associated with changes in XAUUSD market *state* metrics — volatility, trend persistence, and short-horizon regime transition — not with a directional entry signal.**

This is **not** a re-test of syzygy±30° → material turn (already NULL).  
Different question: does **where you are in the cycle** shift the distribution of market behavior?

## Why H4 (after 3 NULL event tests)

Event triggers (syzygy / mercury retro / Sun–Mars hard) failed as **P(material turn)** boosters.  
Cycle theory more often claims **character change** along a continuous phase, not a binary BUY button.

## φ definition (FROZEN)

```text
φ = (moon_deg − sun_deg) mod 360
```

Bar-level and day-level as specified per metric below.

## Pre-registered phase bins (ALL reported — do not pick best bin post-hoc)

Eight equal bins of 45°:

| bin | φ range |
|-----|---------|
| 0 | [0, 45) |
| 1 | [45, 90) |
| 2 | [90, 135) |
| 3 | [135, 180) |
| 4 | [180, 225) |
| 5 | [225, 270) |
| 6 | [270, 315) |
| 7 | [315, 360) |

Primary structure tests use **these bins only**. No adaptive binning.

## Response metrics (FROZEN) — three families

### A — Volatility / range (bar-level, M15)

On each bar with valid ATR:

1. `atr` (feature ATR14)  
2. `hl_atr = (high − low) / atr`  
3. `abs_ret_atr = |close − close_prev| / atr` (prev = prior bar)

**Day-level aggregates** (for year tables): mean of each within UTC day; day assigned to bin of **mean φ that day**.

### B — Trend persistence (bar-level)

Using existing `approach_dir` (±1 / 0):

- Restrict to bars with `approach_dir ≠ 0`.  
- `persist = 1` if `sign(close[t+H] − close[t]) == approach_dir`, else 0.  
- **H = 16 bars** (locked, same as label horizon).  
- Incomplete horizon → NaN (exclude).

### C — Regime transition proxy (day-level)

- `vol_day = mean(hl_atr)` that UTC day  
- `transition = 1` if `|vol_day − vol_day_prev|` is in the **top quartile** of `|Δvol_day|` within the discovery sample (threshold frozen from discovery only; apply same threshold to holdout).  
- Question: does P(transition) vary by lunar bin?

## Primary statistical contrasts (pre-registered)

1. **Vol structure (A):** Kruskal–Wallis (or ANOVA) across 8 bins on `hl_atr` (discovery). Report H-stat / p; also mean `hl_atr` per bin.  
   **Effect claim:** distributions differ across bins (not “bin X is best to trade”).

2. **Persistence (B):** P(persist) per bin; χ² / bootstrap of **max_bin − min_bin** and of **bin means vs pooled**.  
   Primary scalar: `range_persist = max_b P_b − min_b P_b` with bootstrap CI (seed=42).  
   **NULL if CI(range_persist) includes 0** (no detectable phase modulation).

3. **Transition (C):** P(transition) per bin; same `range` bootstrap as (B).

## Placebo (pre-registered)

Repeat A–C with `φ_placebo = (φ + 90°) mod 360` (same bins).  
If real structure ≈ placebo structure → seasonal/calendar confound, not lunar phase.

## Splits

- Discovery: ≤ 2025-12-31  
- Holdout 2026: descriptive only (same frozen transition quartile threshold from discovery)

## Verdict rules

- **NULL**: primary scalars’ CIs include 0 **and** KW/χ² not significant at α=0.01 (pre-set; not tuned).  
- **UNSTABLE**: discovery significant but holdout flat / opposite, or year-wise inconsistent (report).  
- **CANDIDATE**: discovery structure passes on ≥1 of {A,B,C} with placebo weaker, year check not catastrophic — still **no strategy / no confluence with Asia rule**.  
- **Forbidden:** picking one pretty bin for entries; adding planets; widening bins after peeking.

## Explicitly closed

Syzygy event H1, mercury H2, Sun–Mars H3 as material-turn triggers.  
Asia+LATER TEST FAIL path. Month-end / ORB breakout claims.

## Execution gate

Script/CMD only after authorize (e.g. **gas h4** / **gas lunar continuous**).
