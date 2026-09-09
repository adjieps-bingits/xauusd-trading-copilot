# Pre-registered hypothesis — SUN_MARS_HARD_v1

Status: **LOCKED** (2026-09-08)  
Framework: `docs/ASTRO_HYPOTHESIS_FRAMEWORK_v2.md`  
Prior NULL: lunar syzygy, mercury retrograde

## Locked claim

**When Sun–Mars is in a hard aspect (conjunction / square / opposition within orb 8°), P(material daily turn) differs from other days.**

Primary:
Δ = P(material turn | hard_aspect day) − P(material turn | other day)

## Why this H3

Angular-relationship layer (alignment), not planet station and not lunar phase.  
External prior: Mars–Sun hard aspects ↔ volatility / decisive moves.

## Definitions (FROZEN)

| Term | Definition |
|------|------------|
| Hard bar | `min(sun_mars_dist_0, sun_mars_dist_90, sun_mars_dist_180) ≤ 8` |
| Hard day | UTC day with **any** hard bar |
| Other day | not hard day |
| Material turn | \|day_close−prev_close\| / mean_ATR_day ≥ 1.5 |
| Discovery | ≤ 2025-12-31 |
| Holdout 2026 | descriptive only |
| Orb | **8° fixed** — do not widen after results |

## Placebo (pre-registered)

Identical construction using **Sun–Jupiter** hard distances  
`min(sun_jupiter_dist_0, sun_jupiter_dist_90, sun_jupiter_dist_180) ≤ 8`.  
If Sun–Mars Δ ≈ Sun–Jupiter Δ → generic “any hard aspect” confound, not Mars-specific.

## Bootstrap

seed=42, n_boot=2000.

## Verdict

- **NULL**: CI(Δ_mars) includes 0  
- **NEGATIVE**: CI entirely one-sided opposite to elevation (document & close)  
- **UNSTABLE**: pool CI≠0 but &lt;50% years same sign as pool  
- **CANDIDATE**: CI≠0, ≥2/3 years same sign, and Jupiter placebo weaker / CI includes 0  
- No strategy / no confluence / no orb change

## Out of scope

Other pairs, ML, PF, mixing with mercury/lunar windows.
