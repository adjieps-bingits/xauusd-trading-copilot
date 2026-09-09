# Pre-registered hypothesis — LUNAR_HARMONIC_v1 (H5)

Status: **LOCKED** (2026-09-08)  
Framework: `docs/ASTRO_HYPOTHESIS_FRAMEWORK_v2.md`  
Prior: H4 bucket study = WEAK (omnibus identical under φ+90° cyclic relabel)

## Locked claim

**Continuous lunar phase φ carries harmonic (Fourier-1) information about XAUUSD market-state responses beyond what is expected under random circular time-shifts of φ.**

Not an entry rule. Not new planets. Not H4 equal bins.

## φ (FROZEN)

```text
φ_deg = (moon_deg − sun_deg) mod 360
φ_rad = φ_deg * π/180
x1 = sin(φ_rad)
x2 = cos(φ_rad)
```

## Responses (FROZEN) — same families as H4 spirit

### A — Volatility (bar-level)
`y = hl_atr = (high−low)/atr`  
Model: OLS `y ~ 1 + sinφ + cosφ`  
Primary: joint F-test that (β_sin, β_cos) = 0; α=0.01  
Also report amplitude `R = sqrt(β_sin² + β_cos²)`

### B — Persistence (bar-level)
Bars with `approach_dir ≠ 0`, horizon H=16  
`persist ∈ {0,1}` as in H4  
Model: logistic `persist ~ 1 + sinφ + cosφ`  
Primary: likelihood-ratio / Wald joint test on (β_sin, β_cos); α=0.01  
Also `R` on the logit coefficients

### C — Transition (day-level)
UTC day: `vol_day = mean(hl_atr)`; `dvol = |vol_day − vol_prev|`  
`transition = 1` if `dvol ≥` discovery Q75 (frozen from discovery, applied to holdout)  
Day features: `sin(mean_φ)`, `cos(mean_φ)`  
Model: logistic `transition ~ 1 + sin + cos`  
Primary: joint test α=0.01

## Placebo (FROZEN) — replaces φ+90°

**Circular shift of the φ series in time** (price/y unchanged):

1. Draw `N_NULL = 200` shifts `K` uniformly from `{1, 2, …, n−1}` with seed=42 (without replacement until exhausted).  
2. For each K: `φ'(t) = φ(t−K)` circular; rebuild sin/cos; refit A/B/C; store joint p-value and amplitude R.  
3. Empirical placebo p for a family = fraction of null runs with joint p ≤ real joint p (or with R ≥ real R — **primary = joint p ranking**).

A family **survives placebo** iff real joint p < 0.01 **and** empirical placebo p < 0.05.

## Splits

- Discovery ≤ 2025-12-31 (fit + null shifts on discovery only)  
- Holdout 2026: refit descriptive only (report joint p); do not select on it

## Verdict

- **NULL**: no family survives placebo  
- **UNSTABLE**: survives on discovery but holdout jointly flat (p≥0.01) for that family  
- **CANDIDATE**: ≥1 family survives placebo on discovery (still no strategy / no Asia confluence)  
- Forbidden: adding harmonics 2+, picking planets, bin trading, using φ+90° as placebo

## Closed

H1–H3 event triggers; H4 CANDIDATE label withdrawn (WEAK).
