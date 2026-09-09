# Pre-registered hypothesis — GOLD_TAIL_EVENT_v1

Status: **CANDIDATE** (2026-09-08) — run `20260908_095323_gold_tail_event_v1`  
Discovery emp_p=0.0; p_comp_tail≈9.6% vs ~5% baseline. Holdout rate still elevated (descriptive; hold emp_p≈0.02).  
**Still research only** — no strategy, no session cherry-pick, no Challenge.

## Why this class (not H8 retune)

H8 failed because “≥2 ATR in 5 days” is common on gold.  
This class asks a different question: **do simple market-state conditions precede rare (tail) intraday moves more often than chance?**

Forbidden: changing p95→p90, K=3→4, or H after peeking.

## Locked claim

**After an M15 volatility-compression episode, the probability that the next horizon produces a tail forward-range event (top 5% of atr-normalized forward range) is higher than after randomly chosen timestamps with the same count.**

## Grain (FROZEN)

- Asset: XAUUSD  
- Timeframe: **M15** (`DEFAULT_GOLD`)  
- Discovery: bar time ≤ **2025-12-31 23:59 UTC**  
- Holdout: ≥ **2026-01-01** — descriptive only  

## Compression state — primary (FROZEN)

Only **one** primary state family (avoid multi-test shopping):

1. `atr_pctile ≤ 0.20` for **COMPRESS_BARS = 8** consecutive bars (2h) ending at `t`  
2. Keep **first bar only** of each contiguous qualifying run (anti-cluster)

Secondary **descriptive only** (not primary gate):

- Range compression: `(high-low)/atr` percentile ≤ 0.20 over same 8-bar window end  
- Session bucket of entry hour UTC: `asia` (0–6), `pre_london` (6–8), `london` (8–12), `ny` (12–20), `other`

## Tail response — primary (FROZEN)

Horizon **H = 16** bars (4h) after `t` (bars `t+1 … t+H`).

```text
R_t = (max(high[t+1..t+H]) - min(low[t+1..t+H])) / atr[t]
```

On **discovery** bars with finite `R_t`, compute **q95** = 95th percentile of `R_t`.

```text
tail_t = 1{ R_t ≥ q95 }
```

By construction, unconditional discovery rate ≈ 5% (anti-saturation vs H8).

Secondary report only (not gate): rate of `R_t ≥ 3.0` (fixed ATR multiple).

## Primary test (FROZEN)

1. `p_real = mean(tail)` on discovery compression entries with valid forward window.  
2. Null: **N_NULL = 200**, seed=42 — sample same count of random discovery bar indices (eligible pool: finite atr_pctile + forward window); `p_null = mean(tail)`.  
3. `emp_p = fraction of nulls with p_null ≥ p_real` (one-sided).  
4. Pass if `emp_p < 0.01`.

Also report: p_all on all eligible discovery bars; Δ = p_real − p_all; year 2024 vs 2025 rates; holdout 2026 rates vs its own q95 **refit on holdout only** (descriptive) or vs discovery q95 (label which).

**Holdout rule (FROZEN):** apply **discovery-trained q95** to holdout for descriptive continuity (no refit for primary narrative).

## Verdict

- **NULL**: emp_p ≥ 0.01  
- **CANDIDATE**: emp_p < 0.01 (still no strategy)  
- **UNSTABLE**: discovery pass but 2024 and 2025 Δ have opposite signs  
- Forbidden: percentile/K/H/session shopping after results; celestial/cycle features

## Explicitly closed

H8 K/H retune; TIME/CELESTIAL; Asia+LATER deploy retune from TEST.
