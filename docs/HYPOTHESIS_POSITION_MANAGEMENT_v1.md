# Pre-registered — POSITION_MANAGEMENT_v1

Status: **LOCKED** (2026-09-09)  
SOP: `docs/TRADE_MANAGEMENT_ENGINE_v1_SOP.md`  
Mode: Research on **how to manage an open momentum long**, not how to find entries.  
Prior: prediction stack + TDF expectancy + Jan reconstruction closed as insights.

## Claim

On a **frozen** set of H1 momentum turn-on episodes (same entries for all arms), at least one of:

- **C** structure trailing, or  
- **D** risk-reduce-then-trail  

produces **higher mean R-net** than **A** (hold with initial SL only until H4 flip / time) on validation **2025**, **and** does not destroy big winners vs A (p90 episode R of C or D ≥ 0.8 × p90 of A).

Also: **B** fixed 2R TP is reported as the “kill the trend” baseline — expected to hurt p90.

## Why

Jan lesson: need aggressiveness on 26–28 and defensiveness on 29 **without** H4 flip alarm and **without** twitchy early freeze.

## Splits

- Discovery 2020–2024: freeze nothing beyond absolute locks below (no quantile fishing)  
- Valid 2025: primary gates  
- 2024 walk: secondary mean_r sanity  
- Jan 26–29: descriptive path only (same first episode start)

## Episode / entry (FROZEN) — long only v1

H1 bars from M15 resample:

1. `h4_bull` = H4 close > H4 EMA20  
2. `h1_sum3` = sum of last 3 H1 signed (C−O)/atr  
3. **Start** at H1 index `i` if: `h4_bull[i]==1` AND `h1_sum3[i]>0` AND `h1_sum3[i-1]≤0`  
4. Entry = open of `i+1`  
5. Initial SL = min(low[`i-2`…`i`])  
6. Skip if risk/atr ∉ [0.2, 3.0]  
7. Capacity: one open episode; ignore new starts until flat  
8. Max hold = **72** H1 bars (~3 days)

Shorts deferred (v1 long-only).

## Arms (FROZEN) — identical entries

| Arm | Management |
|-----|------------|
| **A NO_MGMT** | Keep initial SL. No TP. Exit: SL hit, or H4 bear on bar close, or max hold close |
| **B FIXED_TP** | TP = entry + 2·risk; initial SL; else max hold |
| **C TRAIL_STRUCT** | After close ≥ entry+1R, each bar trail SL ← min(low of prior 3 H1 excl current). No TP. Exit SL / H4 bear / max hold |
| **D RISK_REDUCE** | At first close ≥ entry+3R: close **50%** at that close; remainder uses **C**-style trail from then (trail activates). Initial SL until then. Exit remainder SL / H4 bear / max hold. R_net = 0.5·R_partial + 0.5·R_remainder |

Costs: half-spread 0.05 + slip 0.05 each fill (entry; each exit leg). Same-bar: SL before trail update; SL vs TP: SL first (B).

## Metrics (valid 2025)

Per arm: `n`, `mean_r`, `median_r`, `p90_r`, `max_dd_r` (equity curve of summed R), `wr`, share `R≥5`.

## Gates

**CANDIDATE** if (C or D) satisfies:

1. `mean_r > mean_r(A)`  
2. `p90_r ≥ 0.8 * p90_r(A)`  
3. `mean_r > 0`  
4. 2024 mean_r of that arm `> 0`

**WEAK** if (1)+(3) but fails p90 or 2024.  
Else **NULL**.

Jan path: print R and exit reason per arm — no gate.

## Forbidden

Entry optimization; Jan-tuned trail distance; RSI/MACD; Challenge compounding; calling this a BUY system.
