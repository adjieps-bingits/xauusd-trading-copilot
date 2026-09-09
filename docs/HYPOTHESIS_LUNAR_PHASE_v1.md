# Pre-registered hypothesis — LUNAR_PHASE_v1

Status: **LOCKED** (2026-09-08)  
Framework: `docs/ASTRO_HYPOTHESIS_FRAMEWORK_v2.md`

## Locked claim (do not edit after results)

**Syzygy (New Moon / Full Moon) ±30° vs other phases, with placebo windows shifted +90°.**

Primary contrast only:
Δ = P(material turn | syzygy day) − P(material turn | other day)

## Why this H1

External cycle claim: syzygy windows alter market character / material-move propensity.  
Celestial cycle — not DOM month-end (NULL) and not Asia ORB (NULL).

## Definitions (FROZEN)

| Term | Definition |
|------|------------|
| Lunar phase φ | Sun–Moon elongation ∈ [0, 360) via project ephemeris/skyfield (or existing gold lunar column if equivalent) |
| New window | φ ∈ [0, 30) ∪ [330, 360) |
| Full window | φ ∈ [150, 210) |
| Syzygy | new ∪ full |
| Other | not syzygy |
| Day flag | UTC day is syzygy if **any** M15 bar that day has φ in syzygy window |
| Material turn (day) | \|day_close − prev_close\| / mean_ATR_day ≥ 1.5 |
| Placebo | same ±30° window widths centered after **φ := φ + 90°** (mod 360); identical day/material definitions |
| Discovery | datetime ≤ 2025-12-31 |
| Holdout 2026 | descriptive only — not for selection |

## Primary contrast

Δ_syzygy = P(material turn | syzygy) − P(material turn | other)  
Bootstrap CI: seed=42, n_boot=2000.

## Placebo contrast (pre-registered)

Δ_placebo with shifted φ.  
If Δ_syzygy ≈ Δ_placebo → confound, not lunar phase.

## Verdict rules

- **NULL**: CI(Δ_syzygy) includes 0
- **NEGATIVE**: claim elevation but CI entirely below 0
- **UNSTABLE**: pool CI excludes 0 but <50% years same sign
- **CANDIDATE**: CI(Δ_syzygy) excludes 0, ≥2/3 years Δ>0, and placebo weaker / CI includes 0
- **No strategy / no confluence / no orb widening** in the discovery run

## Out of scope

Mercury, aspects, ML, PF, execution, DOM mining, expanding ±30° post-hoc.

## Execution gate

Script/CMD only **after** this lock is acknowledged.  
Experiment tag when authorized: `lunar_phase_syzygy_v1`.
