# XAUUSD Copilot v1 — Architecture (LOCKED)

**Status:** SPV **APPROVED — EXECUTE** (2026-09-09)  
**Product:** XAUUSD Trading Operating System (personal decision-support)  
**Not:** BUY/SELL bot, holy-grail predictor, indicator soup  

Parent playbook: [`TPIE_TRADING_PLAYBOOK_v1.md`](TPIE_TRADING_PLAYBOOK_v1.md)

---

## Evolution

| Old | New |
|-----|-----|
| Market → Predict → Entry | Market → Context → Decision → Human |
| Indicator → BUY → loss → more indicators | Data → Understanding → Discipline → Memory → Signal (last) |

---

## Layer order (never invert)

1. **Data** — MT5 bars (validated)  
2. **TPIE Intelligence** — H4 thesis / H1–M15 warning / location  
3. **Decision + WARNING ENGINE** — ADD|HOLD|PROTECT|WAIT|EXIT (+ post-win protect)  
4. **Trader Memory** — profile weaknesses, journal, `decision_history`  
5. **Signal Lab (EXPERIMENTAL)** — scalp `BUY_IF`/`WAIT` only; TPIE can **block** action  

If Signal Lab says setup and TPIE says WAIT → **SIGNAL EXISTS / ACTION BLOCKED**.

---

## Forbidden until Phase 4

RSI, MACD, stochastic, Bollinger soup, ML buy-probability, auto-order, fake winrate %.

Phase 4 Signal Lab allowed inputs only: swing S/R, EMA, candle body/range, TPIE context.

---

## Host & stack

- Navacloud VPS: MT5 terminal + Python (`MetaTrader5`) same machine  
- SQLite: `data/copilot/copilot.db`  
- UI later: Streamlit  
- Research package `src/tpie/` = archive; Copilot = `src/xaucopilot/`

---

## Package layout

```text
src/xaucopilot/
  config.py
  db/schema.sql, repo.py
  collect/mt5_poller.py, validate_feed.py
  tpie/          # Phase 2
  memory/        # Phase 3
  signals/       # Phase 4 EXPERIMENTAL
  risk/
  journal/
  app/           # Streamlit later
config/trader_profile.json
scripts/copilot_validate_feed.py
scripts/copilot_collect.py
docs/DATA_VALIDATION_REPORT.md
```

---

## Schema (v1)

- `bars` — multi-TF OHLCV + optional spread  
- `snapshots` — TPIE state (Phase 2)  
- `signals` — experimental=1 (Phase 4)  
- `positions_manual`, `journal`  
- `decision_history` — copilot vs user action / violation  
- `meta` — health keys  

---

## Roadmap

| Phase | Scope |
|-------|--------|
| **0.5** | Feed validation → `DATA_VALIDATION_REPORT.md` |
| **1** | Collector → SQLite `bars` + health (this execute) |
| **2** | TPIE brain + WARNING ENGINE + Radar |
| **3** | Memory + journal + decision_history |
| **4** | Scalp Signal Lab under veto |

### Killer feature (Phase 2+)

**Daily Market Briefing** (~07:00 WIB): H4/H1, levels, scenario A/B, current state — partner diskusi, not auto-click.

---

## Success metrics

Not signal winrate.  
→ WAIT compliance, Jan-29 violation count, bar freshness &lt; 2 min.
