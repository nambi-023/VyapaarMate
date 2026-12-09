# VyapaarMate — repository audit (M0)

Date: 9 December 2026
Baseline commit: `7a0915c343ca1913a7d520b2cbdce5f6ed03e7f2`
Working tree at audit time: uncommitted changes from the previous build pass.
Test baseline: `.venv/bin/python -m pytest -q` → **98 passed in 2.37s**.
Method: every file below was read, and the suite was executed. Nothing here is
inferred from a document alone.

Tag key:

- **VERIFIED** — seen in source and, where stated, exercised by a test run.
- **PARTIAL** — some code exists, but the workflow is not complete.
- **NOT BUILT** — no code.
- **BLOCKED** — needs an external dependency or founder approval.
- **DOC ONLY** — claimed in documentation, not found in code.

## 1. Repository structure (VERIFIED)

| Path | Lines | Role |
| --- | --- | --- |
| `app.py` | 2,232 | all Streamlit screens; calls services directly |
| `order_engine.py` | 423 | message → lines → decisions → rules → draft |
| `matcher.py` | — | compatibility adapter over `services/matching.py` |
| `config.py` | 49 | thresholds, paths, demo fixtures |
| `core/` | — | state machine, verified approval/cancel |
| `services/` | — | extraction, SIE client, matching, guard, rules, language, aliases, replies, inventory, invoices, speech, OCR |
| `database/` | 916 | connection/schema, all SQL |
| `data/` | — | seed, demo customers, aliases, DB (gitignored) |
| `tests/` | 18 files | 98 offline tests |
| `benchmarks/` | — | 65-row dataset, runner, reports (gitignored) |
| `docs/` | 3 files | architecture, decisions, (this audit added in M0) |

Entry points: `streamlit run app.py`, `python order_engine.py` (CLI), and the
benchmark runner. There is no HTTP entry point before M1.

## 2. Feature inventory against the blueprint (VERIFIED unless tagged)

### Order intake
- Multi-product text extraction in English, Tanglish, Tamil script and Hindi: **VERIFIED**, `tests/test_extraction.py`, `tests/test_language.py`.
- Pack-size and quantity parsing with an explicit "assumed" flag: **VERIFIED**.
- Ambiguity → clarification instead of a guess: **VERIFIED**, `tests/test_matching.py`.
- Voice input: **BLOCKED** — no local engine, paid STT not approved. `services/speech_service.py` raises `NotConfigured`.
- OCR of photos/scans: **BLOCKED** — same reason, `services/ocr_service.py`.
- WhatsApp/SMS intake: **BLOCKED** — no channel. Replies are copyable drafts only.
- Multi-message stitching, PDF/spreadsheet intake, duplicate detection: **NOT BUILT**.

### Catalogue and inventory
- Catalogue read by the matcher from SQLite (names, prices, live stock): **VERIFIED**, `repositories.catalogue_for_matching`, `tests/test_inventory.py`.
- Add SKU, change price, restock, write off, teach alias: **VERIFIED**.
- Append-only stock ledger with before/after balance: **VERIFIED**, `stock_movements`.
- Low-stock/reorder thresholds: **NOT BUILT**.
- Multiple locations/godowns: **NOT BUILT** — one scalar `products.stock_qty`.
- Batches, expiry, FEFO, barcodes, unit conversions: **NOT BUILT**.
- Supplier records and purchase orders: **NOT BUILT** (stock receipts carry a free-text note only).

### Matching and decisions
- SIE retrieval with per-candidate evidence: **VERIFIED**, real client + disk cache.
- Deterministic thresholds, abstain, margin, pack conflict: **VERIFIED**, single-sourced in `config.py`.
- Degraded mode labelled, never shown as a real score: **VERIFIED**, `degraded=True`.
- Reproducible benchmark with dataset hash: **VERIFIED**, but 65 agent-authored rows, not human-reviewed (**DOC ONLY** as a product accuracy claim).

### Business rules, credit, payments
- Customer prices, credit limit, unpaid balance, cash-only, distributor minimum: **VERIFIED**, `services/rules_service.py`.
- Payments reduce outstanding; overpayment refused; payment ledger: **VERIFIED**, `payments`.
- Add/update customer and credit limit: **VERIFIED**.
- Due dates, credit ageing, statements, automatic overdue blocks: **NOT BUILT** — one balance number, no date.
- Discounts, schemes, GST: **NOT BUILT** (stated out of scope; bills say "not a GST invoice").

### Order lifecycle
- Draft persisted before stock moves: **VERIFIED**.
- Human approval is the only path to stock movement: **VERIFIED**, `core/approval.py`.
- Post-commit verification and idempotent replay: **VERIFIED**, `tests/test_approval.py`, `tests/test_idempotency.py`.
- Reject and cancel with stock return: **VERIFIED**, `tests/test_lifecycle.py`.
- Printable local bill: **VERIFIED**, `services/invoice_service.py`.
- Packing, dispatch, delivery, POD, COD: **NOT BUILT** — lifecycle ends at `COMPLETED`.
- Partial per-line returns: **PARTIAL** — cancellation returns the whole order.

### Trust, audit, operations
- Guard treats the message as data; injection strings create no order: **VERIFIED**.
- Append-only audit trail for prepare, approve, reject, cancel, payment, stock, price: **VERIFIED**.
- Data survives restart (WAL): **VERIFIED**, `tests/test_persistence.py`.
- Reports: revenue, units, stock value, exposure, CSVs: **VERIFIED**.
- Time-series and period comparisons: **NOT BUILT**.
- Staff accounts, login, roles: **NOT BUILT** — one seeded owner row, no authentication.
- Multi-business: **PARTIAL** — every row has `business_id` and most queries filter, but the UI serves one seeded business and the caller is not authenticated.
- Branches: **NOT BUILT**.
- Migrations: **NOT BUILT** — schema is created by `CREATE TABLE IF NOT EXISTS` at import.
- Backup/restore, monitoring, deployment: **NOT BUILT**.

