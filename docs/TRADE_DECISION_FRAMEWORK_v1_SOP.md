# XAUUSD Trade Decision Framework v1 — SOP (human)

Status: **SUPERSEDED for live ops** by `docs/TPIE_TRADING_PLAYBOOK_v1.md` (2026-09-09).  
Kept as historical permission sketch used in TDF research encoding.

Purpose (original): Capture Jan-style momentum **without** needing flip prediction; survive day-29 via **invalidation**, not feeling.

## Core idea

```text
H4  = environment / bias permission
H1  = momentum permission
M15 = area + trigger (research grain)
M5  = discretionary fine timing (not backtested here)
SL  = structure — MANDATORY always
```

No celestial. No day-type forecast. No “EMA still up ⇒ hold through hell.”

---

## Step 0 — Hard rules (non-negotiable)

1. **No position without SL.**  
2. Max **2** concurrent positions (challenge ops; research backtest uses 1).  
3. If H1 structure invalidates bias → **no new adds**; manage/exit per SL.  
4. Feeling “akan balik” is **not** a reason to remove SL.

---

## Step 1 — H4 environment (bias)

At decision time, last completed H4:

- **Bull permission:** H4 close > H4 EMA20  
- **Bear permission:** H4 close < H4 EMA20  
- Else: **NO TRADE**

This only grants *direction permission*, not entry.

---

## Step 2 — H1 momentum permission

Last completed H1 must **agree** with H4 bias:

- Bull: H1 close > H1 open **or** last 3 H1 signed sum > 0  
- Bear: mirror  

If H4 bull but H1 strongly against → **no new buys** (day-29 style warning without claiming FLIP forecast).

---

## Step 3 — M15 area

Bull: look for **pullback** into prior support / prior swing — not chase mid-range impulse blindly.  
Research encoding uses a frozen proxy (see hyp): pullback then reclaim.

---

## Step 4 — M15 trigger (research) / M5 (live)

Research: bullish M15 close that reclaims prior bar high after a pullback bar.  
Live: same idea on M5 inside the M15 zone — optional refinement, same SL logic.

---

## Step 5 — SL / TP / aggression

- **SL:** beyond structure (bull: below pullback swing low / last 3-bar low).  
- **TP:** partial optional; research uses fixed **2R** then time stop.  
- **Aggression:** only increase size after closed profit cushion (ops rule); research uses flat 1R risk units.

---

## What this framework is NOT

- Not a promise of Jan 26–28 replay  
- Not MCS flip alarm  
- Not ATR%+loc20 auto-buy  

It is **permission + invalidation discipline**.
