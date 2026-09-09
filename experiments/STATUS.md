# Experiment status registry

Append-only. Do not delete historical runs.

| Pattern | status |
|---------|--------|
| All runs before first-hit lock (`first_hit_v1`, 2026-09-07) | `PRE-HARDEN / INVALID FOR EVIDENCE` |
| Astro pilot / min_prob grids / confluence | same — historical only |
| `locked_rule_v2` LATER_ANY | `TEST_FAIL_DO_NOT_DEPLOY` |
| Month-end / day_flip / Asia ORB claim | `NULL_CHAPTER_CLOSED` |
| **LUNAR CHAPTER (H1–H5)** | **`CLOSED` (2026-09-08)** |
| Time cycle H-cycle v1 | `NULL` — (`20260908_093117`) |
| Major turn interval H7 | `NULL` — (`20260908_093455`) |
| **TIME / CELESTIAL CHAPTER** | **`FORMALLY CLOSED`** — `docs/TPIE_v1_LESSONS.md` |
| Gold expansion H8 | `NULL` + saturated — (`20260908_094647`) |
| Gold tail event H9 | `CANDIDATE` — (`20260908_095323`) |
| Gold tail direction H10 | `NULL` — (`20260908_095807`) |
| Gold tail mechanism H11 | `NULL` — (`20260908_100353`) |
| Gold tail capture H12 | `CANDIDATE` — (`20260908_100846`) |
| Gold tail capture execution H13 | `NULL` — (`20260908_101449`) |
| **TPIE v1 RESEARCH CHAPTER** | **`FROZEN` (2026-09-08)** — `docs/TPIE_v1_FINAL_FINDINGS.md` |
| **MRIE v1** (Momentum Regime Intelligence) | **ACTIVE** — Phase 1 `REGIME_DISCOVERY_v1` LOCKED |
| Regime discovery Phase 1 | `NULL` — (`20260909_072449`); emp_p=0.07; acc≈0.268 < maj≈0.321; RANGE≈empty |
| Regime intradaday transition MRIE v2 | `NULL` — (`20260909_073139`); emp_p=0.17; acc≈0.288 < maj≈0.321; QUIET=0 |
| January 26 case study | `PORTRAIT_FLAG` — (`20260909_073652`); discount h4_hhhl |
| Momentum control state | `NULL` — (`20260909_074308`); acc≈0.341 < maj≈0.376; emp_p=0.31 |
| Trade Decision Framework SOP | `DRAFT LOCK` — human playbook; not proven edge |
| TDF execution research | `NULL` **CLOSED** — (`20260909_075116`); SL≠edge claim |
| January trade reconstruction | `RECONSTRUCTION_DONE` + `DIVERGENCE_HIGH` — (`20260909_080607`); day29 still ALLOW≈57% |
| Trade Management Engine SOP | `DRAFT LOCK` — ADD/HOLD/PROTECT/EXIT (human process) |
| Position management research | `NULL` — (`20260909_084054`); **A > D > C > B**; insight: hold-H4 > mech protect |
| **TPIE Trading Playbook v1** | **FINAL OPS (SPV approved)** — `docs/TPIE_TRADING_PLAYBOOK_v1.md` |
| **XAUUSD Copilot v1** | **Phase 2 TPIE Radar** — snapshot + Streamlit; Signal Lab still locked |

Machine stamp: `python scripts/stamp_preharden_status.py`

## Active stance (2026-09-09)

### Research closed
Prediction · TDF expectancy · PM fishing

### Live
- Playbook FINAL OPS
- **Copilot Phase 2:** TPIE brain + WARNING ENGINE + Market Radar (`scripts/copilot_snapshot.py`, `scripts/copilot_dashboard.py`)
- Killer: Daily/session brief text in Radar
- Phase 4 Signal Lab still forbidden until SPV unlocks
