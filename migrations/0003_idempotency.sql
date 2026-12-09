-- Durable idempotency records for HTTP writes.
--
-- A row is inserted as "in progress" (status_code = 0) before the operation runs,
-- then completed with the response. A repeat with the same key and the same
-- request returns the stored response and writes nothing. A different request
-- with the same key is refused. Rows are business-scoped.

CREATE TABLE IF NOT EXISTS idempotency_records (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  user_id INTEGER,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  method TEXT NOT NULL,
  path TEXT NOT NULL,
  status_code INTEGER NOT NULL DEFAULT 0,
  response_json TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  UNIQUE (business_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_idempotency_created
  ON idempotency_records (created_at);
