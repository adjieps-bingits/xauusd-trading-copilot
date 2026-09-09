# Pre-registered hypothesis — ORB_ASIA_v1

Status: LOCKED_BEFORE_RESULTS  
Date: 2026-09-08  
Paradigm: phenomenon discovery (not strategy / not PF)

## Claim (external prior — session open structure)

After the **Asia open range** forms, subsequent price action is not symmetric with respect to that range: breakout direction and follow-through differ from a time-matched control window.

This is **not** a retune of `locked_rule_v2` (Asia+LATER). Mask/hours/ATR filters from that path stay closed.

## Definitions (frozen)

| Term | Definition |
|------|------------|
| Day | UTC calendar day with enough bars |
| Open range (OR) | High/low of bars with `hour_utc ∈ {0}` (00:00–00:59 UTC), need ≥2 bars |
| Probe window | Bars with `hour_utc ∈ {1,2,3,4,5,6}` same UTC day |
| Break up first | In probe window, trade `high ≥ OR_high` before `low ≤ OR_low` (bar order; same-bar both → exclude day) |
| Break down first | Opposite |
| No break | Neither side touched in probe window |
| Follow-through up | If break up first: `max(high)−OR_high` in remainder of probe / ATR_or (≥0) |
| Follow-through down | If break down first: `OR_low−min(low)` / ATR_or |
| ATR_or | mean ATR of OR bars that day |

## Control (pre-specified)

Same construction on a **shifted** hour block that is **not** the open:  
OR* = hour `{8}` (08:00–08:59 UTC), probe* = hours `{9,10,11,12,13,14}` same day.  
Same metrics. We do **not** search for the best control hours.

## Primary contrasts (discovery ≤ 2025-12-31)

1. P(break up first) vs P(break down first) within ORB days that break (directional symmetry).
2. P(any break) ORB vs control.
3. Mean follow-through (ATR units) ORB vs control, conditional on break side.
4. Bootstrap CI (seed=42) for Δ P(any break) and Δ mean follow-through.

## Holdout

2026 reported **descriptive only** — not used to choose the hypothesis or tweak hours.

## Pass / fail (phenomenon, not strategy)

- **NULL**: CIs for primary Δ include 0 and effects tiny.  
- **UNSTABLE**: discovery effect present but wrong sign / gone in year split (report only).  
- **CANDIDATE**: discovery CI excludes 0 on ≥1 primary contrast **and** base rates usable — still **no strategy**.  
- **Never**: optimize hours, add ATR filter, or jump to execution/PF in this run.

## Closed paths (do not touch)

- `locked_rule_v2` / LATER_ANY / Asia trend low-ATR 03–06  
- Month-end / day_flip calendar claims  
