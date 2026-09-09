# TPIE v1 — Final Research Findings

**Project:** XAUUSD Time–Price Intelligence Engine  
**Report date:** 2026-09-08  
**Status:** **FROZEN** — research chapter closed for entry/monetization shopping  
**Splits:** discovery ≤ 2025-12-31; 2026 holdout / sealed TEST where applicable  

---

## Executive summary

We built a hypothesis-first research machine (lock → null/placebo → archive).  
Most retail-style time/celestial/prediction paths **failed fair tests**.  

One class survived as a **phenomenon**, not a trading system:

> **Volatility-compression states on M15 are associated with higher probability and larger magnitude of abnormal forward ranges (tail opportunity).**

Directional proxies and a frozen non-directional first-break execution rule **did not** convert that opportunity into positive expectancy under realistic costs.

**Information ≠ strategy.**  
Detector ≠ $100 → $5,000 engine.

---

## What we asked

Can temporal, celestial, or simple market-state structures predict or monetize XAUUSD behavior in a way that survives pre-registration, null tests, and OOS discipline?

---

## Findings by chapter

| Area | Verdict | Notes |
|------|---------|--------|
| Pre-harden ML fade / barrier / confluence | INVALID / NULL | AUC~0.5 post-harden; test “edges” were mirages |
| Asia trend + LATER_ANY locked rule | TEST_FAIL | Do not retune from TEST |
| Calendar / month-end / day_flip | NULL | Saturated / unstable |
| Asia ORB “superior breakout” | NULL | Break rate saturated |
| Lunar H1–H5 / Mercury / Sun–Mars | NULL / CLOSED | Placebo lesson (φ+90° bad; circular-shift mandatory) |
| Fixed spectral periods (TIME_CYCLE) | NULL | P=21 observed only, not actionable |
| Major zigzag turn intervals (H7) | NULL | |
| Normal expansion H8 (K=2 / H=5 daily) | NULL + saturated | Same failure class as ORB |
| **Tail rate H9** | **CANDIDATE** | ~9.6% vs ~5% top-5% fwd range; emp_p≈0 |
| Tail direction H10 (EMA 20/50) | NULL | Align ~57.6%, emp_p=0.015 |
| Tail mechanism H11 (prior-day loc) | NULL | Align ~57.6%, emp_p=0.01 |
| **Tail magnitude H12** | **CANDIDATE** | mean R≈6.50 vs 4.81 ATR; hold emp_p≈0 |
| Tail execution H13 (first-break OCO) | NULL | mean_r≈−0.03, emp_p=0.73, maxDD_R catastrophic |

---

## What survived (keep)

### Market Opportunity Detector (H9 + H12)

**Locked defs (do not quietly retune):**

- M15; `atr_pctile ≤ 0.20` for 8 bars; first-of-run only  
- Horizon H=16 bars  
- Tail / magnitude via atr-normalized forward range `R_fwd`  

**Claims that survived nulls:**

1. Higher P(`R_fwd` in discovery top 5%) after compression vs random times  
2. Higher mean `R_fwd` after compression vs random times (also holdout)

**Correct interpretation:**

- Compression identifies windows where the **distribution of movement** differs from baseline.  
- It does **not** say buy/sell.  
- It does **not** imply a profitable standalone rule.

**Possible future uses (require new locks — not done in v1):**

- Filter / risk throttle for an *independent* strategy  
- Trade-frequency selector (“only when opportunity state ON”)  
- Not: parameter-fish a new breakout off H13

---

## What failed (do not reopen casually)

1. Time / calendar as predictor  
2. Celestial encodings tested  
3. Fixed endogenous cycles & simple turn intervals  
4. Direction from EMA or prior-day location on compress+tail  
5. Monetization via first-break OCO + box SL + TP=2R under spread/slip (H13)  
6. Treating VALID soft proofs as deployable without one-shot TEST discipline  

---

## Core scientific conclusion

> XAUUSD, under the locked definitions tested, does **not** yield a simple temporal or celestial predictive edge. It **does** show evidence of **state-dependent opportunity** (compression → abnormal range frequency/magnitude). That opportunity did **not** automatically yield direction or executable positive expectancy under the monetization rule tested.

Or shorter:

> **We can sometimes tell when the market is “more active.” We have not shown how to get paid for that.**

---

## Lessons locked into process

1. Phenomenon first; strategy last  
2. Null / placebo mandatory; saturated metrics look like edges  
3. VALID ≠ TEST  
4. Rate lift ≠ direction ≠ monetization — test separately  
5. Do not retune after peek; archive and change *class*  
6. Challenge ($100→$5k) is a separate high-risk experiment — not proof of theory  

---

## Explicit non-goals of v1 close

- No live trading recommendation  
- No Challenge go-live  
- No H14 entry grid  
- No H13 TP/cost retune  

---

## Artifacts

- Journal: `docs/LEARNINGS.md`  
- Short lessons: `docs/TPIE_v1_LESSONS.md`  
- Registry: `experiments/STATUS.md`  
- Key runs:  
  - H9 `20260908_095323_gold_tail_event_v1`  
  - H12 `20260908_100846_gold_tail_capture_v1`  
  - H13 `20260908_101449_gold_tail_capture_execution_v1`  

---

## Mental rename (optional)

From: *Time–Price prediction engine*  
Toward: *Market Opportunity Intelligence* — detect when the market’s movement distribution changes character.

---

## If work continues later (v2+)

Only with a **new pre-registered** class, e.g.:

- Independent strategy × H9/H12 filter (does PF/expectancy improve vs unfiltered?)  
- Different capture structure (not H13 tweak)  
- Formal Challenge playbook labeled high-risk tuition — separate from research gates  

Until then: **TPIE v1 research chapter = CLOSED / FROZEN.**
