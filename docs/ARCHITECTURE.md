# VyapaarMate — architecture

A single-process Streamlit app over a local SQLite file, with one external
dependency: Superlinked SIE for embeddings. Everything that decides money, stock or
credit is deterministic Python; the model is used only to propose candidate SKUs.

```
customer message
      │
      ▼
┌─────────────────┐   blocked → REJECTED, no order row, audit row written
│ services/guard  │──────────────────────────────────────────────────────┐
└─────────────────┘                                                      │
      │ ok                                                               │
      ▼                                                                  │
┌─────────────────┐   "rendu kilo aashirvaad maavu, oru litre oil"      │
│ extraction      │   → [Line(qty=2, phrase="aashirvaad maavu", …)]     │
│ (no network)    │                                                      │
└─────────────────┘                                                      │
      │                                                                  │
      ▼                                                                  │
┌─────────────────┐   embeddings (cached) + alias/exact-name evidence   │
│ services/       │   → [Candidate(sku, score, evidence)] per line      │
│ sie_client +    │                                                      │
│ matching        │   decide(): abstain / needs_confirmation / match    │
└─────────────────┘                                                      │
      │                                                                  │
      ▼                                                                  │
┌─────────────────┐   customer price, credit limit, unpaid balance,     │
│ rules_service   │   cash-only, distributor minimum → RuleOutcome[]    │
└─────────────────┘                                                      │
      │                                                                  │
      ▼                                                                  │
┌─────────────────┐   draft order + items + audit rows                 │
│ order_engine    │   status AWAITING_HUMAN_APPROVAL (or hold/clarify)  │
│ + repositories  │                                                      │
└─────────────────┘                                                      │
      │                                                                  │
      ▼  operator clicks Approve                                        │
┌─────────────────┐   BEGIN IMMEDIATE: re-check stock, decrement,      │
│ core/approval   │   approval row, audit rows, status transitions;    │
│                 │   then re-read order + stock and compare with      │
│                 │   intent → Verification(verified=True/False)       │
└─────────────────┘                                                      │
      │                                                                  │
      ▼                                                                  │
   COMPLETED (or the transaction rolled back and nothing changed)  ◄─────┘
```

## Layers

| Layer | Module | Responsibility | Never does |
| --- | --- | --- | --- |
| Input guard | `services/guard_service.py` | length, control chars, injection and price-tamper patterns | decide products |
| Extraction | `services/extraction.py` | segments → `Line(raw, product_phrase, quantity, qty_assumed, unit, pack_*)` | call the network |
| Embedding | `services/sie_client.py` | encode text, disk cache, timeout, retry, degraded flag | hide a failure |
| Retrieval + decision | `services/matching.py` | `candidates()`, `decide()`, pack handling, `line_quantity()` | touch the database |
| Language | `services/language.py` | script/marker detection → `ta` / `ta-en` / `hi` / `en` | translate with a model |
| Aliases | `services/aliases.py`, `data/aliases.json` | shop-taught local names as evidence | invent aliases |
| Business rules | `services/rules_service.py` | prices, credit, hold reasons | let the model decide credit |
| Inventory | `services/inventory_service.py` | restock, write-off, reason validation | change stock without a ledger row |
| Bills | `services/invoice_service.py` | printable bill from the stored order | compute tax or invent a line |
| Customers | `services/customer_service.py` | read demo customer records | store real PII |
| Replies | `services/response_service.py` | ta/hi/en draft text for the actual status | claim a message was sent |
| Engine | `order_engine.py` | orchestrate the above, persist the draft | commit stock |
| Approval | `core/approval.py` | the only transition to `COMPLETED` | trust its own return value |
| State machine | `core/state_machine.py` | allowed transitions, legacy↔canonical names | allow an illegal jump |
| Persistence | `database/connection.py`, `database/repositories.py` | WAL SQLite, schema, all SQL | contain business rules |
| Application use-cases | `application/*` | reads, draft preparation, reports, one `ActorContext` | speak HTTP or render widgets |
| HTTP API | `api/*` | typed contracts, error shape, trace id, loopback-only reads | compute prices, stock or credit |
| UI | `app.py` | render, collect the operator's decision | compute prices or stock |

## Data model (`database/connection.py`)

`businesses`, `users` (email, scrypt password hash, active flag), `products`
(stock as integers), `customers` (credit limit and unpaid balance in paise),
`customer_prices`, `orders` (status, language, total_paise, idempotency_key),
`order_items` (raw_name, product_id, requested_qty, approved_qty, confidence,
status), `approvals`, `audit_events`, `product_aliases`, `stock_movements`,
`payments`, `business_memberships` (user, business, role, branch, default),
`sessions` (sha256 token, CSRF token, expiry, revoked_at) and
`idempotency_records` (key, request hash, status, stored response).

`business_memberships` is the access authority: a user may act only in a business
where a membership row exists, with the role named there. `users.business_id` stays
for compatibility but is never the check. `sessions` stores only a hash of the
cookie token, so a database copy cannot be replayed as a login.

