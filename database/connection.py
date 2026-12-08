"""SQLite connection and schema.

One file database, WAL mode, foreign keys on. Money is stored as integer paise in
`*_minor` columns; quantities as integers. Every business-owned row carries a
`business_id` and every repository query filters on it.

SQLite is right for a single-instance prototype, not a claim of unlimited
concurrency; that limit is stated in docs/ARCHITECTURE.md.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  type TEXT NOT NULL,
  currency TEXT NOT NULL DEFAULT 'INR',
  settings_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  name TEXT NOT NULL,
  role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  key TEXT NOT NULL,
  name TEXT NOT NULL,
  language TEXT,
  credit_limit_minor INTEGER NOT NULL DEFAULT 0,
  unpaid_minor INTEGER NOT NULL DEFAULT 0,
  prices_json TEXT NOT NULL DEFAULT '{}',
  UNIQUE (business_id, key)
);

CREATE TABLE IF NOT EXISTS products (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  brand TEXT,
  pack_size TEXT,
  unit TEXT,
  price_minor INTEGER NOT NULL,
  stock_qty INTEGER NOT NULL,
  UNIQUE (business_id, sku)
);

CREATE TABLE IF NOT EXISTS product_aliases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id INTEGER NOT NULL REFERENCES products(id),
  alias TEXT NOT NULL,
  language TEXT
);

CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  customer_id INTEGER REFERENCES customers(id),
  status TEXT NOT NULL,
  total_minor INTEGER,
  raw_message TEXT NOT NULL,
  language TEXT,
  input_type TEXT NOT NULL DEFAULT 'text',
  created_at TEXT NOT NULL,
  approved_by TEXT,
  idempotency_key TEXT UNIQUE,
  hold_reason TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  product_id INTEGER REFERENCES products(id),
  raw_name TEXT NOT NULL,
  requested_qty INTEGER NOT NULL,
  approved_qty INTEGER,
  unit_price_minor INTEGER,
  match_score REAL,
  match_label TEXT,
  line_total_minor INTEGER,
  status TEXT
);

CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  user_id INTEGER,
  actor TEXT,
  decision TEXT NOT NULL,
  note TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER,
  actor TEXT,
  action TEXT NOT NULL,
  entity_type TEXT,
  entity_id TEXT,
  details_json TEXT,
  created_at TEXT NOT NULL
);

-- Append-only stock ledger. Every change to products.stock_qty is written here in
-- the same transaction, so the stock figure can always be explained.
CREATE TABLE IF NOT EXISTS stock_movements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  product_id INTEGER NOT NULL REFERENCES products(id),
  delta INTEGER NOT NULL,
  balance_after INTEGER NOT NULL,
  reason TEXT NOT NULL,
  order_id INTEGER REFERENCES orders(id),
  actor TEXT,
  note TEXT,
  created_at TEXT NOT NULL
);

-- Customer payments. A payment reduces customers.unpaid_minor and is never
-- deleted; a correction is another payment row with a negative amount.
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id),
  amount_minor INTEGER NOT NULL,
  method TEXT,
  reference TEXT,
  actor TEXT,
  balance_after_minor INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status);
CREATE INDEX IF NOT EXISTS idx_stock_product ON stock_movements (product_id);
CREATE INDEX IF NOT EXISTS idx_payments_customer ON payments (customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders (created_at);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items (order_id);
"""

_CACHE: dict[str, sqlite3.Connection] = {}


def connect(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Process-wide connection for the dashboard (schema ensured once)."""
    key = str(Path(db_path))
    if key not in _CACHE:
        conn = connect(db_path)
        init_db(conn)
        _CACHE[key] = conn
    return _CACHE[key]


def reset_cache() -> None:
    for conn in _CACHE.values():
        conn.close()
    _CACHE.clear()
