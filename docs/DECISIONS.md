# Decisions

Short records of the choices that shape this build, why they were made, and what
was rejected. Newest reasoning at the bottom.

## D1 — Extend `app.py`, do not replace it
The dashboard, theme, sidebar, KPI cards and catalogue view are the product's
identity. The backend was added behind them, and the UI was extended (review table
for N lines, Customers, Trust & activity). Rejected: a React rewrite — it would
throw away a working, styled surface for no user-visible gain.

## D2 — Two entry points, one pipeline
`prepare_order(text, ...)` returns the full multi-line draft. `process_order(
product_request, quantity)` keeps its old signature and shape as a shim over it, so
nothing that imported it breaks mid-flight. `match_product(text)` likewise stays as
a thin adapter over `services/matching.py`. Rejected: a hard cut-over that would
have left the old tests and the UI broken between milestones.

## D3 — Money as integer paise, never floats
Every price, total, credit limit and unpaid balance is stored and computed as an
integer number of paise. Float rupees were what made "₹1" appear for a ₹145 line in
an early build; integers remove that class of bug. Display conversion happens once,
in the UI formatter.

## D4 — The model proposes, deterministic code decides
SIE embeddings only rank catalogue candidates. Thresholds, pack conflicts, credit,
stock and approval are plain Python over the database. This is why a hold can always
name its reason and why the benchmark is comparable to a keyword baseline using the
same decision function.

## D5 — Abstain rather than guess
`MATCH_THRESHOLD = 0.70`, `CONFIRM_THRESHOLD = 0.50`, `AMBIGUITY_MARGIN = 0.04`.
Below 0.50 the desk asks for a clarification; when the top two candidates are within
0.04 it asks the customer to confirm; a pack conflict caps the decision at
confirmation even with a high score. The benchmark's *abstain* and *false match*
columns exist to keep this honest, and the ambiguity rows are the ones that cost
score — deliberately.

## D6 — A unique alias is evidence, but only with context
A shop-taught local name ("namak") that maps to exactly one SKU outranks a cosine
score, so it gets a 0.78 floor — but only when the message also carries a quantity,
unit or another word. Measured both ways: with the floor unconditional, the SIE arm auto-matched ambiguous single-word rows and the false-match column rose (0.32 → 0.40); with the context requirement, all five Hindi rows match and A02 ("dal") still clarifies.
Rejected: raising the alias bonus to 0.30 — it moved the same rows without fixing
the bare-word case.

## D7 — Embeddings cache on disk, degrade loudly
Catalogue embeddings are cached in `data/embeddings.json` so repeated runs cost
nothing. On error the client retries twice, then falls back to a deterministic
hashed vector and sets `degraded=True`; the sidebar and the trace say so. Rejected:
failing the whole desk on a transient API error, and rejected: silently presenting
a fallback score as a real embedding.

## D8 — Verified commit, not optimistic commit
`core.approval.commit()` re-reads the order and stock after commit and compares them
with what it intended to write. "Approved" in the UI means "confirmed in the
database". Idempotency keys make a double-click a no-op that reports the replay.

## D9 — Demo fixtures are labelled fixtures
One business and three customers are seeded in `data/seed.py` and `data/customers.py`
and marked "(demo)" in the UI and README. No fake users, no invented customers, no
invented usage numbers anywhere.

## D10 — No paid STT/OCR without approval
`services/speech_service.py` and `services/ocr_service.py` detect a local engine and
raise `NotConfigured` otherwise. Installing large models or calling a paid API is a
spend decision that belongs to the owner, so it was not taken. The working path is
paste-transcript, and the UI says exactly that.

## D11 — Multilingual without a translation model
Language detection is script + marker based, aliases are a hand-authored table, and
replies are hand-written ta/hi/en templates. No LLM translation, nothing to pay for
per message, and every claim about a language is backed by a test row or a benchmark
row.

