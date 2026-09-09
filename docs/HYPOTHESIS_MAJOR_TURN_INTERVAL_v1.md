# Pre-registered hypothesis — MAJOR_TURN_INTERVAL_v1 (H7)

Status: **NULL / CLOSED** (2026-09-08) — run `20260908_093455_major_turn_interval_v1`  
emp_p=0.255 (discovery), hold_emp_p=0.475.  
Prior NULL: celestial H1–H5, TIME_CYCLE_v1.  
Do **not** retune zigzag %, bins, or reopen lunar/planet/period shopping.

## Locked claim

**Intervals between major XAUUSD turning points (daily zigzag swings) are not distributed like randomly placed events with the same count** — i.e. the market’s major-turn rhythm is non-random under this swing definition.

Not a trade rule. Not “every 21 days buy.”

## Major swing definition (FROZEN)

Grain: **UTC daily close** (from M15 last close).

**ZigZag percent reverse = 2.0%**  
A new swing extreme is confirmed when price reverses by ≥ 2% from the running extremum (classic percent zigzag).  
Alternating swing highs and lows.

Rationale: coarser than material-turn ≥1.5 ATR (which fired ~every 2 days). 2% on gold daily is a major-ish move; do not retune after peeking.

## Interval series (FROZEN)

1. `gap_any` = days between consecutive confirmed swings (high→low or low→high).  
2. Secondary (report only): `gap_LL` (low→low), `gap_HH` (high→high).

Discovery: swings whose **confirmation date** ≤ 2025-12-31.  
Holdout 2026: descriptive only.

## Primary test (FROZEN)

Pre-registered gap bins (days):

```text
B = {[1,7], [8,14], [15,21], [22,28], [29,42], [43,63], [64,126], [127,365]}
```

1. Count discovery `gap_any` in each bin → vector C.  
2. Null: **N_NULL = 200** — keep the same number of swing events, place their dates by **uniform random sample without replacement** on discovery calendar days (seed=42); recompute zigzag? **No** — null is random event times with same *count* as real swings (preserves density, destroys interval structure).  
3. For each null, build count vector C₀.  
4. Distance: χ²-style `D = Σ_b (C_b − E_b)² / max(E_b, 1)` where E_b = mean null count in bin b (or use real vs each null’s multinomial).  
   Simpler primary: **KS statistic** between empirical CDF of real gaps and each null’s gaps; `emp_p = fraction of nulls with KS ≥ real KS`.  
5. **Primary verdict uses KS emp_p** (two-sided via one-sided “as extreme”). Pass if `emp_p < 0.01`.

Also report bin counts + which bins exceed 97.5% null count (descriptive, not for adding bins).

## Secondary

- Mean/median/p90 of `gap_any`  
- Same KS pipeline on holdout 2026 if ≥30 swings  

## Verdict

- **NULL**: emp_p ≥ 0.01  
- **CANDIDATE**: emp_p < 0.01 on discovery (still no strategy; no “trade the cluster”)  
- **UNSTABLE**: discovery pass but holdout emp_p ≥ 0.01 (if enough swings)  
- Forbidden: changing 2% zigzag after results; adding periods; celestial features

## Explicitly closed

TIME_CYCLE period list expansion; lunar/planet paths.
