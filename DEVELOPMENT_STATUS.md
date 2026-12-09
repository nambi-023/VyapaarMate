# VyapaarMate — development status

Last updated: 9 December 2026. This file is the requirement-by-requirement record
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

## v2 platform build (M0–M1 complete)

| Stage | Status | Evidence |
| --- | --- | --- |
| M0 Baseline and audit | **Done** | `docs/AUDIT.md`; baseline commit `7a0915c`; 98 tests passed before any change |
| M1 Application layer + read-only API v1 | **Done** | `application/`, `api/`; typed schemas; one error shape; `X-Trace-ID`; OpenAPI at `/docs`; GET-only test; 122 tests pass |
| M2 Migrations, auth, business/branch context | **Done** | `migrations/0001`–`0002`; `python -m database.migrate`; scrypt login, HttpOnly session, CSRF, 7-role matrix, memberships; API reads now need a session; 149 tests pass |
| M3 Write endpoints | **Done** | `POST /orders`, approve, reject, cancel, payment, stock; `Idempotency-Key`; role checks; 409 state/idempotency conflicts; two-connection no-oversell test; 166 tests pass |
| M4 UX spec, prototype, frontend ADR | **Done** | `docs/UX_SPEC.md`; static `prototype/` with six tasks; expert walkthrough in `docs/UX_TEST.md`; 19 screenshots in `docs/ux/`; D25 frontend ADR; no production code changed |
| M5–M6 PWA | **Done** | `web/` shell, manifest, service worker, offline draft queue; walked through in `docs/PWA.md`; `tests/test_pwa.py` |
| M7 PostgreSQL | **Done** | Dialect wrapper, connection pool, PostgreSQL migrations `0001`–`0004`, atomic stock and order claim; 184 tests pass on both backends plus 5 PostgreSQL race tests. Record: `docs/POSTGRES.md` |
| M8 Workflow waves W1–W5 | **W1 complete, W2–W5 open** | W1 returns, dispatch, POD, partial delivery/backorder, swaps and COD in `docs/WORKFLOWS_W1.md`; 25 new tests. Batches/expiry, suppliers/payables, ageing and period BI are still absent |
| M9 Production readiness | **Partial** | Backup/restore, login throttle, load check, security headers, secure-cookie switch, readiness report in `docs/M9_READINESS.md`. Not production-ready: no HTTPS, monitoring, CI, PostgreSQL backup or native-speaker review |

M1 detail: the API binds loopback only. M2 adds the session and role checks, so a
business route without a cookie returns 401. `GET /capabilities` and `/health` stay
public and report speech/OCR availability honestly.

M3 limits, stated plainly:

* `idempotency_records` never expires. A production build needs a retention job.
* A crash between the domain commit and the stored response leaves a row at
  status 0; the client gets 409 `idempotency_in_progress` until it is cleared.
  An outbox can make the two writes atomic later.
* The CSRF token is returned at login and `/me`; a browser client must keep it in
  memory and send `X-CSRF-Token` on writes.

M4 limits, stated plainly:

* No distributor was available, so the record is an **expert walkthrough**, not
  usability testing with users. `docs/UX_TEST.md` says so and lists what the
  method cannot show.
* The prototype has sample data in `app.js`. It does not call the API and writes
  nothing. Every result is labelled as a prototype result.
* Navigation and page titles switch between Tamil, English and Hindi (23 keys).
  Body copy does not, and no speaker reviewed the wording.
* The empty, error and offline states in the specification are not built in the
  prototype. Suppliers and Delivery are honest placeholders.
* One device class only: Chromium at 390, 320 and 1280 px. No real phone, soft
  keyboard, screen reader or slow network.
* Cancel order, bill preview, statement and the empty-order state were rendered
  but not clicked in the walkthrough.

M2 limits, stated plainly:

* One branch. `business_memberships.branch_id` is stored but no branch table exists
  until 0003, so it is always null.
* The desk signs in to the user's default business. The API accepts an optional
  `business_id` on login and refuses a business with no membership, but there is no
  business-switcher screen yet.
* There is no staff-management screen. Roles and memberships exist in the database
  and are enforced, but an owner cannot yet invite or edit a staff member from the
  UI.
* The first visit claims the owner account. Until a password is set, anyone with
  local access could claim it; the API is loopback-only for that reason. Add
  deployment-time bootstrap before any shared host.
