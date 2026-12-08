# VyapaarMate — development status

Last updated: 8 December 2026. This file is the requirement-by-requirement record
against the product blueprint. It separates **working**, **partial**, **blocked by a
missing external dependency** and **not built**, and names the evidence for each.

The blueprint document itself is not stored in this repository; the matrix below is
reconstructed from the product definition, `README.md` and `docs/ARCHITECTURE.md`.
Where the original scope and the shipped code differ, the code wins and the gap is
listed.

## What this pass added

| Area | Added |
| --- | --- |
| Live catalogue | The matcher now reads names, prices and **stock from SQLite** (`repositories.catalogue_for_matching`). It previously read stock from `products.json`, so a second order after an approval could see stale stock. |
| Catalogue operations | Add SKU, change price, receive stock, write off stock, teach a local alias — all persisted, audited, and visible to the matcher immediately. |
| Stock ledger | `stock_movements` table; every stock change (opening, sale, restock, damage, return, adjustment, cancellation) carries a before/after balance, actor, note and order id. |
| Payments | `payments` table and Record payment: reduces `customers.unpaid_minor`, refuses overpayment, writes an audit row. Credit limits can be set per customer. |
| Order lifecycle | Cancel a completed order with a compensating stock return, post-commit verification, ledger rows and `CANCELLED` state. |
| Bills | Printable HTML bill per completed order, generated from the stored order, explicitly not a GST invoice. |
| Reporting | Reports page: completed revenue, units sold, stock value, credit exposure, sales by product, sales CSV, order CSV. |
| Tests | 98 offline tests (was 80), including inventory, payments, cancellation, bills, paise prices and live-stock matching. |

## Requirement matrix

### Order intake

| Requirement | Status | Evidence |
| --- | --- | --- |
| Paste a customer message in English / Tanglish / Tamil script / Hindi | **Working** | `services/extraction.py`, `services/language.py`, `tests/test_extraction.py`, `tests/test_language.py` |
| Multi-product messages with quantities, units and pack sizes | **Working** | 65-row benchmark; pack-trap group has 0 false matches |
| Ambiguous message asks a clarifying question instead of guessing | **Working** | `services/matching.py` abstain/confirm rules; benchmark abstain column |
| Voice input (speech-to-text) | **Blocked** | No local `whisper` on PATH and no paid STT authorised. `services/speech_service.py` raises `NotConfigured` with the reason; UI says so; paste-transcript works. |
| Photo / scanned list (OCR) | **Blocked** | Same: no local `tesseract`, no paid OCR. `services/ocr_service.py`; UI states the reason. |
| WhatsApp / SMS intake | **Blocked** | No channel connected. Replies are copyable drafts in `services/response_service.py`; nothing is sent. |

### Catalogue and inventory

| Requirement | Status | Evidence |
| --- | --- | --- |
| Catalogue the matcher reads (names, prices, live stock) | **Working** | `order_engine.catalogue(conn, business)` → `repositories.catalogue_for_matching`; `tests/test_inventory.py` |
| Add a SKU | **Working** | `repositories.create_product`, Catalogue → Price and new SKU |
| Change a price | **Working** | `repositories.set_product_price`, audited with before/after |
| Receive stock | **Working** | `services/inventory_service.restock`, ledger reason `restock` |
| Write off / correct stock | **Working** | `services/inventory_service.adjust`, refuses negative balances |
| Stock history explainable per SKU | **Working** | `stock_movements`; Catalogue page ledger and Reports page |
| Local names / aliases taught by the shop | **Working** | `product_aliases` + `repositories.save_alias`, merged into matching in `order_engine._merge_aliases` |
| Low-stock / reorder thresholds and alerts | **Not built** | No reorder level column or alert rule. The dashboard shows stock but does not warn. |
| Multi-location / godown stock | **Not built** | One business, one stock pool. |
| Batches, expiry dates, barcodes | **Not built** | No batch or expiry model. |
| Supplier records and purchase orders | **Partial** | Stock receipts are recorded with a free-text note, but there is no supplier entity, purchase order or payable. |

### Matching and decisions

| Requirement | Status | Evidence |
| --- | --- | --- |
| SIE retrieval with per-candidate evidence | **Working** | `services/sie_client.py`, `services/matching.py`, real API, cached |
| Deterministic thresholds, abstain, ambiguity margin, pack conflict | **Working** | `config.py`, `tests/test_matching.py` |
| Alias evidence with an order-context requirement | **Working** | `_has_order_context`, D6 in `docs/DECISIONS.md` |
| Degraded matcher is labelled, never presented as real | **Working** | Hashed fallback + `degraded=True` shown in the sidebar and trace |
| Benchmark against a keyword baseline, reproducible | **Working** | `benchmarks/run_benchmark.py`, dataset sha256 in each report |

