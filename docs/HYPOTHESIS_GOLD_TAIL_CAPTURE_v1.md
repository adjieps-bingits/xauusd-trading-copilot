# Pre-registered hypothesis — GOLD_TAIL_CAPTURE_v1

Status: **CANDIDATE** (2026-09-08) — run `20260908_100846_gold_tail_capture_v1`  
emp_p=0.0 (discovery + holdout). mean R_fwd compress≈6.50 vs all≈4.81.  
Still **not** a trading rule. F=0.5 net-pos descriptive saturated (~1.0).

## Framing

H9 showed compression raises P(top-5% forward range).  
Direction proxies failed.  
H12 asks: **is the atr-normalized forward range itself larger after compression than at random times** — i.e. is there more “material” for a non-directional capture mechanism to work on?

Not: “straddle is profitable live.”  
Not: buy-stop + sell-stop deploy.

## Locked claim

**Mean atr-normalized forward range `R_fwd` after H9 compression entries exceeds that of randomly chosen timestamps with the same count.**

## Inherited freezes (must match H9)

- M15 XAUUSD; discovery ≤ 2025-12-31; holdout ≥ 2026-01-01 descriptive  
- Compression: `atr_pctile ≤ 0.20` × **8** bars, first-of-run — **do not change**  
- Horizon **H = 16**  
- `R_fwd = (max high − min low)[t+1..t+H] / atr[t]`

## Primary test (FROZEN)

Discovery compression entries with finite `R_fwd`.

1. `m_real = mean(R_fwd)`  
2. Null: N_NULL=200, seed=42 — same count of random discovery eligible bars; `m_null = mean(R_fwd)`  
3. `emp_p = fraction(m_null ≥ m_real)` (one-sided)  
4. Pass if `emp_p < 0.01`

Also report: median `R_fwd`; Δ = m_real − mean(all eligible); year 2024/2025 means; holdout descriptive emp_p.

## Cost / capture hurdle — secondary only (not gate)

Frozen friction proxy (two-sided, ATR units): **F = 0.50**

```text
net = R_fwd - 2F
p_net_pos = P(net > 0)
```

Report p_net_pos and mean(net) for compress vs all / vs null mean — **descriptive**. Do not retune F after peek.

Harder magnitude band (descriptive): P(R_fwd ≥ 5), P(R_fwd ≥ 8).

## First-break sketch — secondary only (not gate)

Box = high/low of bars `[t−7 … t]`.  
First break of box in `(t+1 … t+H)`; `ext_atr` = further extension beyond box in break direction until `t+H`.  
Report mean `ext_atr` compress vs random — **not** a trading rule claim.

## Verdict

- **NULL** / **CANDIDATE** / **UNSTABLE** (2024 & 2025 mean Δ opposite sign vs pool baseline)  
- Forbidden: changing F/H/compression; adding direction filters; Challenge lot rules; promoting secondary first-break to strategy without new lock

## Explicitly closed

H10/H11 side proxies; H8 retune; celestial; Asia+LATER TEST retune.
