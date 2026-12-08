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
| UI | `app.py` | render, collect the operator's decision | compute prices or stock |

## Data model (`database/connection.py`)

`businesses`, `users`, `products` (stock as integers), `customers` (credit limit and
unpaid balance in paise), `customer_prices`, `orders` (status, language, total_paise,
idempotency_key), `order_items` (raw_name, product_id, requested_qty, approved_qty,
confidence, status), `approvals`, `audit_events`, `product_aliases`,
`stock_movements` and `payments`.

`stock_movements` is append-only: `delta`, `balance_after`, `reason` (`opening`,
`sale`, `restock`, `damage`, `return`, `adjustment`, `cancellation`), `order_id`,
actor and note. Every change to `products.stock_qty` is written in the same
transaction as its ledger row. `payments` stores each receipt with the resulting
balance; a correction is a negative payment, never a deleted row.

Money is stored as integer **paise** everywhere (`*_paise`, `*_minor`). Statuses are
stored canonical (`AWAITING_APPROVAL`, `COMPLETED`, `REJECTED`, `ON_HOLD`,
`NEEDS_CLARIFICATION`, …) and mapped to the UI's legacy names in
`core.state_machine.to_legacy`.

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

## Honest failure paths

* SIE timeout/error → retry twice → deterministic hashed vector, `degraded=True`.
  The sidebar and the trace say degraded; the score is labelled a fallback.
* `whisper`/`tesseract` absent → `NotConfigured` with a reason. The UI shows the
  reason and offers paste-transcript. No transcript or scan is ever fabricated.
* No customer selected → walk-in rules (no credit), stated in the trace.

## Tests

`tests/conftest.py` installs a fake SIE client, sets `VM_EMBED_CACHE=0` and blocks
sockets, so the suite is offline and fast (~2 s, 98 tests):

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
