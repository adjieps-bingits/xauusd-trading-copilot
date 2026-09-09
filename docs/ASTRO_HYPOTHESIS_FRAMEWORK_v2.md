# Astro Hypothesis Framework v2

Status: ACTIVE_RESEARCH_PROTOCOL  
Date: 2026-09-08  

## Purpose

Use **celestial / cycle theory as a hypothesis generator**, not as:

- a kitchen-sink feature dump for ML, or  
- a license to grid-search angles until PF looks pretty.

We are **not** trying to prove astrology is true.  
We ask: **does a pre-specified celestial structure carry incremental statistical information about XAUUSD market responses?**

## Pipeline (strict order)

```text
ASTROLOGY / CYCLE THEORY
        ↓
  HYPOTHESIS (written + frozen)
        ↓
  MARKET PHENOMENON TEST  (YES / NO / NULL / UNSTABLE)
        ↓
  [only if stable] CONFLUENCE with price/vol state
        ↓
  [only if confluence holds] EXECUTION / costs
```

## Three layers

| Layer | Content | Allowed now? |
|-------|---------|--------------|
| 1 Celestial structure | One configuration / cycle / angular relation, pre-specified | Yes — one H at a time |
| 2 Market response | Turning, |move|/ATR, vol expansion, persistence, time-to-event | Yes — descriptive |
| 3 Confluence | Celestial × price × vol | **Only after** Layer 1–2 candidate |

## Anti-p-hacking rules

1. **Hypothesis text locked in `docs/HYPOTHESIS_*.md` before looking at results.**  
2. **One primary contrast** per experiment (plus pre-registered controls).  
3. **No** adding planets / orbs / aspects after seeing numbers.  
4. Discovery ≤ **2025-12-31**; **2026 descriptive only** (not for selection).  
5. Verdict ∈ {NULL, NEGATIVE, UNSTABLE, CANDIDATE}. CANDIDATE ≠ strategy.  
6. Shuffled / time-shifted celestial placebo when feasible (same as prior astro hygiene).  
7. Closed paths stay closed: Asia+LATER, month-end/day_flip, Asia ORB breakout claim.

## What failed before (do not repeat)

- Month-end calendar window without celestial definition → NULL (narrow test ≠ theory dead).  
- Astro ML feature soup / shuffle-competitive → invalid as celestial proof.  
- Session/ATR pocket mining → VALID pretty, TEST kill.

## Next hypothesis slot

See `docs/HYPOTHESIS_LUNAR_PHASE_v1.md` (proposed H1 — lock or replace **before** CMD).
