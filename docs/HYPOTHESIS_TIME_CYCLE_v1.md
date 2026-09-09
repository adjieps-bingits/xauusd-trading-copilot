# Pre-registered hypothesis — TIME_CYCLE_v1

Status: **LOCKED** (2026-09-08)  
Context: Lunar chapter CLOSED. This tests **endogenous** market rhythm, not celestial φ.

## Locked claim

**Daily XAUUSD market-state series contain periodic structure at pre-registered horizons that exceeds what is expected under temporal circular-shuffle nulls of the same series.**

Not a trading strategy. Not planet/lunar reopen.

## Data grain

UTC **daily** panel from gold M15:
- `r_day = log(close_last) − log(close_prev)`
- `vol_day = mean((high−low)/atr)` over M15 bars that day  
Discovery: dates ≤ 2025-12-31. Holdout 2026 descriptive only.

## Pre-registered periods (trading-day lags)

Primary set (do not add after peeking):

```text
P = {5, 10, 20, 21, 42, 63, 126, 252}
```

(≈ 1w, 2w, ~1m, 1m, 2m, ~1q, ~½y, ~1y)

## Spectral method (FROZEN)

1. On discovery series `x_t` (demean): periodogram power at Fourier frequency nearest to `f = 1/P` for each P ∈ set.  
2. Use `vol_day` as **primary** response (state); `abs(r_day)` as **secondary** (same pipeline, reported).  
3. Null: **N_NULL = 200** circular shifts of `x_t` (seed=42); recompute power at same frequencies.  
4. For each P: `emp_p(P) = fraction of nulls with power ≥ real power`.  
5. Family pass: **any** P with `emp_p(P) < 0.01` after **Bonferroni** within the 8 periods → threshold `0.01/8`.  
   Also report raw emp_p without Bonferroni (descriptive).

## Secondary (descriptive, not for primary verdict)

Material-turn days: `|r_day|/mean_atr_proxy` — use `|r_day| / mean(vol_day)` unstable; instead reuse day `material_turn` if `|close−prev|/atr_day ≥ 1.5` with `atr_day = mean(atr)`.  
Inter-arrival gaps; compare mean/var to geometric null (report only).

## Verdict

- **NULL**: no P survives Bonferroni circular-shift gate on primary `vol_day`  
- **UNSTABLE**: survives discovery but holdout shows no P with raw emp_p < 0.01 (holdout null = circular shifts on holdout segment alone, or power rank vs discovery null — **use holdout circular shifts on holdout series**)  
- **CANDIDATE**: ≥1 P survives Bonferroni on discovery `vol_day` (still no strategy)  
- Forbidden: adding periods post-hoc; lunar/planet features; FFT peak-picking outside P

## Placebo note

Circular shift of **x** (not φ) is the null — destroys alignment of cycles with calendar while keeping marginal distribution.