* Login has no rate limit or lockout yet; that belongs to the M9 security pass.
* `secure=False` on the cookie is correct only for local HTTP.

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
| Low-stock / reorder thresholds and alerts | **Partial** | `products.reorder_level` (migration `0004`), low-stock card on the PWA home screen and the desk dashboard. No email or push alert. |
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
| Packing / dispatch / delivery tracking | **Working (W1)** | `deliveries`, `delivery_items`, `delivery_events`; POD required; status history; `docs/WORKFLOWS_W1.md` |
| Returns with partial quantities | **Working (W1)** | Per-line partial returns, resellable or damaged, refunds, wrong-item swaps |
| Partial deliveries and backorders | **Working (W1)** | Delivery summary computes remaining per line; `has_backorder` |
| COD handling | **Partial (W1)** | Expected and collected amounts recorded; no payment row and no automatic money movement |

### Trust, audit and operations

| Requirement | Status | Evidence |
| --- | --- | --- |
| Guard layer treats the message as data | **Working** | `services/guard_service.py`, injection scenario 5 |
| Append-only audit trail | **Working** | `audit_events`; every prepare, approval, cancellation, payment, stock and price write |
| Orders, stock and payments survive restart | **Working** | SQLite WAL; `tests/test_persistence.py` |
| Reports: revenue, units, stock value, exposure, CSVs | **Working** | Reports page; `repositories.sales_by_product`, `completed_totals` |
| Time-series charts and period comparisons | **Not built** | Totals only; no date-range analysis. |
| Staff accounts and roles beyond the seeded owner | **Partial** | Login, scrypt, sessions, CSRF and a 7-role matrix are working and tested. No staff-management screen, no invitations, no rate limit. |
| Multi-business / multi-tenant | **Partial** | `business_memberships` is the access check; cross-business reads return 404 and login refuses an unjoined business. The desk still serves one default business; no switcher; one branch. |
| Automated backup / restore | **Not built** | SQLite file plus CSV exports; no scheduled backup. |
| Cloud deployment | **Not built** | Runs locally on Streamlit; no hosting configuration. |

### Explicitly out of scope

Accounting, GST filing, payroll, ERP integration, a chatbot interface and a React
rewrite are not part of this build. The Streamlit desk is the product surface.

## M7 pass (9 December 2026)

Added `database/dialect.py` (SQLite/PostgreSQL wrapper with `RETURNING id`
lastrowid, placeholder and function translation, and a connection pool),
PostgreSQL migrations `0001`–`0004`, backend selection through
`VM_DATABASE_URL`, atomic `UPDATE ... RETURNING` stock changes, a conditional
order claim inside approval, 5 PostgreSQL-specific tests and
`tools/check_schema_parity.py`. Full record and limits: `docs/POSTGRES.md`.

* `pytest -q` → **184 passed** (SQLite).
* `VM_TEST_DATABASE_URL=... pytest -q` → **184 passed** (real PostgreSQL 16.2,
  one schema per test, dropped after).
* `pytest tests/test_postgres.py` → **5 passed**.
* Schema parity → **14 tables, same columns**.
* Live API on PostgreSQL → health `postgres`, owner setup, prepare ₹50 order,
  approve `verified: true`, stock 60 → 58.

## Test and verification record

* `.venv/bin/python -m pytest -q` → **166 passed** (offline, fake SIE client,
  sockets blocked). The 98 pre-M1 tests are unchanged; 24 cover M1, 27 cover
  migration/auth/tenancy, and 17 cover the write endpoints and concurrency.
* Live database upgrade: `python -m database.migrate --status` reported `0001`
  and `0002` applied, a plain `python -m database.migrate` reported no pending work,
  and the existing data
  survived (10 orders, 3 customers, 1 user now `owner@local`, 1 owner membership).
* Live auth service on a throwaway database: setup required → owner created →
  session resolved with 11 owner permissions → a delivery role has only
  `orders.read` → a login into a business with no membership was refused with
  `wrong_business` → logout made the token resolve to `None`.
* Live API: `/health` returned 200 and `authenticated`; `/products` without a
  cookie returned 401 `not_signed_in`; setup with a short password returned 422;
  OpenAPI lists POST only for `/auth/setup`, `/auth/login`, `/auth/logout`.
* Live desk: the sign-in/first-run screen rendered with the name, email, password
  and confirm fields and the "Create owner account" button. The browser console
  showed no errors.
* M3 live HTTP flow on a throwaway database (`VM_DB_PATH`) against a second API on
  port 8601: setup → prepare order 1 (P007, 5000 paise) → approve verified
  (stock 60→58) → the same approve key replayed with `Idempotent-Replay: true`
  and stock still 58 → cancel returned stock to 60 → payment 5000 left C002 at
  275000 paise → a write without a session returned 401 `not_signed_in`.
* Live database upgraded to `0003` with 10 existing orders intact. The live API
  lists writes only for the planned paths; the desk still serves HTTP 200.
