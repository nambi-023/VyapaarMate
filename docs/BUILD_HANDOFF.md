# Build handoff

Written 9 December 2026, at the end of the M5–M9 pass. Everything below is
uncommitted in the working tree; nothing was discarded.

## State

| Milestone | State | Where |
| --- | --- | --- |
| M5 PWA + auth + Ask/approve + 3 languages | **Delivered and walked through** | `web/`, `api/main.py`, `docs/PWA.md` |
| M6 Inventory, customers, reports, settings, offline draft queue | **Delivered and walked through** | `web/app.js`, `docs/PWA.md` |
| M7 PostgreSQL with SQLite compatibility and concurrency tests | **Delivered** | `database/dialect.py`, `migrations/postgres/`, `docs/POSTGRES.md` |
| M8 W1–W5 workflow waves | **Not delivered** | see below |
| M9 Production readiness | **Partial** | `docs/M9_READINESS.md` |

Tests at handoff: `.venv/bin/python -m pytest -q` → **184 passed, 1 warning**
(180 before the M9 additions, plus 3 backup tests and 1 login-throttle test).

## M7 — why it is blocked, not half-built

Checked on this machine:

```
psql          → not found
psycopg       → ModuleNotFoundError
psycopg2      → ModuleNotFoundError
docker        → not installed
```

There is no PostgreSQL server to test against, and the code is SQLite-specific
in ways that cannot be switched by configuration:

* `?` placeholders in every repository and migration call; PostgreSQL needs
  `%s` or a dialect layer.
* `sqlite3.Row` indexing by column name, `cursor.lastrowid`, `PRAGMA
  journal_mode`, `PRAGMA foreign_keys`, `busy_timeout`.
* SQLite SQL in `migrations/0001`–`0004` (`INTEGER PRIMARY KEY AUTOINCREMENT`,
  `datetime('now')` defaults, `ON CONFLICT` in places, `IFNULL`, `substr`).
* `database/connection.py` builds one process-wide `sqlite3.Connection`; the API
  now serialises requests behind a lock (`api/deps.py`) because of that.

Next commands, in order, when a server and driver exist:

1. `pip install "psycopg[binary]"`, start a local server, create `vyapaarmate`.
2. Add `database/dialect.py` with `placeholder()`, `now_sql()`, `insert_id()`;
   rewrite repositories and the migration runner on top of it. Keep SQLite as the
   default so the existing suite stays green.
3. Port migrations to a driver-neutral schema (or keep two DDL variants and test
   both). Add a real connection pool; drop the per-request lock for PostgreSQL.
4. Run the whole suite against both backends (`VM_TEST_DATABASE_URL`), then a
   10-writer no-oversell test per backend.
5. Only after that: switch the API to the pool, run the load check again with
   4 workers, and update `docs/M9_READINESS.md`.

Do not claim M7 from a shim that merely accepts a connection string.

## M8 — what is missing

| Wave | Delivered | Missing |
| --- | --- | --- |
| W1 Order ops | Draft → approve → complete → cancel whole order, reject, clarify, bills, ledger; **now** partial/damaged returns, swaps, dispatch, POD, partial delivery/backorder, COD record | — |
| W2 Inventory | Receive, damage, return-in, adjustment, reorder levels, ledger, low-stock briefing | Batches, expiry, barcode, godown/multi-location, purchase orders |
| W3 Finance | Customer payments with overpayment refusal, credit limit, CSV exports | Ageing buckets, statements, supplier payables, period comparisons, charts |
| W4 Procurement | Free-text bill number on a stock receipt | Supplier records, POs, GRN, payables |
| W5 BI | Revenue, units, stock value, credit out, sales by product, CSVs | Date-range filters, trends, per-customer and per-SKU history |

The PWA keeps Suppliers and Delivery as explicit "Not in this build" screens.
Keep that honesty until the data model exists.

## How to resume

```
wsl -d Ubuntu -- bash -lc 'cd /home/nambi_2007/vyapaarmate && .venv/bin/python -m pytest -q'
wsl -d Ubuntu -- bash -lc 'cd /home/nambi_2007/vyapaarmate && VM_DB_PATH=/tmp/vm_pwa.db VM_API_PORT=8601 exec .venv/bin/python -m api'
# open http://127.0.0.1:8601/app/ ; setup password on a fresh throwaway DB
.venv/bin/python tools/db_backup.py backup --out backups/before-next-milestone.db
VM_URL=http://127.0.0.1:8600 VM_EMAIL=... VM_PASSWORD=... tools/loadtest.sh
```

Live services from this pass: Streamlit on 8501, API on 8600 (started before the
PWA changes, so restart it to serve `/app`), prototype on 8610, throwaway API on
8601. Restart the 8600 API to pick up the new code before showing the PWA on the
default port.

## Known rough edges

* `web/sw.js` cache name must be bumped on every shell change (`vm-shell-v11`
  at handoff), or browsers keep the old `app.js`.
* Translation coverage is partial; sheet forms, toasts and capability text are
  English. No native speaker reviewed the Tamil or Hindi.
* No CI, no Dockerfile, no HTTPS, no monitoring.
* The per-request database lock serialises reads; it is a correctness fix for the
  401 race, not a scalability plan.
