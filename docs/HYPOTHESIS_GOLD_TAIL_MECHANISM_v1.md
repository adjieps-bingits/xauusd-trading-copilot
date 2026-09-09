# Pre-registered hypothesis — GOLD_TAIL_MECHANISM_v1

Status: **NULL** (2026-09-08) — run `20260908_100353_gold_tail_mechanism_v1`  
emp_p=**0.01** (gate requires `< 0.01`). p_align≈0.576 (n=224); hold≈0.47; 2024/2025 thin.  
Do **not** invert to mean-reversion after peek. H9 rate CANDIDATE unchanged.

## Framing

H9: compression raises P(abnormal range).  
H10: `trend_bull_20_50` does not read side.  
H11 asks a **different** side mechanism (pre-registered): **where price sits in the prior day’s range**.

Not: EMA/RSI/MACD/Fib/volume grid.  
Not: “buy breakout because H9.”

## Locked claim

**On discovery compression+tail events (H9 defs), the sign of the H-bar close-to-close move aligns with a prior-day range-location proxy more often than chance (shuffled side labels).**

## Inherited freezes (must match H9/H10)

- M15; discovery ≤ 2025-12-31; holdout ≥ 2026-01-01 descriptive  
- Compression: `atr_pctile ≤ 0.20` × 8 bars, first-of-run  
- H = 16; tail = `R_fwd/atr ≥ q95` (q95 on discovery eligible)  
- Primary sample: compression ∧ tail ∧ finite fwd ≠ 0  

## Location → side (FROZEN) — single primary family

Prior UTC day `D-1` high/low (`high_prev`, `low_prev`):

```text
loc = (close[t] - low_prev) / (high_prev - low_prev)   # clip exclude if denom≈0
side = +1 if loc >= 0.5 else -1                         # above mid → expect up (continuation)
```

```text
fwd = (close[t+H] - close[t]) / atr[t]
align = 1{ sign(fwd) == side }
p_align = mean(align)
```

## Null (FROZEN)

N_NULL=200, seed=42: permute `side` within primary sample.  
`emp_p = fraction(p_null ≥ p_align)`. Pass if `emp_p < 0.01`.

## Secondary (report only — not gate)

- Same align on **all** compression entries (no tail filter)  
- Year 2024/2025 p_align; holdout descriptive  
- Session bucket rates on primary  
- Mean `|fwd|`, MFE-proxy = `R_fwd` by `loc` tercile (descriptive asymmetry only)  
- ATR slope `atr[t]-atr[t-8]` sign × align (descriptive)

## Verdict

- **NULL** / **CANDIDATE** / **UNSTABLE** (2024 & 2025 on opposite sides of 0.5)  
- Forbidden: flipping to mean-reversion (`side` inverted) after peek; adding sweeps/VWAP; session-primary shopping; Challenge

## Explicitly closed

H10 EMA retune; H8 K/H retune; celestial; Asia+LATER TEST retune.
