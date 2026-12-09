-- Reorder levels for low-stock warnings (W2). PostgreSQL variant of 0004.

ALTER TABLE products ADD COLUMN IF NOT EXISTS reorder_level INTEGER;
