# XAUUSD Trading Copilot — Decision Engine v2 (DESIGN LOCK)

**Status:** SPV-aligned DESIGN — **do not implement Signal Lab until Phase 3 Memory is live**  
**Date:** 2026-09-09  
**Parent:** [`XAUUSD_COPILOT_v1_ARCHITECTURE.md`](XAUUSD_COPILOT_v1_ARCHITECTURE.md), [`TPIE_TRADING_PLAYBOOK_v1.md`](TPIE_TRADING_PLAYBOOK_v1.md)

---

## Product sentence (locked)

Not: “AI that finds the best entry.”  
Yes: **AI Market Analyst + Trading Assistant** that scores the situation and outputs a **structured plan** (`BUY_IF` / `SELL_IF` / `WAIT` / `NO_TRADE`) under **TPIE veto**.

---

## User vision → SPV revision

| User want | SPV shape |
|-----------|-----------|
| Continuous update | Collector loop + snapshot refresh (already) |
| “When to BUY/SELL” | **Plan + conditions**, not forced click |
| Confidence % | **Setup Score /100** (criteria met) — **not** win probability |
| Scalp / Intraday / Swing | **3 separate engines** — never mix TFs |
| Indicators that fit Adjie | Minimal set per mode (no soup) |

---

## Architecture

```text
MT5 DATA
   |
Market Intelligence (bars)
   |
   +-- TPIE Brain (hakim) ----+
   |                          |
   +-- Signal Lab v2 ---------+--> Decision Engine --> Recommendation
         | Scalping
         | Intraday
         | Swing
```

If TPIE state ∈ {WAIT, PROTECT, EXIT} → UI may show idea but banner:

**SIGNAL EXISTS / ACTION BLOCKED**

---

## Three modes (never mixed)

### 1) Scalping (priority — M5/M15)

**Context (from TPIE):** H4 thesis, H1 warning, vol  
**Structure:** swing H/L, S/R, prior day H/L  
**Momentum:** EMA20/50, candle body, range expansion  
**Trigger:** rejection / engulf / micro BOS on M5  

**Forbidden in v1 Signal Lab:** RSI/MACD/BB/stoch soup pile-on.

**Output shape:**

```text
SCALPING MODE
Bias: BUY | SELL | NEUTRAL
Setup Score: 74/100
Status: WAIT FOR ENTRY | READY | BLOCKED_BY_TPIE
BUY/SELL ZONE: ...
Need: M5 rejection ...
Invalidation: ...
Avoid: chasing above ...
Reasons: [bullet list]
```

### 2) Intraday (H1/H4 + M15)

Bias + Scenario A/B + key levels + WAIT/HOLD. No M5 noise as primary.

### 3) Swing (H4/D1)

Trend / hold / “fresh entry not ideal if extended” — wait pullback.

---

## Setup Score (not “87% win”)

Max 100. Example scalp long composition (frozen later in code):

| Component | Points |
|-----------|--------|
| H4 alignment | +25 |
| H1 momentum agree | +20 |
| M15 location (pullback) | +20 |
| M5 trigger present | +15 |
| Structure clear | +10 |
| Spread/risk penalty | −0…10 |
| TPIE PROTECT/WAIT | hard block ADD (score may still show) |

Label in UI: **Setup Score** — “criteria satisfied”, **not** probability of profit.

---

## Decision tree (scalp)

1. TPIE thesis UNCLEAR → `NO_TRADE`  
2. Behavior big-win / PROTECT → `WAIT` (plan only)  
3. H1 CAUTION → no ADD; plan status `BLOCKED` or `WAIT`  
4. Chase location → `WAIT`  
5. Pullback + H1 OK → Bias = thesis side; Status `WAIT FOR ENTRY` until M5 trigger  
6. Trigger + score ≥ threshold (TBD, e.g. 70) → `READY` (human still clicks)  
7. Break invalidation → idea dead  

---

## Dashboard pages (target)

1. Market Radar (Phase 2 — done)  
2. Trader Memory + Journal (Phase 3)  
3. Mode tabs: Scalp | Intraday | Swing (Phase 4)  
4. Morning Brief auto text (Phase 2 partial / Phase 4 schedule)

---

## Phase order (locked)

| Phase | Status |
|-------|--------|
| 0.5–1 Feed + bars | DONE |
| 2 TPIE Radar | DONE |
| **3 Memory + Journal** | **NEXT IMPLEMENT** |
| 4 Signal Lab (this design) | After Phase 3 |
| Auto-order EA | OUT OF SCOPE |

---

## Anti-patterns

- Fake winrate / “BUY 90%”  
- Mixing scalp indicators into swing  
- Indicator fishing after one loss  
- Overriding TPIE WAIT with Signal Lab BUY
