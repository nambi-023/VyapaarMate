-- Baseline schema, PostgreSQL variant of migrations/0001_baseline.sql.
-- Keep the two files in step: a schema change needs a new numbered pair.

CREATE TABLE IF NOT EXISTS businesses (
  id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  type TEXT NOT NULL,
  currency TEXT NOT NULL DEFAULT 'INR',
  settings_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  name TEXT NOT NULL,
  role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  key TEXT NOT NULL,
  name TEXT NOT NULL,
  language TEXT,
  credit_limit_minor BIGINT NOT NULL DEFAULT 0,
  unpaid_minor BIGINT NOT NULL DEFAULT 0,
  prices_json TEXT NOT NULL DEFAULT '{}',
  UNIQUE (business_id, key)
);

CREATE TABLE IF NOT EXISTS products (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  brand TEXT,
  pack_size TEXT,
  unit TEXT,
  price_minor BIGINT NOT NULL,
  stock_qty BIGINT NOT NULL,
  UNIQUE (business_id, sku)
);

CREATE TABLE IF NOT EXISTS product_aliases (
  id BIGSERIAL PRIMARY KEY,
  product_id BIGINT NOT NULL REFERENCES products(id),
  alias TEXT NOT NULL,
  language TEXT
);

CREATE TABLE IF NOT EXISTS orders (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  customer_id BIGINT REFERENCES customers(id),
  status TEXT NOT NULL,
  total_minor BIGINT,
  raw_message TEXT NOT NULL,
  language TEXT,
  input_type TEXT NOT NULL DEFAULT 'text',
  created_at TEXT NOT NULL,
  approved_by TEXT,
  idempotency_key TEXT UNIQUE,
  hold_reason TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
  id BIGSERIAL PRIMARY KEY,
  order_id BIGINT NOT NULL REFERENCES orders(id),
  product_id BIGINT REFERENCES products(id),
  raw_name TEXT NOT NULL,
  requested_qty INTEGER NOT NULL,
  approved_qty INTEGER,
  unit_price_minor BIGINT,
  match_score DOUBLE PRECISION,
  match_label TEXT,
  line_total_minor BIGINT,
  status TEXT
);

CREATE TABLE IF NOT EXISTS approvals (
  id BIGSERIAL PRIMARY KEY,
  order_id BIGINT NOT NULL REFERENCES orders(id),
  user_id BIGINT,
  actor TEXT,
  decision TEXT NOT NULL,
  note TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT,
  actor TEXT,
  action TEXT NOT NULL,
  entity_type TEXT,
  entity_id TEXT,
  details_json TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stock_movements (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  product_id BIGINT NOT NULL REFERENCES products(id),
  delta INTEGER NOT NULL,
  balance_after INTEGER NOT NULL,
  reason TEXT NOT NULL,
  order_id BIGINT REFERENCES orders(id),
  actor TEXT,
  note TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  customer_id BIGINT NOT NULL REFERENCES customers(id),
  amount_minor BIGINT NOT NULL,
  method TEXT,
  reference TEXT,
  actor TEXT,
  balance_after_minor BIGINT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status);
CREATE INDEX IF NOT EXISTS idx_stock_product ON stock_movements (product_id);
CREATE INDEX IF NOT EXISTS idx_payments_customer ON payments (customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders (created_at);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items (order_id);
