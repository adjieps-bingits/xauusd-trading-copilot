# Pre-registered hypothesis — GOLD_EXPANSION_v1

Status: **NULL** (2026-09-08) — run `20260908_094647_gold_expansion_v1`  
emp_p=0.12. Also **saturated**: unconditional P(range≥2·ATR in 5d)≈0.91 (recent years ≈1.0), so compression cannot show lift.  
Do **not** retune K/H in place — new pre-registered hyp if testing harder expansion.

## Locked claim

**After a volatility-compression episode on XAUUSD, the probability of a subsequent range expansion (≥ K·ATR within horizon H) is higher than after randomly chosen days with the same sample size.**

Not a trade rule. Not direction. Not “buy compression.”

## Grain (FROZEN)

UTC **daily** panel from M15:

- `high_d` / `low_d` / `close_d` = day high / low / last close  
- `atr_d` = mean of intraday `atr` that day  
- `atr_pctile_d` = percentile of `atr_d` vs prior **60** trading days (rank pct of current among window)

## Compression episode (FROZEN)

Day `t` is a **compression entry** iff:

1. `atr_pctile_d[t] ≤ 0.20`  
2. `atr_pctile_d[t-1] ≤ 0.20` (min **2** consecutive compressed days)  
3. Either `t` is first day of the streak **or** previous day was not a compression entry (we keep **only the first day** of each contiguous compression run — anti-cluster)

## Expansion response (FROZEN)

Horizon **H = 5** trading days after `t` (days `t+1 … t+H`).

```text
range_fwd = max(high_d[t+1..t+H]) - min(low_d[t+1..t+H])
exp_K = 1{ range_fwd / atr_d[t] ≥ K }
```

- **Primary K = 2.0**  
- Secondary (report only): K ∈ {1.5, 3.0} — **not** for retuning primary gate

## Primary test (FROZEN)

Discovery: compression entries with date ≤ **2025-12-31**.

1. `p_real = mean(exp_2.0)` on compression entries.  
2. Null: **N_NULL = 200**, seed=42 — sample the **same count** of random discovery calendar days (uniform, without replacement); compute `p_null`.  
3. `emp_p = fraction of nulls with p_null ≥ p_real` (one-sided: is compression richer in expansions?).  
4. Pass if `emp_p < 0.01`.

Also report: unconditional `p_all` on all discovery days; Δ = p_real − p_all; rates by year 2024 vs 2025 (stability, not gate).

Holdout 2026: descriptive rates only (same defs).

## Verdict

- **NULL**: emp_p ≥ 0.01  
- **CANDIDATE**: emp_p < 0.01 (still no strategy / no direction / no Challenge)  
- **UNSTABLE**: discovery pass but 2024/2025 signs disagree strongly (document; do not trade)  
- Forbidden: changing 0.20 / H / K_primary after peek; adding sessions/filters post-hoc; Challenge risk rules in this script

## Explicitly closed (do not mix in)

Celestial features, fixed periods, zigzag retune, Asia+LATER deploy path.
