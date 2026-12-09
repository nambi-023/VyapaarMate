# PostgreSQL support (M7)

VyapaarMate runs on SQLite by default and on PostgreSQL when
`VM_DATABASE_URL` is a `postgresql://` URL. Both backends use the same
repositories, application use-cases, API and tests.

## What was built

| Part | File | Notes |
| --- | --- | --- |
| Dialect wrapper | `database/dialect.py` | `?` → `%s`, `IFNULL` → `COALESCE`, `substr` → `substring`, `INSERT OR IGNORE` → `ON CONFLICT DO NOTHING`, named rows, `lastrowid` via `RETURNING id` |
| Connection choice | `database/connection.py` | `connect()`/`get_connection()` select the backend from the URL; `acquire_connection()` uses the PostgreSQL pool |
| Pool | `database/dialect.py` | A blocking pool of up to 8 connections. One HTTP request borrows one connection. |
| Migrations | `migrations/postgres/0001`–`0004` | Hand-written PostgreSQL DDL that matches the SQLite schema. Checksums are recorded per backend. |
| Migration runner | `database/migrate.py` | Chooses the directory by backend; a PostgreSQL failure rolls back the whole file. |
| Atomic stock | `database/repositories.py` | `UPDATE ... WHERE stock_qty + delta >= 0 RETURNING ...`, so two sales cannot take the same last unit on either engine. |
| Order claim | `core/approval.py` | A conditional `UPDATE` claims the order inside the transaction; a second concurrent approval gets an error, not a double sale. |
| Schema check | `tools/check_schema_parity.py` | Compares table and column names on both backends. |
| Tests | `tests/test_postgres.py` | Migrations, generated IDs, integrity errors, two-connection order race, two-connection oversell race. |

## Run it

```bash
pip install -r requirements.txt          # includes psycopg[binary]
export VM_DATABASE_URL=postgresql://user:pass@127.0.0.1:5432/vyapaarmate
python -m database.migrate --status      # uses the postgres/ migration set
python -m database.migrate
python -m api                            # /api/v1/health reports "postgres"
```

SQLite needs no configuration: leave `VM_DATABASE_URL` unset and the file at
`data/vyapaarmate.db` is used.

## Verification (9 December 2026)

Server: PostgreSQL 16.2 (bundled by the `pgserver` test helper), loopback only.
The server is not a project dependency; only `psycopg` is in `requirements.txt`.

* `pytest -q` on SQLite: **184 passed**.
* `VM_TEST_DATABASE_URL=postgresql://... pytest -q`: **184 passed**, each test in
  its own schema, then dropped.
* `pytest tests/test_postgres.py`: **5 passed** (two real connections racing for
  one order and for the last unit of stock).
* `tools/check_schema_parity.py`: **14 tables, same columns on both backends**.
* Live API on PostgreSQL (`VM_DATABASE_URL=.../vm_e2e`, port 8602):
  `/api/v1/health` → `"database": "postgres"`; owner setup 201; prepare order
  `2 packet Parle-G` → `AWAITING_APPROVAL`, ₹50.00; approve → `verified: true`,
  stock P007 60 → 58; `GET /products/P007` returned 58.

## Limits, stated plainly

* Two migration sets must be kept in step. A new schema migration needs a file in
  `migrations/` and in `migrations/postgres/`. Parity covers tables and columns,
  not indexes, constraints, types or defaults.
* Only the `db` fixture follows `VM_TEST_DATABASE_URL`. The SQLite file-specific
  tests (backup, WAL persistence, `PRAGMA` introspection, file-level concurrency)
  still run on SQLite. That is intentional: they test SQLite's own behaviour.
* PostgreSQL type differences: money and quantities are `BIGINT` on PostgreSQL and
  `INTEGER` on SQLite. Both hold integer paise.
* SQLite remains a single-file database with one shared connection and the
  per-request lock in `api/deps.py`. PostgreSQL removes that serialisation.
* No replication, failover, connection TLS configuration or backup tool for
  PostgreSQL. `tools/db_backup.py` is SQLite-only.
* The application was exercised with one API worker on PostgreSQL. A multi-worker
  load test has not been run.
