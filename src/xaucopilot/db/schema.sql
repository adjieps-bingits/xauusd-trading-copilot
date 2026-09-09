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
