-- M8 W1: returns, dispatch and delivery. PostgreSQL variant of 0005.

CREATE TABLE IF NOT EXISTS deliveries (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  order_id BIGINT NOT NULL REFERENCES orders(id),
  status TEXT NOT NULL,
  courier TEXT,
  route TEXT,
  tracking_no TEXT,
  pod_name TEXT,
  pod_note TEXT,
  cod_amount_minor BIGINT NOT NULL DEFAULT 0,
  cod_collected_minor BIGINT NOT NULL DEFAULT 0,
  cod_collected_at TEXT,
  dispatched_at TEXT,
  delivered_at TEXT,
  failed_at TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_items (
  id BIGSERIAL PRIMARY KEY,
  delivery_id BIGINT NOT NULL REFERENCES deliveries(id),
  order_item_id BIGINT NOT NULL REFERENCES order_items(id),
  quantity INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_events (
  id BIGSERIAL PRIMARY KEY,
  delivery_id BIGINT NOT NULL REFERENCES deliveries(id),
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS returns (
  id BIGSERIAL PRIMARY KEY,
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  order_id BIGINT NOT NULL REFERENCES orders(id),
  customer_id BIGINT REFERENCES customers(id),
  reason TEXT NOT NULL,
  status TEXT NOT NULL,
  refund_method TEXT NOT NULL DEFAULT 'none',
  refund_minor BIGINT NOT NULL DEFAULT 0,
  replacement_product_id BIGINT REFERENCES products(id),
  replacement_qty INTEGER NOT NULL DEFAULT 0,
  note TEXT,
  actor TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS return_items (
  id BIGSERIAL PRIMARY KEY,
  return_id BIGINT NOT NULL REFERENCES returns(id),
  order_item_id BIGINT NOT NULL REFERENCES order_items(id),
  product_id BIGINT REFERENCES products(id),
  quantity INTEGER NOT NULL,
  condition TEXT NOT NULL,
  unit_price_minor BIGINT,
  line_total_minor BIGINT
);

CREATE INDEX IF NOT EXISTS idx_deliveries_order ON deliveries (order_id);
CREATE INDEX IF NOT EXISTS idx_deliveries_status ON deliveries (status);
CREATE INDEX IF NOT EXISTS idx_delivery_items_delivery ON delivery_items (delivery_id);
CREATE INDEX IF NOT EXISTS idx_delivery_events_delivery ON delivery_events (delivery_id);
CREATE INDEX IF NOT EXISTS idx_returns_order ON returns (order_id);
CREATE INDEX IF NOT EXISTS idx_return_items_return ON return_items (return_id);