* Live API on `127.0.0.1:8600` after M1: `/health` returned `read-only` with an
  `X-Trace-ID`; `/products` returned integer `price_paise` and live stock;
  `/capabilities` named the missing speech and OCR engines; `/reports/summary`
  returned the live totals; an unknown SKU returned the standard 404 body; `POST
  /api/v1/orders` returned 405. The OpenAPI document is asserted GET-only by test.
* M4 prototype served on `127.0.0.1:8610` and walked through end to end at 390,
  320 and 1280 px: all six tasks passed; the console stayed clean; the initial
  payload is 17.5 KB gzip with no third-party request; no horizontal scroll at
  320 px; every control is at least 44 px; sampled contrast 5.3–6.5:1. The
  walkthrough found twelve defects, all fixed before this record; details and
  screenshots are in `docs/UX_TEST.md` and `docs/ux/`.
* `pytest -q` after M4: **166 passed**. M4 changed no Python and no test.
* M5–M6 walkthrough on a throwaway database (API on 8601): setup → prepare →
  approve (stock 60 → 40, verified) → clarification for an unknown product →
  second order and approval (18 → 16) → stock receipt (10 → 30) → payment refused
  (overpayment 422) and accepted (2,800 → 2,300) → reports (₹690, 22 units) and
  both CSVs → Tamil and Hindi switching → offline draft queued and flushed on
  restart → "Send now" for a second draft → "Server unavailable" shell with a
  retry. Full record in `docs/PWA.md`.
* Backup drill on the live database: backup `integrity: ok` (10 orders, 13 lines,
  10 products, 3 customers, 7 movements, 20 audit rows), restore to a new file
  with the same counts. `tests/test_backup.py` covers backup, verify, restore and
  the refusal to overwrite without `--force`.
* Load check (`tools/loadtest.sh`, ApacheBench, one worker, SQLite): `GET
  /api/v1/products` 200 requests at concurrency 10 → 201 req/s, p50 49 ms, p99
  78 ms, 0 non-2xx; `GET /health` → 247 req/s, p50 40 ms, p99 52 ms. Reads only;
  no write, multi-user or SIE timing measurement.
* Login throttle: five wrong passwords then a correct one returns 429
  `too_many_attempts` with `retry_after`; covered by test.
* M7 on 9 December 2026: a real PostgreSQL 16.2 server was started on loopback
  (bundled test server), the full suite passed on it (184), the 5 PostgreSQL
  race/migration tests passed, schema parity reported 14 tables with the same
  columns, and a live API run prepared and approved an order with stock 60 → 58.
  See `docs/POSTGRES.md`. Earlier blocker text is obsolete.
* Live Streamlit desk on `127.0.0.1:8501` still serves (HTTP 200). Its screens were
  not re-rendered visually in this pass because no UI code changed.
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

## M5–M9 pass (9 December 2026)

Added: a plain static PWA served by the API at `/app` (no framework, per D25);
manifest and service worker with shell-only caching; first-run setup and login in
the browser; Ask → review → approve; inventory receive/adjust; customer payments;
reports with CSV links; settings; Tamil/English/Hindi labels; an honest offline
draft queue; reorder levels (migration `0004`); `tools/db_backup.py`;
`tools/loadtest.sh`; login throttling after five wrong passwords.

Found and fixed while walking the PWA through a throwaway database:

* A spurious 401 when the PWA loaded six reads at once: one shared SQLite
  connection was interleaved between request threads. Requests now take a
  per-request lock (`api/deps.py`). This serialises database access.
* `list_orders` omitted `customer_id`, so every listed order showed "Walk-in".
* Order lines stored the whole customer message as `raw_name`; the matched
  product phrase is stored instead.
* UI fixes: filter after approval, ledger duplicate order id, `₹₹`, English
  fallback after switching language, queue panel on Ask, retry on the
  "Server unavailable" screen, tag wrapping.

Limits stated plainly: no real phone, screen reader or install prompt was tested;
no Lighthouse score; translation is partial and unreviewed; M7 and M8 are not
delivered; M9 covers backup/restore, login throttle and a read-only load check
only. See `docs/PWA.md`, `docs/M9_READINESS.md` and `docs/BUILD_HANDOFF.md`.

## Next feasible work, in priority order

1. **M8 W1** — partial returns, dispatch/delivery, proof of delivery, backorders,
   COD handling.
2. **M8 W2–W5** — batches/expiry, suppliers and payables, credit ageing, period BI.
3. **M9 rest** — HTTPS and secure cookies, log retention, monitoring, CI, and a
   write-path load test with more than one worker.
4. **M2b (small)** — staff screen: invite a user, assign a role, revoke a
   membership.
5. Voice/OCR/WhatsApp only when a local or approved provider exists.