## 3. Architecture and dependency graph (VERIFIED)

`app.py` imports `order_engine`, `core.approval`, `core.state_machine`, `data.seed`,
`database.*`, `services.*` and calls them in-process. `order_engine` imports the
matching, rules, guard, extraction, language, reply and SIE modules. Repositories
hold every SQL statement. There is no API, no service container, no dependency
injection and no request context.

External dependencies: Superlinked SIE (`BAAI/bge-m3`) only. Speech and OCR are
absent. No paid service is called at runtime. Test dependencies: pytest. No HTTP
framework before M1.

Duplicated logic found: CSV builders and report assembly exist only in `app.py`
(now moved behind `application/reports.py`); customer lookup is duplicated between
`services/customer_service.py` (global) and the business-scoped repository reads
(the global one remains for the desk until M2). No price or stock arithmetic is
duplicated.

## 4. Database schema and migration status (VERIFIED)

Tables: `businesses`, `users`, `customers`, `products`, `product_aliases`,
`orders`, `order_items`, `approvals`, `audit_events`, `stock_movements`,
`payments`. Indexes on order status, order date, stock product, payments customer
and order items.

Money is integer paise in `*_minor` columns. Quantities are integers, so
fractional units (metres, loose goods) are **NOT BUILT**. Timestamps are UTC ISO
strings.

Migration status: **NOT BUILT**. There is no `schema_migrations` table, no version
files and no upgrade path. `init_db()` applies the whole schema on every start.

## 5. Tests (VERIFIED)

98 test functions in 18 files; run result 98 passed. They cover extraction,
matching rules, the engine, state machine, persistence, approval, idempotency,
rules, language, replies, guardrails, audit, config, origins of the matcher,
inventory, payments, cancellation and bills.

Not covered: HTTP, authentication, authorization, tenancy isolation, concurrency,
migrations, backup/restore, accessibility, performance, real speech/OCR, WhatsApp,
and human-reviewed multilingual accuracy.

## 6. Functionality that must be preserved

`prepare_order(text, ...)`, `process_order(product_request, quantity)`,
`match_product(text)`, verified approval, the stock/payment ledgers, the state
machine, the guard, the audit trail, the offline test harness and the Streamlit
screens. The M1 work adds packages beside them and changes no existing behaviour.

## 7. Gaps against the approved v2 plan

| Area | Status before M1 | Consequence |
| --- | --- | --- |
| API boundary | **NOT BUILT** | No web/mobile client can share operations |
| Application use-cases | **NOT BUILT** | Logic is reachable only in-process |
| Typed contracts | **NOT BUILT** | No stable request/response schema |
| Trace id / error contract | **NOT BUILT** | Failures have no common shape |
| Authentication | **NOT BUILT** | API must stay on loopback |
| Roles/permissions | **NOT BUILT** | Only a seeded owner row |
| Branch/location stock | **NOT BUILT** | One stock pool |
| Migrations | **NOT BUILT** | No production upgrade path |
| PostgreSQL | **NOT BUILT** | SQLite only |
| Concurrency guarantees | **PARTIAL** | `BEGIN IMMEDIATE` exists; no two-writer test |
| PWA | **NOT BUILT** | Streamlit only |
| UX specification | **NOT BUILT** | No tested mobile flow |

## 8. Security and authorization risks (VERIFIED)

1. **No authentication.** Anyone with local access to the Streamlit port can read
   and write business data. The API therefore binds loopback only and exposes no
   writes.
2. **No caller identity.** Audit rows use the string `"owner"`. `users` has one row
   and no password.
3. **Business id is not from an authenticated principal.** Repositories filter by
   business, but the id is chosen by the calling code. M2 must resolve it from a
   membership row and add tenant-isolation tests.
4. **No CSRF/CORS policy** is needed yet because there is no browser API client;
   M2 adds them with the session cookie.
5. SQL is parameterised throughout; no string-built SQL was found apart from fixed
   column names in `update_status`.
6. The guard treats messages as data; documents and images are not accepted yet.

## 9. External dependencies and costs

| Dependency | Cost | Status |
| --- | --- | --- |
| Superlinked SIE | existing key, free tier; per-call limits not verified | working |
| Local speech engine | free if installed | absent, blocked |
| Local OCR (`tesseract`) | free if installed | absent, blocked |
| WhatsApp Business | provider charges, approval needed | not connected |
| PostgreSQL | free/local | not installed |
| FastAPI/uvicorn/Pydantic/httpx | free, open source | installed in M1 |

## 10. What could not be checked

- No live SIE call was made during this audit (tests use a fake client; the
  benchmark needs the real API key).
- No browser form submission was exercised for stock/payment/cancel in the
  previous pass; service calls and database reads were verified instead.
- Benchmark labels are agent-authored and have not been human-reviewed.
- No distributor user has tested any flow.

## 11. M0 conclusion and M1 scope

The prototype is internally consistent and its verified operations are real. The
missing pieces are platform pieces, not domain rewrites: an application boundary,
typed HTTP contracts, authentication, migrations, branches, PostgreSQL and a PWA.
M1 adds the application layer and a read-only API without changing a working
behaviour; it is the base for M2's schema and identity work.
