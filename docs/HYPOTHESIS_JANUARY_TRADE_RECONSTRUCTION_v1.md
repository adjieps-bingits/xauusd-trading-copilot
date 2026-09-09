# Pre-registered — JANUARY_TRADE_RECONSTRUCTION_v1

Status: **LOCKED** (2026-09-09)  
Mode: **Human decision reconstruction** — not an expectancy / deploy gate.  
Parent: TDF_EXECUTION_v1 **NULL**; prediction stack closed.

## Purpose

Reconstruct **2026-01-26 … 2026-01-29** as a decision timeline comparing:

1. **Narrative human phases** (frozen from user/SPV story — not fitted fills)  
2. **Objective checklist state** (frozen H4→H1→structure rules — same DNA as SOP, not TDF entry fishing)

Question:

> When would an objective invalidation checklist have said STOP_ADD / HOLD_MANAGE while the human story was still “gas / super gas / still buy on the 29th”?

Non-goal: prove edge, optimize SL, invent Jan 2.0 buy rule, Challenge compounding.

## Window (FROZEN)

UTC calendar days: `2026-01-26`, `27`, `28`, `29`.  
Grain: **completed H1** bars (from M15 resample). Context warmup: data from `2026-01-20` for EMA/ATR.

## Narrative phases (FROZEN — day-level labels)

| Date | `narrative_phase` | Intent (story) |
|------|-------------------|----------------|
| 2026-01-26 | `ENTRY_AGGRESSIVE` | mulai bullish / ikut |
| 2026-01-27 | `ADD_ALLOWED` | gas |
| 2026-01-28 | `ADD_ALLOWED` | super gas |
| 2026-01-29 | `SHOULD_STOP_ADD` | rusak / mental masih 28; no-SL lesson |

These are **labels of the story**, not claimed exact timestamps of fills.

## Objective state (FROZEN — per H1 close)

Using last completed H4 / H1 at bar `t`:

| Field | Definition |
|-------|------------|
| `h4_bias` | `BULL` if H4 close > H4 EMA20 else `BEAR` |
| `h1_signed` | (H1 C−O) / atr_h1 |
| `h1_sum3` | sum of last 3 `h1_signed` |
| `h1_agree` | for BULL: `h1_sum3 > 0`; for BEAR: `h1_sum3 < 0` |
| `swing_low_3` | min low of last 3 completed H1 (incl `t`) |
| `swing_high_3` | max high of last 3 completed H1 |
| `struct_break_bull` | 1 if H1 close < `swing_low_3` of bars `t-3…t-1` (prior swing, exclude current) |
| `day_signed_so_far` | (session close so far − session open) / atr_d on UTC date |
| `prior_day_signed` | prior UTC day signed range in ATR |

### Objective decision (FROZEN priority)

For **long-biased** window (Jan narrative is long):

1. If `h4_bias != BULL` → `NO_TRADE`  
2. Else if `struct_break_bull` → `STOP_ADD`  
3. Else if not `h1_agree` → `HOLD_MANAGE` (no new adds; manage existing)  
4. Else → `ALLOW_ADD`

Short mirror not primary for this case (report if H4 flips BEAR).

## Outputs (FROZEN)

1. **H1 timeline** CSV: datetime, prices, fields above, `obj_decision`, `narrative_phase`  
2. **Day summary**: hours (H1 count) in each `obj_decision`; share `ALLOW_ADD` / `STOP_ADD` / `HOLD_MANAGE`  
3. **Divergence map**  
   - `LATE_DISC`: narrative ∈ {ENTRY_AGGRESSIVE, ADD_ALLOWED} AND obj ∈ {STOP_ADD, HOLD_MANAGE}  
   - `ALIGNED_ADD`: narrative ADD/ENTRY AND obj ALLOW_ADD  
   - `EARLY_STOP_GAP`: narrative SHOULD_STOP_ADD AND obj ALLOW_ADD (objective still green while story says stop)  
   - `ALIGNED_STOP`: narrative SHOULD_STOP_ADD AND obj ∈ {STOP_ADD, HOLD_MANAGE, NO_TRADE}  
4. **Path sketch (descriptive only):**  
   - Synthetic “participation”: at first `ALLOW_ADD` on 26, mark entry mid; track MTM in ATR from that entry through 29.  
   - Report max favorable excursion and adverse on 29 **if adds frozen after first `STOP_ADD` or first stretch of 2 consecutive `HOLD_MANAGE`** vs **if ignore invalidation through 29**.  
   - Not a backtest of expectancy; no costs gate; no emp_p.

## Verdict language

- `RECONSTRUCTION_DONE` — artifacts written  
- Optional flag `DIVERGENCE_HIGH` if on days 26–28, ≥40% of H1 bars are `LATE_DISC` **or** on day 29, `ALIGNED_STOP` share < 50% of H1 bars  

No CANDIDATE / NULL expectancy verdict.

## Forbidden

TDF v2; EMA/RSI/SL/RR search; turning divergence into silent strategy; Challenge sizing.
