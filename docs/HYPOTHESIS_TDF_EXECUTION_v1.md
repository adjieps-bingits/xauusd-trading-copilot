# Pre-registered — TDF_EXECUTION_v1 (Trade Decision Framework research encoding)

Status: **LOCKED** (2026-09-09)  
Parent SOP: `docs/TRADE_DECISION_FRAMEWORK_v1_SOP.md`  
Mode: Research only. No Challenge lot compounding. No Jan threshold tuning.

## Claim

**A frozen H4→H1→M15 continuation rule with mandatory structural SL produces higher mean R-net (after costs) than the same entry rule with SL removed (time/TP-only exit), on validation 2025; and beats random-time entries using the same SL engine.**

Secondary: report max DD in R; dual-year 2024/2025 mean_r of SL-on path.

## Why this claim

MCS failed to forecast CONTINUE/FLIP. SOP shifts value to **damage control**.  
Jan-29 lesson encoded as: **SL always on**, not as a fitted flip detector.

## Splits

- Discovery 2020–2024: freeze any quantile if needed (v1 uses absolute locks only)  
- Valid 2025: primary  
- 2026 descriptive  

## Signal grain

M15. H4/H1 features from resampled M15.

## Entry (FROZEN) — long side; short is mirror

At M15 bar `t` close:

1. **H4 permission:** last completed H4 close > H4 EMA20  
2. **H1 permission:** `signed_sum_3` of last 3 completed H1 > 0  
3. **Pullback proxy:** among M15 `t-3…t-1`, at least one bearish bar (C<O)  
4. **Trigger:** bar `t` bullish (C>O) AND C > high[t-1]  
5. Skip if `(high[t]-low[t])/atr[t] < 0.15` (doji noise)

Short: mirror (H4 below EMA20; signed_sum_3<0; bullish pullback bar then bearish break).

## Exits (FROZEN)

**Arm A — SL_ON (primary path)**  
- Entry next open `t+1` (or signal close + adverse cost — use **next bar open** fill)  
- SL = min(low[t-2…t]) for long (structure); max(high[t-2…t]) for short  
- Risk = |entry − SL|; skip if risk/atr[t] < 0.2 or > 3.0  
- TP = entry ± 2·risk  
- Manage until TP/SL; same-bar SL first; else time exit at `t+1+16` close  
- Costs: half-spread 0.05 + slip 0.05 entry and exit (same family as H13)

**Arm B — SL_OFF ablation (same entries)**  
- Identical entry list  
- No SL; TP still 2R from **would-be** risk distance; else time exit at +16  
- Encodes “held on feeling”

## Capacity

One position; skip signals until flat.

## Null

N_NULL=100, seed=42: random M15 timestamps (eligible atr) with same count as real signals in discovery… for **valid** evaluation: random valid timestamps, same walker SL_ON, compare mean_r.  
`emp_p = fraction(null mean_r ≥ SL_ON mean_r)`.

## Gates (valid 2025)

**CANDIDATE** if all:

1. `mean_r(SL_ON) > 0`  
2. `mean_r(SL_ON) > mean_r(SL_OFF)`  
3. `emp_p < 0.01` vs random  
4. mean_r SL_ON in **2024 and 2025** both > 0 when year-sliced from valid? Valid is 2025 only — use discovery year 2024 walk + valid 2025 both > 0  

**WEAK** if (1)+(2) but fails null or one year.  
Else **NULL**.

## Jan 26–29 projection (after eval)

List trades touching those dates under frozen rule — descriptive only.

## Forbidden

Fitting pullback depth from Jan; removing SL because H4 still green; MCS feature soup.
