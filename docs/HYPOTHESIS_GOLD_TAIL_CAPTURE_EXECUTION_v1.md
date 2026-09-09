# Pre-registered hypothesis — GOLD_TAIL_CAPTURE_EXECUTION_v1

Status: **NULL** (2026-09-08) — run `20260908_101449_gold_tail_capture_execution_v1`  
emp_p=0.73; discovery mean_r≈−0.03; PF≈0.94; max_dd_r≈−138. Holdout mean_r≈+0.05 but hold_emp=0.3 (ns vs random).  
Do **not** retune TP/costs. H9/H12 opportunity stands; this monetization path fails.

## Locked claim

**H9 compression signals, traded with a frozen non-directional first-break + box-stop rule under realistic costs, produce mean R-net expectancy above random-time signals using the identical execution rule.**

Not a deployable bot. Not proof that Challenge $100→$5k works.

## Signal (FROZEN — inherit H9/H12)

- M15 XAUUSD  
- Compression entry: `atr_pctile ≤ 0.20` for 8 consecutive bars, **first-of-run only**  
- Discovery ≤ 2025-12-31; holdout ≥ 2026-01-01 descriptive  

## Execution rule (FROZEN) — pick before peek

At signal bar `t` (close known):

1. **Box** = `[min(low), max(high)]` over bars `[t−7 … t]`  
2. Skip if `(box_hi − box_lo) / atr[t] < 0.25` (box too tight)  
3. **OCO first break** on bars `t+1 … t+H` (H=16):  
   - If same bar touches both `box_hi` and `box_lo` → **no trade** (ambiguous / whipsaw)  
   - Else if `high ≥ box_hi` → **LONG** fill  
   - Else if `low ≤ box_lo` → **SHORT** fill  
4. **Stops / target** (price levels from raw box, before cost):  
   - LONG: SL=`box_lo`, TP = entry_raw + 2·(box_hi−box_lo) with entry_raw=`box_hi`  
   - SHORT: SL=`box_hi`, TP = entry_raw − 2·(box_hi−box_lo) with entry_raw=`box_lo`  
5. **Manage** bars after fill through `t+H` inclusive; **SL first** if SL and TP both touched same bar  
6. If neither SL/TP: exit at **close of t+H**  
7. **One position**: while in a trade (or after signal that filled), skip later signals until flat; next signal must be at/after exit bar  

## Costs (FROZEN)

Price units on XAU quote (same family as locked_rule spread 0.10):

| Item | Value |
|------|--------|
| Half-spread | 0.05 (full spread 0.10 round-trip modeled as adverse entry+exit) |
| Entry slip | +0.05 adverse |
| Exit slip | +0.05 adverse |

Fills:

- LONG entry = `box_hi + 0.05 + 0.05`; exit worse by `0.05+0.05` on sell  
- SHORT entry = `box_lo − 0.05 − 0.05`; exit worse by `0.05+0.05` on buy cover  

```text
risk = box_hi - box_lo
r_net = pnl_price / risk
```

## Primary test (FROZEN)

Discovery sequential one-position trades:

1. `m_real = mean(r_net)`  
2. Null: N_NULL=200, seed=42 — same **count of candidate signal times** drawn at random from discovery eligible bars (finite atr_pctile); run **identical** walker/costs; `m_null = mean(r_net)` (0 trades → treat as 0)  
3. `emp_p = fraction(m_null ≥ m_real)`  
4. **CANDIDATE** only if: `emp_p < 0.01` **and** `m_real > 0` **and** mean r_net in **2024 and 2025** both `> 0`  
5. Else **NULL** (or **UNSTABLE** if emp+overall pass but a year ≤ 0)

Also report: n_trades, winrate, PF (sum wins / |sum losses|), max DD (equity in R), exposure bars, holdout descriptive.

## Forbidden

- Changing compression / H / TP multiple / costs after peek  
- Adding EMA/location/session filters  
- Challenge sizing  
- Promoting to live without new lock  

## Explicitly closed

Directional H10/H11; H8 retune; celestial; Asia+LATER TEST retune.
