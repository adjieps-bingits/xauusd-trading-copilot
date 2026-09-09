# Pre-registered hypothesis — MERCURY_RETRO_v1

Status: **LOCKED** (2026-09-08)  
Framework: `docs/ASTRO_HYPOTHESIS_FRAMEWORK_v2.md`  
Prior NULL: lunar syzygy (`LUNAR_PHASE_v1`)

## Locked claim

**During Mercury retrograde periods, P(material daily turn) differs from Mercury-direct periods.**

Primary contrast:
Δ = P(material turn | retro day) − P(material turn | direct day)

## Why this H2

Classic astro / Gema-adjacent claim: Mercury retrograde changes market character (whipsaw / turns / noise).  
Binary celestial state — not syzygy, not DOM, not ORB, not Asia+LATER.

## Definitions (FROZEN)

| Term | Definition |
|------|------------|
| Retro bar | `mercury_retrograde == 1` on gold (skyfield/swe sign of longitude speed) |
| Retro day | UTC day with **any** bar retro (same rule as lunar day flag) |
| Direct day | not retro day |
| Material turn | \|day_close − prev_close\| / mean_ATR_day ≥ 1.5 |
| Discovery | ≤ 2025-12-31 |
| Holdout 2026 | descriptive only |

## Placebo (pre-registered)

Shift the daily retro flag by **+14 calendar days** (circular within discovery sample order by date).  
Same Δ construction. If true retro ≈ shifted → not Mercury-state specific.

## Bootstrap

seed=42, n_boot=2000 on discovery.

## Verdict rules

- **NULL**: CI(Δ) includes 0  
- **NEGATIVE**: if claiming elevation and CI entirely below 0 (still close chapter)  
- **UNSTABLE**: pool CI excludes 0 but &lt;50% years same sign  
- **CANDIDATE**: CI excludes 0, ≥2/3 years same sign as pool Δ, placebo weaker / CI includes 0  
- No strategy / no confluence / no changing 1.5 ATR or shift days post-hoc

## Out of scope

Other planets, aspects, ML, PF, orb grids, reopening lunar windows.
