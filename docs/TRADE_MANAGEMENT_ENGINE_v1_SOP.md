# Trade Management Engine v1 — SOP (human)

Status: **Embedded in** `docs/TPIE_TRADING_PLAYBOOK_v1.md` (FINAL OPS).  
State glossary for live use.

## States

```text
ADD → HOLD → PROTECT → WAIT → EXIT
```

| State | One-liner |
|-------|-----------|
| **ADD** | May add risk — thesis + H1/M15 + phase OK |
| **HOLD** | In trade; let runner breathe; no add |
| **PROTECT** | Large open R or early warning — forbid ADD; optional tighten SL |
| **WAIT** | No new risk; post-win / uncertainty / no area |
| **EXIT** | Flatten — SL or thesis dead (H4 flip = last confirm) |

## Hierarchy

- **H4** = thesis  
- **H1/M15** = early warning (stop ADD before H4 flips)  
- **SL** = final protection  
- After big win → **PROTECT → WAIT**, never default ADD
