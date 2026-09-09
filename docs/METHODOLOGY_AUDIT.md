# Methodology audit (response to ChatGPT review)

Date: 2026-09-07 (updated after verify pass)  
Scope: harden research before treating prior A–E / astrology trading claims as locked.

**Canonical verify output:** [`docs/HARDENING_VERIFY_REPORT.md`](HARDENING_VERIFY_REPORT.md)  
**Historical run stamp:** [`experiments/STATUS.md`](../experiments/STATUS.md) → `PRE-HARDEN / INVALID FOR EVIDENCE`

## Verdict alignment

ChatGPT’s core message is correct:

> Research engine is largely ready; trading system is not. Make experiments harder to fool ourselves.

We already ran a full “kitchen-sink” astrology Model E (skyfield). That run is **historically useful** but **not methodologically clean** for claiming incremental astro edge.

## Checklist (post-verify)

| # | Item | Status |
|---|------|--------|
| 1 | Label leakage into features | PASS — features first; labels use future OHLC only |
| 2 | Feature leakage | PASS — spot-check families OK |
| 3 | Model selection validation-only | PASS — valid AUC lock |
| 4 | Test untouched for decisions | PASS going forward (report-only) |
| 5 | WF eval_set | PASS — inner train holdout |
| 6 | Label purge | PASS — bar `i+horizon` timestamp (gap-aware); smoke OK |
| 7 | Label dual-hit / first-hit | **BLOCKER** — not locked; see verify report |
| 8 | Backtest entry | **FIXED this pass** — next bar open (was same-bar close) |
| 9 | Spread/slippage | Assumed baseline only |
| 10 | Experiment journal | Partial — no git/data hash / status enum yet |
| 11 | Multiple-testing taxonomy | Partial — STATUS.md manual stamp only |
| 12 | Astro before baseline | Prior E = PRE-HARDEN / exploratory |

## SAFE TO RUN official rebaseline?

**NO** — until label dual-hit semantics locked + journal status/repro fields improved.

Next after blockers: **label grid on VALID only**. Model A = control, not automatic winner.