`stock_movements` is append-only: `delta`, `balance_after`, `reason` (`opening`,
`sale`, `restock`, `damage`, `return`, `adjustment`, `cancellation`), `order_id`,
actor and note. Every change to `products.stock_qty` is written in the same
transaction as its ledger row. `payments` stores each receipt with the resulting
balance; a correction is a negative payment, never a deleted row.

Money is stored as integer **paise** everywhere (`*_paise`, `*_minor`). Statuses are
stored canonical (`AWAITING_APPROVAL`, `COMPLETED`, `REJECTED`, `ON_HOLD`,
`NEEDS_CLARIFICATION`, …) and mapped to the UI's legacy names in
`core.state_machine.to_legacy`.

## Migrations (M2)

`migrations/NNNN_name.sql` files are applied in order by
`python -m database.migrate`. `schema_migrations` records the version, filename,
sha256 and time. A second run is a no-op; editing an applied file raises
`MigrationError` instead of drifting. `init_db()` now calls the same runner, so a
fresh database, a test database and the existing prototype all reach the same
schema by one path. `0001_baseline.sql` is the pre-M2 schema (written with
`IF NOT EXISTS`); `0002_auth.sql` adds credentials, memberships and sessions and
backfills the existing owner as `owner@local` with an owner membership;
`0003_idempotency.sql` adds the write ledger. The planned 0004 adds branches and
stock locations, and 0005 returns and dispatch.

## Authentication and roles

`auth/passwords.py` hashes with `hashlib.scrypt` and a random salt; the stored
string carries its parameters. `auth/service.py` sets the owner password only
while no active user has one (`setup_required`), then issues a 32-byte token. The
API puts it in an HttpOnly, SameSite=Lax cookie and stores only its sha256. A
request resolves the token to the *current* membership and permission set, so a
revoked session or a changed role applies on the next request.

Roles: owner, manager, operator, warehouse, salesperson, delivery, accountant.
`auth/permissions.py` is the matrix; `ActorContext.require()` enforces it inside
the use-cases, not in the UI. Unknown roles grant nothing. Logout requires the
`X-CSRF-Token` issued at login; the same check guards every future write.

## Order state machine

```
RECEIVED → VALIDATING → AWAITING_APPROVAL → APPROVED → EXECUTING → COMPLETED
       ↘ NEEDS_CLARIFICATION ↗           ↘ REJECTED         ↘ CANCELLED
       ↘ ON_HOLD ↗                                            (stock returned)
```

`assert_transition()` raises on anything not listed in `core.state_machine.ALLOWED`,
so a bug cannot walk an order from `REJECTED` to `COMPLETED`.

## Decision rules (`services/matching.py`)

| Condition | Decision |
| --- | --- |
| best score < 0.50 | `abstain` → clarification |
| pack in the message differs from the catalogue pack | `needs_confirmation` |
| best − second < 0.04 | `needs_confirmation` |
| otherwise | `match` |

Every decision returns `reasons[]`, which the UI shows under "Why these matches".
Alias hits are evidence: a shop-taught alias that maps to exactly one SKU becomes
decisive (floor 0.78) only when the message also carries a quantity, a unit or
another word; a bare ambiguous word is only nudged (+0.05) and stays a clarification.

## Verification and idempotency

`core/approval.commit()` opens `BEGIN IMMEDIATE`, recomputes the expected stock
itself, applies the decrement, writes a `sale` ledger row, approval + audit rows,
commits, and then re-reads the order and stock from the database.
`Verification.verified` is the result of that comparison, not of the code path
having run. A second call with the same idempotency key returns
`idempotent_replay=True` and writes nothing.

`core/approval.cancel()` is the compensating action for a completed order: only
`COMPLETED → CANCELLED` is allowed, each approved quantity is returned with a
`cancellation` ledger row, and the same post-commit re-read must match before it
reports success.

## API boundary (M1)

`api/main.py` mounts a read-only v1 under `/api/v1`. Every route depends on
`api.deps.get_context`, which resolves the business on the server and returns an
`ActorContext`; no route accepts a business id from the client. Reads go through
`application/`, never through SQL written in a route.

| Route | Returns |
| --- | --- |
| `GET /health` | status, version, database, mode `authenticated` |
| `GET /capabilities` | SIE model plus the real speech/OCR availability |
| `GET /products`, `/products/{sku}` | catalogue with integer `price_paise` and live stock |
| `GET /stock/movements?limit=` | the stock ledger |
| `GET /customers`, `/customers/{key}` | balances in paise, available credit |
| `GET /orders?status=&limit=`, `/orders/{id}` | orders with items resolved to SKU |
| `GET /reports/summary`, `/reports/sales.csv`, `/reports/orders.csv` | totals and exports |
| `POST /orders` | prepare and store a draft (permission `orders.write`) |
| `POST /orders/{id}/approve`, `/reject`, `/cancel` | verified lifecycle (permission `orders.approve`) |
| `POST /customers/{key}/payments` | record a payment (permission `payments.write`) |
| `POST /stock/movements` | restock or write off (permission `stock.write`) |

