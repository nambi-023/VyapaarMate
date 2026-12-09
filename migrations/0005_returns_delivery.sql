-- M8 W1: returns, dispatch and delivery.
--
-- A completed order can be delivered in parts and can have customer returns.
-- `deliveries` records the dispatch and its proof of delivery; `delivery_items`
-- says which order lines and quantities that dispatch covers, which is what makes
-- partial deliveries and backorders real. `returns` and `return_items` record a
-- customer return with its condition; a wrong-item swap stores the replacement
-- product on the return.

CREATE TABLE IF NOT EXISTS deliveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  order_id INTEGER NOT NULL REFERENCES orders(id),
  status TEXT NOT NULL,
  courier TEXT,
  route TEXT,
  tracking_no TEXT,
  pod_name TEXT,
  pod_note TEXT,
  cod_amount_minor INTEGER NOT NULL DEFAULT 0,
  cod_collected_minor INTEGER NOT NULL DEFAULT 0,
  cod_collected_at TEXT,
  dispatched_at TEXT,
  delivered_at TEXT,
  failed_at TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  delivery_id INTEGER NOT NULL REFERENCES deliveries(id),
  order_item_id INTEGER NOT NULL REFERENCES order_items(id),
  quantity INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  delivery_id INTEGER NOT NULL REFERENCES deliveries(id),
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS returns (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  order_id INTEGER NOT NULL REFERENCES orders(id),
  customer_id INTEGER REFERENCES customers(id),
  reason TEXT NOT NULL,
  status TEXT NOT NULL,
  refund_method TEXT NOT NULL DEFAULT 'none',
  refund_minor INTEGER NOT NULL DEFAULT 0,
  replacement_product_id INTEGER REFERENCES products(id),
  replacement_qty INTEGER NOT NULL DEFAULT 0,
  note TEXT,
  actor TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS return_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  return_id INTEGER NOT NULL REFERENCES returns(id),
  order_item_id INTEGER NOT NULL REFERENCES order_items(id),
  product_id INTEGER REFERENCES products(id),
  quantity INTEGER NOT NULL,
  condition TEXT NOT NULL,
  unit_price_minor INTEGER,
  line_total_minor INTEGER
);

CREATE INDEX IF NOT EXISTS idx_deliveries_order ON deliveries (order_id);
CREATE INDEX IF NOT EXISTS idx_deliveries_status ON deliveries (status);
CREATE INDEX IF NOT EXISTS idx_delivery_items_delivery ON delivery_items (delivery_id);
CREATE INDEX IF NOT EXISTS idx_delivery_events_delivery ON delivery_events (delivery_id);
CREATE INDEX IF NOT EXISTS idx_returns_order ON returns (order_id);
CREATE INDEX IF NOT EXISTS idx_return_items_return ON return_items (return_id);
