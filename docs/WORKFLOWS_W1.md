# M8 W1 — returns, dispatch and delivery

Status: **COMPLETE for W1** (implemented and tested). Later waves (batches, expiry,
suppliers, ageing, period BI) are not in this document and are still open.

## What was built

| Capability | Where | Notes |
| --- | --- | --- |
| Partial and complete customer returns | `application/returns.py` | Per line and per quantity; cannot exceed the approved quantity minus what was already returned |
| Resellable vs damaged returns | `application/returns.py` | Resellable goes back to stock with a `return` ledger row. Damaged is received then written off with a `damage` row, so the net stock is unchanged and the ledger still explains it |
| Refunds | `application/returns.py` | `none`, `cash` (recorded, not paid) or `credit` (reduces the customer's outstanding balance and writes a negative `credit_note` payment row). No money moves automatically |
| Wrong-item swaps | `application/returns.py` | A `wrong_item` return can name a replacement SKU and quantity; the returned item comes back and the replacement leaves stock with a `swap_out` ledger row |
| Dispatch records | `application/delivery.py` | Courier, route, tracking number, COD amount, chosen lines and quantities |
| Partial delivery and backorders | `application/delivery.py` | `GET /orders/{id}/delivery-summary` computes ordered, delivered, dispatched, returned and remaining per line; `has_backorder` is true while a line remains |
| Proof of delivery | `application/delivery.py` | A delivery cannot become `DELIVERED` without a receiver name |
| Delivery status and history | `application/delivery.py` | `PENDING → DISPATCHED → DELIVERED | FAILED`, retry from `FAILED`, cancel; every change writes a `delivery_events` row |
| COD handling | `application/delivery.py` | Expected and collected amounts are recorded; collected cannot exceed expected, and no payment row or balance change is created |
| API | `api/routes.py` | Six new routes, all session + CSRF + `Idempotency-Key` on writes |
| PWA | `web/app.js`, `web/index.html` | Live Delivery screen, dispatch sheet, POD/COD sheet, return sheet with condition, refund and swap fields; shell cache `vm-shell-v12` |
| Permissions | `auth/permissions.py` | New `returns.write` and `delivery.write`; owner/manager all, operator/warehouse both, salesperson returns only, delivery role `delivery.write` + `orders.read`, accountant neither |

## Database migrations

* `migrations/0005_returns_delivery.sql`
* `migrations/postgres/0005_returns_delivery.sql`

New tables: `deliveries`, `delivery_items`, `delivery_events`, `returns`,
`return_items`, with indexes on order/status/delivery/return. Schema parity check:
19 tables, same columns on SQLite and PostgreSQL.

## API endpoints added

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/api/v1/orders/{id}/deliveries` | `delivery.write` |
| GET | `/api/v1/deliveries` | `orders.read` |
| GET | `/api/v1/deliveries/{id}` | `orders.read` |
| POST | `/api/v1/deliveries/{id}/status` | `delivery.write` |
| GET | `/api/v1/orders/{id}/delivery-summary` | `orders.read` |
| POST | `/api/v1/orders/{id}/returns` | `returns.write` |
| GET | `/api/v1/returns` | `orders.read` |
| GET | `/api/v1/returns/{id}` | `orders.read` |

## Tests

* `tests/test_returns.py` — 12 tests: partial return, over-return refused, damaged
  write-off, credit and cash refunds, credit above the balance refused, swap,
  swap without stock, non-completed order, other business, missing permission.
* `tests/test_delivery.py` — 9 tests: partial delivery and backorder, two
  dispatches completing an order, POD required, COD bounds, illegal transition,
  failed-then-retried, nothing left to deliver, draft order refused, other
  business, missing permission.
* Four API tests in `tests/test_api_writes.py`: dispatch → POD → COD → summary →
  idempotent replay; return with credit refund; delivery role allowed to update a
  delivery but not prepare an order; accountant refused a return.

Results:

* SQLite: **208 passed, 5 skipped**.
* PostgreSQL 16.2: **213 passed** (all 208 plus the 5 PostgreSQL tests).
* OpenAPI write allow-list updated, so a new write route fails a test until it is
  reviewed.

## Manual verification (Chromium, PWA on 127.0.0.1:8604, throwaway database)

1. Signed in, opened Menu → Delivery. The screen listed delivery #1 for order #1
   with route `North`, courier `Local auto` and COD ₹50.00.
2. Opened delivery #1, chose `DELIVERED`, entered receiver `Ravi`, left COD at
   ₹50, saved. The list then showed **DELIVERED**, `received by Ravi` and
   `collected ₹50.00`; the history row was written.
3. Opened completed order #2 → **Record return**, set quantity 1, reason
   `customer changed mind`, refund `credit` ₹25. Result: Return #1 appeared with
   `CREDIT ₹25.00`, and Kumar Provision's outstanding balance changed from
   ₹2,800.00 to ₹2,775.00 on the Customers screen.
4. No console errors; all new reads returned 200.

Screenshot: `docs/ux/20-delivery-w1-390.png`.

## Known limits

* No delivery route optimisation, driver assignment or live tracking.
* COD is recorded only; no payment row is created when the driver collects cash.
  The owner still records the receipt on the Customers screen.
* A return is financial paper: cash refunds are not paid by the software, and a
  credit refund is limited by the current outstanding balance.
* Returns do not reopen the order; the order stays `COMPLETED` and the return is a
  separate record. Cancelling the whole order remains a different action.
* No partial-order invoicing or credit-note document. The return row is the record.
* The PWA return/dispatch sheets were tested at one Chromium viewport. They were
  not tested on a real phone or with a screen reader.
* Translation coverage for the new screens is English only so far.