## D12 — The benchmark runs the engine's own path
An early version of the runner called `match_product()`, which has no pack
information, so pack traps were scored as plain matches (false match 0.90 on that
group) and the product looked worse than it is. The runner now does what the engine
does — `parse_order` → `candidates` → `decide(pack_hint=...)` — and pack units are
normalised to kg/litre so "500 g" is compared with "1 kg". Same dataset, same
thresholds, honest result: 0 false matches on the pack-trap group.

## D13 — Prove only what is measured
The benchmark uses a fixed dataset with a recorded sha256, the same thresholds for
both systems, and writes latency and error counts. The late SIE latency numbers
(p50 0.10 ms) are cached-embedding latency and are labelled as such; the cold run
was ~354 ms per row. Labels are flagged as agent-authored. Nothing in the README
claims a number the report does not contain.

## D14 — The matcher reads the database, not the seed file
`order_engine.catalogue()` originally read stock from `products.json`, while
approvals wrote stock to SQLite. In a single session that was invisible; after an
approval, the next order in the same shop would have been matched against the
pre-approval quantity. It now takes the connection and reads names, prices and stock
from `products`, falling back to the JSON only when no database is supplied
(unit helpers, CLI). New SKUs and price edits are therefore usable the moment they
are saved. Rejected: keeping two sources of truth and syncing the file.

## D15 — Stock and credit are ledgers, not overwritten fields
Every stock change writes a `stock_movements` row in the same transaction as the
update, and every payment writes a `payments` row. A cancellation is a
compensating transaction that returns stock under the `cancellation` reason, not a
delete. This is what makes "why is stock 14?" answerable and what lets a verified
commit compare a re-read against an intent. Overpayment is refused rather than
stored as a credit balance, because there is no credit-note concept to settle it.
Bills are generated from the stored order and state that no GST is computed.

## D16 — One application path, two interfaces
`application/` holds the use-cases; `api/` is HTTP only and Streamlit keeps
calling the same services in-process during the transition. The alternative —
letting the PWA call services directly, or duplicating report logic in the API —
was rejected because two interfaces would drift. M1 exposes reads only, so the
boundary can be proven before a single write is reachable over HTTP.

## D17 — FastAPI, read-only first, loopback only
FastAPI + Pydantic were chosen for typed contracts and a generated OpenAPI
document, not for fashion: the domain is Python, the schemas are small, and the
test client needs no server. The API starts before authentication exists, so it
binds 127.0.0.1, refuses a remote bind without an explicit override, has no write
method, and says `read-only` in `/health`. Exposing a write or a public bind
before M2's session and role checks would repeat the exact risk this plan exists
to remove.

## D18 — Errors and money have one shape
Every failure is `{"error": {code, message, details, trace_id}}`; a caller never
parses an HTML error page or a bare `{"detail": ...}`. Money stays integer paise in
every JSON field and is converted to rupees only in a CSV meant for a human. The
trace id is generated per request (a client-supplied one is accepted only if it
looks like an id) and returned in `X-Trace-ID`, so a screenshot of an error can be
matched to a log line.

## D19 — Migrations own the schema, not import-time SQL
`CREATE TABLE IF NOT EXISTS` at import worked while there was one schema, but it
cannot express an upgrade. Schema now lives in numbered files with a checksum
ledger. Editing an applied file raises instead of leaving two databases that claim
the same version. A hand-written runner was chosen over Alembic because the SQL is
small and dialect-explicit, and because M7 must port the same files to PostgreSQL;
a toolchain can be adopted later without changing the files.

## D20 — Sessions are server-side; the cookie holds a random token
A signed cookie would be smaller, but revocation and role changes would need extra
machinery. A session row gives logout, logout-all, expiry and "the membership is
gone" for free, and stores only a sha256 of the token. Passwords use stdlib scrypt
so no dependency or paid service is added. The cookie is `HttpOnly`, `SameSite=Lax`
and `secure=False` only because this build is plain local HTTP; M9 turns that on
with TLS. There is no default password: the first visit creates the owner account,
and the endpoint refuses a second setup.

