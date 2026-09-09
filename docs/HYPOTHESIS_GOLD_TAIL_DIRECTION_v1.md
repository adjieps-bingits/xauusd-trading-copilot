# Pre-registered hypothesis — GOLD_TAIL_DIRECTION_v1

Status: **NULL** (2026-09-08) — run `20260908_095807_gold_tail_direction_v1`  
emp_p=0.015 (≥0.01). p_align≈0.576 on n=224 compress+tail; 2024/2025 unstable; all-compress align≈0.48.  
Do **not** retune trend proxy. H9 rate lift remains; side unread under this lock.

## Locked claim

**When a GOLD_TAIL_EVENT compression entry is followed by a tail forward-range event, the sign of the H-bar close-to-close move aligns with the prior trend proxy more often than chance (50% under shuffled trend labels).**

I.e. compression may raise P(tail); this asks whether **side** is readable via a frozen trend proxy.

## Inherited freezes (must match H9)

- M15 XAUUSD; discovery ≤ 2025-12-31; holdout ≥ 2026-01-01 descriptive  
- Compression: `atr_pctile ≤ 0.20` × **8** bars, first-of-run  
- Horizon **H = 16**  
- Tail: `R_fwd = range(t+1..t+H)/atr[t] ≥ q95` with **q95 fit on discovery eligible bars only** (same construction as H9)

## Direction definitions (FROZEN)

**Prior trend proxy at t:**

```text
side_t = +1 if trend_bull_20_50[t] == 1 else -1
```

(Uses existing feature; no new indicator search.)

**Forward signed move:**

```text
fwd_t = (close[t+H] - close[t]) / atr[t]
align_t = 1{ sign(fwd_t) == side_t }   # require fwd_t ≠ 0; else drop
```

## Primary sample (FROZEN)

Discovery compression entries with `tail_t == 1` and finite `fwd_t ≠ 0`.

```text
p_align = mean(align)
```

## Null (FROZEN)

**N_NULL = 200**, seed=42: independently shuffle `side` labels among the primary sample (permute); recompute `p_align_null`.  
`emp_p = fraction of nulls with p_align_null ≥ p_align` (one-sided: better than chance alignment).  
Pass if `emp_p < 0.01`.

Also report: `p_align` vs 0.5; binomial descriptive; same metric on **all** compression entries (secondary, not gate); holdout 2026 with discovery q95 + same side rule (descriptive emp_p).

## Verdict

- **NULL**: emp_p ≥ 0.01 (tail rate may exist; side still coin-flip under this proxy)  
- **CANDIDATE**: emp_p < 0.01  
- **UNSTABLE**: discovery pass but 2024/2025 p_align on opposite sides of 0.5  
- Forbidden: swapping ema periods, session filters, breakout rules after peek; Challenge sizing

## Explicitly closed

H8 retune; celestial; Asia+LATER TEST retune; treating H9 session table as direction signal.
