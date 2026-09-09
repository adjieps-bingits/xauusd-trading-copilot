# DATA VALIDATION REPORT — XAUUSD Copilot

- generated_utc: `2026-09-09T09:24:36.962057+00:00`
- generated_wib: `2026-09-09T16:24:36.962057+07:00`
- **verdict: INVALID_OR_CHECK**

- error: `MT5 initialize failed: (-10003, 'IPC initialize failed, MetaTrader 5 x64 not found')`

## Source

- Source note: `MetaTrader5 package present; terminal IPC failed`
- Terminal: `None`
- Account: `None` @ `None`
- Symbol: **`None`**
- Digits: `None` point=`None`
- Spread: `None` pts (~ price `None`)

## Timezone

```json
{
  "wib": "Asia/Jakarta",
  "now_utc": "2026-09-09T09:24:36.962057+00:00",
  "now_wib": "2026-09-09T16:24:36.962057+07:00"
}
```

## Candle integrity

## Decision

```json
{
  "feed_usable_for_collector": false,
  "next": "Open Exness MT5 (x64) on this machine (or Navacloud VPS), login, enable Algo Trading, then: python scripts/copilot_validate_feed.py [--mt5-path PATH_TO_terminal64.exe]"
}
```

Phase 0.5 only — no RSI/MACD/signals.