## D21 — The access check is a membership, not a business id
Every business id now comes from `business_memberships` for the signed-in user.
The session stores the business it was opened for, but `resolve()` re-reads the
membership on every request, so removing access takes effect immediately. An order
from another business returns 404, not 403, because the caller has no right to know
that the id exists. A role change applies without a re-login for the same reason.

## D22 — Writes are replay-safe before they are exposed
A mobile client retries on a bad network, so the first write endpoint had to be
safe to repeat. The key is committed as "in progress" before the operation runs;
the response is stored after it. Reusing the key with a different body is a 409,
not a silent second action. The alternative — trusting the client to send once —
was rejected because a timeout after commit is indistinguishable from a failure.
Failed operations delete their row so a corrected retry works. A crash between the
domain commit and the response write leaves an in-progress row; that is a known
limit, documented rather than hidden, and an outbox is the later fix.

## D23 — Approval keeps its own key
`core.approval.commit()` already had an idempotency key and a post-commit re-read.
The HTTP layer derives that key from the request header (`api-<key>`) instead of
inventing a second protection. A replay at either layer writes nothing, and the
returned verification is the stored one. This is why an approve replay still says
`verified: true` without moving stock twice.

## D24 — Permissions are checked in the use-case, not the route
The route only supplies an `ActorContext`. `prepare_order_for` requires
`orders.write`; approve/reject/cancel require `orders.approve`; payment requires
`payments.write`; stock requires `stock.write`. A future PWA, a CLI and the desk
all hit the same check, and a hidden button can never be the only control. The
same reason puts the business check before the domain call, so another business's
order is 404 rather than a confusing 409 from the state machine.

## D25 — The frontend is static HTML, CSS and one ES module — no framework

The M4 prototype had to answer one question: which frontend does M5 build? The
six tasks are mostly lists, forms, one stepper and a few dialogs. The user is on a
low-cost phone with a weak connection, and the screens must stay useful when the
network is gone. The answer is plain static files, served by the existing FastAPI
in M5, with no build step and no runtime dependency.

Measured on the finished prototype: 17.8 KB gzip in total (HTML 4.2 KB, CSS
3.9 KB, JS 9.7 KB), zero third-party requests, zero console errors, all six
tasks completed at 390 px, and a layout check at 320 px and 1280 px with no
horizontal scroll.

Candidates rejected, with the reason:

* **React** — a build chain, a dependency tree and a component rewrite for screens
  that are lists and forms. It would not remove any of the DOM work, and it is the
  exact thing the blueprint's "no React" constraint rules out.
* **Jinja2 + HTMX** — a good fit for FastAPI and server rendering, and the best
  choice if the pages were mostly documents. Here the stepper, the dialog sheets,
  the reminder language switch and the optimistic hold/save need client state, so
  it would end up with hand-written JS anyway, split across two places.
* **Svelte** — the strongest alternative. Small output, real components, good
  offline story. Rejected for M5 because it adds a compiler and a second
  ecosystem for a one-developer product, and the measured vanilla payload is
  already far under budget. It is the first candidate if the app grows.
* **Preact + htm** — 12 KB and no build, but still a component rewrite of a
  working prototype, and the app has no shared reactive state yet.

The module boundary matters more than the library: `prototype/app.js` has one
`state` object, `renderX()` functions per screen, and one delegated click handler.
M5 replaces the sample data in `state` with `fetch('/api/v1/...')` calls and adds
`manifest.webmanifest` plus a service worker; the screens do not change.

Consequences, stated plainly:

* Manual DOM updates. Keep each render function small and one-way.
* No component tests. The browser walkthrough is the test; any logic that decides
  money or stock stays on the server, where 166 tests cover it.
* The i18n table is hand-written (23 keys). A full catalogue and review is M5 work.
* No type checking. JSDoc can be added without a build step if the file grows.

Revisit threshold: if `app.js` passes about 1,500 lines, if two screens need live
shared state, or if a second frontend developer joins, evaluate Svelte before
adding more handlers. Until then, fewer dependencies is the safer product.
