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
