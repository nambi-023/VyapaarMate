-- Reorder levels for low-stock warnings (W2).
--
-- Nullable on purpose: an existing SKU has no threshold until the shop sets one,
-- and a null must never be read as "zero, therefore always low".

ALTER TABLE products ADD COLUMN reorder_level INTEGER;