Every response carries `X-Trace-ID`. Failures use one shape:
`{"error": {"code", "message", "details", "trace_id"}}` with 401, 403, 404,
405, 409, 422 or 500 as the status. A write without a session is 401; without the
CSRF header 403; into a state that does not allow it 409 `invalid_state`; against
another business 404. Money is integer paise in JSON; CSV columns are in rupees and
say so. The server refuses a non-loopback bind without `VM_API_ALLOW_REMOTE=1`.

### Idempotency and concurrency

Every write needs `Idempotency-Key` (8-128 safe characters). `api/idempotency.py`
commits a row at status 0 before the operation runs, then stores the response and
status. A repeat with the same method, path and canonical body returns that
response with `Idempotent-Replay: true`. A different request under the same key is
409 `idempotency_conflict`; a still-running one is 409 `idempotency_in_progress`.
A failed operation deletes its row, so a corrected retry can run. One process-wide
lock protects the shared connection from interleaving.

Approval keeps its own `orders.idempotency_key`; the API derives it from the HTTP
key. Two separate processes are guarded by SQLite `BEGIN IMMEDIATE` plus
`busy_timeout`, and `tests/test_concurrency.py` proves that two approving
connections cannot take the same last unit.

## Honest failure paths

* SIE timeout/error → retry twice → deterministic hashed vector, `degraded=True`.
  The sidebar and the trace say degraded; the score is labelled a fallback.
* `whisper`/`tesseract` absent → `NotConfigured` with a reason. The UI shows the
  reason and offers paste-transcript. No transcript or scan is ever fabricated.
* No customer selected → walk-in rules (no credit), stated in the trace.

## Frontend prototype (M4)

`prototype/` is a static client: `index.html` (markup, inline SVG sprite,
dialogs), `app.css` (mobile-first theme, phone drawer, sheet dialogs, focus
ring) and `app.js` (sample data, one `state` object, one render function per
screen, one delegated click handler, a 23-key ta/en/hi label table). It has no
dependency, no build step and no network access. It is served as plain files
(`python -m http.server`) for review; the file-preview tool serves only the HTML,
so the CSS and JS came back 404 there.

The prototype is not wired to the API. `state.stock`, `state.customers` and
`state.orders` stand in for `GET /api/v1/...`; approvals, payments and stock
movements only change that object and reset on reload. Every result says it is a
prototype result, and the hold, over-limit and overpayment paths refuse the same
things the server refuses.

M5 keeps this DOM and replaces the data layer: the six read paths become `fetch`
calls, the writes send the session cookie, `X-CSRF-Token` and an
`Idempotency-Key`, and the sample `state` becomes the render cache. FastAPI mounts
the directory; `manifest.webmanifest` and a service worker add the installable
shell and the offline draft queue. See D25 in `docs/DECISIONS.md`.

Measured: 17.8 KB gzip total, zero third-party requests, no horizontal scroll at
320 px, all interactive controls at least 44 px, sampled contrast 5.3–6.5:1. The
walkthrough is in `docs/UX_TEST.md`; screenshots are in `docs/ux/`.

## Tests

`tests/conftest.py` installs a fake SIE client, sets `VM_EMBED_CACHE=0` and blocks
sockets, so the suite is offline and fast (~16 s, 166 tests):

| File | Covers |
| --- | --- |
| `test_extraction.py` | numerals, packs, quantities, segmentation |
| `test_matching.py` | thresholds, ambiguity margin, pack conflict, alias evidence |
| `test_order_engine.py` | single and multi-line drafts, legacy shim |
| `test_state_machine.py` | illegal transitions raise |
| `test_persistence.py` | schema survives a fresh connection (process restart) |
| `test_approval.py` | no commit without approval; stock change verified |
| `test_idempotency.py` | double approval writes once |
| `test_rules.py` | credit, cash-only, price override, distributor minimum |
| `test_language.py` / `test_responses.py` | detection and ta/hi/en replies |
| `test_guardrails.py` / `test_audit.py` | injection strings create nothing; every commit has audit rows |
| `test_config.py`, `test_matcher.py` | thresholds single-sourced; matcher adapter contract |
| `test_inventory.py` | restock/write-off ledger, live DB catalogue, new SKU and price |
| `test_payments.py` | payments reduce outstanding, overpayment refused, limits |
| `test_lifecycle.py` | cancellation returns stock, bills from the stored order |
| `test_application.py` | use-cases: engine contract, business scoping, paise, limits |
| `test_api.py` | routes, error shape, trace id, login required, no business writes |
| `test_api_auth.py` | setup, login, cookie, CSRF, expiry, business isolation |
| `test_auth.py` | scrypt, sessions, role matrix, revoke, cross-business refusal |
| `test_migrations.py` | fresh, repeat, upgrade, partial and tampered migrations |
| `test_api_writes.py` | permissions, idempotency replay, state conflicts, money, stock |
| `test_concurrency.py` | two connections cannot oversell the last unit |
