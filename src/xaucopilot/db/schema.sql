-- XAUUSD Copilot v1 — SQLite schema (Phase 1+)
-- No signals required for Phase 1.

PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS bars (
  symbol TEXT NOT NULL,
  tf TEXT NOT NULL,
  ts_utc TEXT NOT NULL,
  open REAL NOT NULL,
  high REAL NOT NULL,
  low REAL NOT NULL,
  close REAL NOT NULL,
  tick_vol REAL,
  spread_pts REAL,
  ingested_at TEXT NOT NULL,
  PRIMARY KEY (symbol, tf, ts_utc)
);

CREATE INDEX IF NOT EXISTS idx_bars_tf_ts ON bars (tf, ts_utc);

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- Phase 2+
CREATE TABLE IF NOT EXISTS snapshots (
  ts_utc TEXT PRIMARY KEY,
  price REAL,
  h4_thesis TEXT,
  h1_warning TEXT,
  m15_location TEXT,
  state TEXT,
  reasons_json TEXT,
  compression_flag INTEGER DEFAULT 0,
  ingested_at TEXT NOT NULL
);

-- Phase 3+
CREATE TABLE IF NOT EXISTS decision_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_utc TEXT NOT NULL,
  copilot_state TEXT,
  copilot_action TEXT,
  user_action TEXT,
  result_r REAL,
  violation INTEGER DEFAULT 0,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  trade_date TEXT NOT NULL,
  balance REAL,
  h4 TEXT,
  h1 TEXT,
  setup TEXT,
  entry REAL,
  sl REAL,
  risk_usd REAL,
  state TEXT,
  result_r REAL,
  violate_sl INTEGER DEFAULT 0,
  violate_add INTEGER DEFAULT 0,
  boredom_entry INTEGER DEFAULT 0,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS positions_manual (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  side TEXT NOT NULL,
  entry REAL NOT NULL,
  sl REAL,
  opened_at TEXT NOT NULL,
  note TEXT
);

-- Phase 4 EXPERIMENTAL
CREATE TABLE IF NOT EXISTS signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_utc TEXT NOT NULL,
  mode TEXT NOT NULL,
  bias TEXT,
  zone_lo REAL,
  zone_hi REAL,
  trigger_txt TEXT,
  sl REAL,
  tp_json TEXT,
  confidence REAL,
  reasons_json TEXT,
  experimental INTEGER NOT NULL DEFAULT 1
);

-- Execution Agent v1 — comprehensive evaluation logs (Phase A simulator+)
CREATE TABLE IF NOT EXISTS agent_trades (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_mode TEXT NOT NULL DEFAULT 'simulator',
  symbol TEXT NOT NULL,
  side TEXT NOT NULL,
  lot REAL NOT NULL,
  status TEXT NOT NULL,
  entry_price REAL,
  entry_ts_utc TEXT,
  entry_ts_wib TEXT,
  sl_price REAL,
  sl_initial REAL,
  tp_price REAL,
  exit_price REAL,
  exit_ts_utc TEXT,
  exit_ts_wib TEXT,
  exit_reason TEXT,
  risk_points REAL,
  result_points REAL,
  result_r REAL,
  result_usd REAL,
  mfe_points REAL,
  mae_points REAL,
  mfe_r REAL,
  mae_r REAL,
  duration_sec REAL,
  decision_action_entry TEXT,
  setup_score_entry INTEGER,
  bias_entry TEXT,
  h4_entry TEXT,
  h1_entry TEXT,
  m15_entry TEXT,
  m5_entry TEXT,
  zone_lo REAL,
  zone_hi REAL,
  invalidation REAL,
  reasons_entry_json TEXT,
  plan_entry_json TEXT,
  score_parts_entry_json TEXT,
  decision_full_entry_json TEXT,
  memory_entry_json TEXT,
  decision_action_exit TEXT,
  setup_score_exit INTEGER,
  h4_exit TEXT,
  h1_exit TEXT,
  m15_exit TEXT,
  decision_full_exit_json TEXT,
  reject_reason TEXT,
  violation_no_sl INTEGER DEFAULT 0,
  violation_add INTEGER DEFAULT 0,
  violation_grid INTEGER DEFAULT 0,
  violation_other TEXT,
  notes TEXT,
  trade_uid TEXT,
  tp_logic TEXT DEFAULT 'RUNNER',
  bid_entry REAL,
  ask_entry REAL,
  spread_entry_usd REAL,
  bid_exit REAL,
  ask_exit REAL,
  spread_exit_usd REAL,
  commission_usd REAL DEFAULT 0,
  slippage_points REAL DEFAULT 0,
  slippage_usd REAL DEFAULT 0,
  result_gross_usd REAL,
  result_net_usd REAL,
  result_gross_r REAL,
  result_net_r REAL,
  cost_usd_total REAL,
  management_state TEXT,
  h1_warning_flag TEXT,
  snapshot_entry_path TEXT,
  snapshot_exit_path TEXT,
  journal_text TEXT,
  post_category TEXT,
  post_review_text TEXT,
  mt5_ticket INTEGER,
  mt5_order_retcode INTEGER,
  exit_mode TEXT,
  equity_phase TEXT,
  tp_target_points REAL,
  partial_done INTEGER DEFAULT 0,
  remaining_lot REAL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_trades_status ON agent_trades (status, entry_ts_utc);

CREATE TABLE IF NOT EXISTS agent_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_utc TEXT NOT NULL,
  ts_wib TEXT NOT NULL,
  trade_id INTEGER,
  event_type TEXT NOT NULL,
  symbol TEXT,
  price REAL,
  action TEXT,
  setup_score INTEGER,
  position_status TEXT,
  message TEXT,
  payload_json TEXT,
  FOREIGN KEY(trade_id) REFERENCES agent_trades(id)
);

CREATE INDEX IF NOT EXISTS idx_agent_events_ts ON agent_events (ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_agent_events_trade ON agent_events (trade_id);

CREATE TABLE IF NOT EXISTS agent_equity (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts_utc TEXT NOT NULL,
  ts_wib TEXT NOT NULL,
  account_mode TEXT NOT NULL,
  balance REAL NOT NULL,
  equity REAL NOT NULL,
  open_pnl_usd REAL,
  closed_pnl_usd REAL,
  dd_pct REAL,
  open_trade_id INTEGER,
  note TEXT
);
