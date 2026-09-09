# XAUUSD Momentum Regime Intelligence Engine (MRIE) v1

**Status:** ACTIVE — Phase 1 Regime Discovery  
**Supervisor role:** quant reviewer (hypothesis-first, no hype)  
**Agent role:** research engineer (this repo)

## Relation to TPIE

TPIE v1 is **FROZEN** (`docs/TPIE_v1_FINAL_FINDINGS.md`).  
Surviving TPIE asset: H9/H12 opportunity detector (optional later filter — **not** used in MRIE Phase 1).

MRIE answers a different question:

> What *kind of day* is XAUUSD in, and therefore which *behavior* is appropriate?

Not: predict next candle. Not: celestial. Not: entry bot first.

## User DNA (constraints)

- Exness real; lev 1:2000; min 0.01  
- Window: ~07:00–21:00 WIB  
- Top-down: H4 trend → H1 → M15 S/R → M5 entry  
- Style: support bounce / resistance sell; momentum on clear trend days (Jan 2026 episode)  
- Hard rule from Jan 29: **no position without SL**  
- Challenge $100→$3k = separate ops track; never proof of research  

## Phases (do not skip)

| Phase | Goal | Entry rules? |
|-------|------|----------------|
| 1 | Lock day regimes + show they are not random noise / predictable ex-ante better than chance | No |
| 2 | Stability / year tables | No |
| 3 | Map regime → allowed behavior (buy-only / range scalp / no trade) | Behavior map only |
| 4 | Execution specs (SL/TP/lot) | Only after Phase 1–3 survive |

## Report language

Evidence / probability / uncertainty.  
Verdicts: `CANDIDATE` | `WEAK` | `NULL`.  
Never: “profit pasti.”