### Business rules and credit

| Requirement | Status | Evidence |
| --- | --- | --- |
| Customer-specific prices | **Working** | `services/rules_service.py`, `customer_prices`/`prices_json` |
| Credit limit, unpaid balance, cash-only | **Working** | `apply_rules`; every hold names its reason |
| Record a payment and reduce outstanding | **Working** | `repositories.record_payment`, `tests/test_payments.py` |
| Payment ledger | **Working** | `payments` table, Customers page |
| Set or change a customer's credit limit, add a customer | **Working** | `repositories.save_customer` |
| Distributor minimum order | **Working** | `DISTRIBUTOR_MIN_ORDER_PAISE` rule |
| Credit ageing, statements, automatic overdue blocks | **Not built** | Balance is a single number; no due dates or ageing buckets. |
| Discounts, schemes, GST and tax computation | **Not built** (out of scope) | Bills state they are not GST invoices. |

### Order lifecycle

| Requirement | Status | Evidence |
| --- | --- | --- |
| Draft order persisted before any stock moves | **Working** | `order_engine.prepare_order`, `tests/test_persistence.py` |
| Human approval is the only path to stock movement | **Working** | `core/approval.commit`, `tests/test_approval.py` |
| Post-commit verification and idempotency | **Working** | Re-read of order + stock; double-click returns a replay |
| Reject an order | **Working** | `core/approval.reject` |
| Cancel a completed order and return stock | **Working** | `core/approval.cancel`, `tests/test_lifecycle.py` |
| Printable bill per completed order | **Working** | `services/invoice_service.py`, Order history |
| Packing / dispatch / delivery tracking | **Not built** | Lifecycle ends at `COMPLETED`; no courier, route or delivery status. |
| Returns with partial quantities | **Partial** | Cancellation returns the whole order; there is no per-line partial return. |

### Trust, audit and operations

| Requirement | Status | Evidence |
| --- | --- | --- |
| Guard layer treats the message as data | **Working** | `services/guard_service.py`, injection scenario 5 |
| Append-only audit trail | **Working** | `audit_events`; every prepare, approval, cancellation, payment, stock and price write |
| Orders, stock and payments survive restart | **Working** | SQLite WAL; `tests/test_persistence.py` |
| Reports: revenue, units, stock value, exposure, CSVs | **Working** | Reports page; `repositories.sales_by_product`, `completed_totals` |
| Time-series charts and period comparisons | **Not built** | Totals only; no date-range analysis. |
| Staff accounts and roles beyond the seeded owner | **Not built** | One seeded owner; no login, no role enforcement. |
| Multi-business / multi-tenant | **Not built** | Schema is business-scoped but the UI serves one seeded business. |
| Automated backup / restore | **Not built** | SQLite file plus CSV exports; no scheduled backup. |
| Cloud deployment | **Not built** | Runs locally on Streamlit; no hosting configuration. |

### Explicitly out of scope

Accounting, GST filing, payroll, ERP integration, a chatbot interface and a React
rewrite are not part of this build. The Streamlit desk is the product surface.

## Test and verification record

* `.venv/bin/python -m pytest -q` → **98 passed** (offline, fake SIE client, sockets
  blocked).
* Live dashboard on `127.0.0.1:8501` after this pass:
  * Dashboard renders 7 stored orders, 257 units, 3 on hold.
  * Product catalogue shows the live table, stock/price/alias tabs and the stock
    ledger; two ledger rows written during verification (`restock +5`, `damage -1`
    on P008) were read back and rendered.
  * Customers renders credit operations and the payment form without error.
  * Reports renders ₹190 completed revenue across 2 completed orders, 6 units,
    stock value and credit exposure.
  * Order history renders the status filter, CSV export, order expanders, and for a
    completed order a **Download bill** button and a **Cancel order** form.
  * No `StreamlitDuplicateElementKey` / traceback on those pages.
* Not verified live: submitting the stock/payment/cancel forms through the browser
  (the automated browser could not reliably scroll to the widgets). The same service
  and repository calls are covered by the 98 tests, and the ledger writes were
  exercised against the live database and re-read on the page.

## Next feasible work, in priority order

1. Per-line partial returns, and delivery/dispatch status on the order.
2. Reorder levels and a low-stock panel driven by the ledger.
3. Credit ageing (due dates, overdue blocks) and customer statements.
4. Supplier and purchase-order records feeding the existing restock ledger.
5. Time-series reporting over the existing orders table.
6. Voice/OCR once a local engine is approved and installed.
