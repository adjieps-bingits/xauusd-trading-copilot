# Barrier V2 — execution-aligned labels

Date: 2026-09-07  
Status: implemented; smoke only (no TEST, no cooldown optimization)

## Why

Locked rule backtest (next-open entry) disagreed with barrier_v1 labels
(barriers from signal **close**). Research Q: market expectancy under the
**actual trade path**.

## Semantics (locked)

| Item | Rule |
|------|------|
| Signal | bar `t` close; features only `<= t` |
| Entry | `open[t+1]` |
| ATR | `ATR[t]` (known at signal) |
| SL / TP | `entry ± sl_atr*ATR[t]` / `entry ± tp_atr*ATR[t]` |
| Manage | bars `t+2 … t+1+max_hold` (same as `locked_rule_backtest`) |
| Same-bar TP+SL | **SL first** |
| Neither | **exclude** (NaN) |
| Incomplete | NaN |
| Purge hint | `max_hold + 1` bars after signal |

`barrier_v1` remains available via `semantics_version: barrier_v1` (legacy).

## Leakage checklist

| Check | Expected |
|-------|----------|
| Features use future OHLC | FAIL if found |
| Label uses OHLC only after signal for outcome | OK (v2: after entry) |
| ATR at t uses future | FAIL if ATR peeks |
| TEST used in selection | FAIL |
| Locked rule params retuned on TEST | FAIL |

## Locked rule (unchanged)

See `config/locked_rule.yaml` — do not retune while validating V2.

## Next (after smoke PASS)

Re-baseline VALID with V2 labels **without** changing the locked filter;
then cost/year robustness. No cooldown until V2 expectancy confirmed.
