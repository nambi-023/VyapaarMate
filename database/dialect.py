"""One small database abstraction over SQLite and PostgreSQL.

This is not a general ORM and it is not a shim that merely accepts a URL. It
translates the handful of things the two engines spell differently, keeps the
vendor's own error classes, and gives the migration runner and repositories a
single `execute`/`commit`/`rollback` surface.

What it translates for PostgreSQL:

* `?` placeholders to `%s` (outside single-quoted strings).
* `IFNULL(` to `COALESCE(` and `substr(` to `substring(`.
* `cursor.lastrowid` to an appended `RETURNING id` on INSERT statements.
* `BEGIN IMMEDIATE` to a no-op, because psycopg already opens a transaction.
  Write isolation is not left to the placeholder: `apply_stock_delta` uses a
  conditional UPDATE ... RETURNING, which is atomic on both engines.

Rows are named on both engines, so `row["sku"]` and `dict(row)` work everywhere.
SQLite keeps its real cursor; PostgreSQL uses `dict_row` and a thin cursor
wrapper. Nothing here fakes a server: an unreachable PostgreSQL URL raises.
"""

from __future__ import annotations

import queue
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

POSTGRES_PREFIXES = ("postgresql://", "postgres://")

_INSERT_RE = re.compile(
    r"^\s*insert\s+into\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE
)
_RETURNING_RE = re.compile(r"\breturning\b", re.IGNORECASE)

# Tables whose primary key is called `id`. PostgreSQL gets an appended
# `RETURNING id` only for these, which is what lastrowid means on SQLite.
_ID_TABLES = frozenset(
    {
        "businesses",
        "users",
        "customers",
        "products",
        "product_aliases",
        "orders",
        "order_items",
        "approvals",
        "audit_events",
        "stock_movements",
        "payments",
        "business_memberships",
        "sessions",
        "idempotency_records",
        "deliveries",
        "delivery_items",
        "delivery_events",
        "returns",
        "return_items",
    }
)


def is_postgres_target(target: Any) -> bool:
    return isinstance(target, str) and target.startswith(POSTGRES_PREFIXES)


def _translate_placeholders(sql: str) -> str:
    """Replace `?` with `%s`, but never inside a single-quoted literal."""
    out: list[str] = []
    in_quote = False
    index = 0
    while index < len(sql):
        char = sql[index]
        if char == "'":
            # SQL escapes a quote by doubling it.
            if in_quote and index + 1 < len(sql) and sql[index + 1] == "'":
                out.append("''")
                index += 2
                continue
            in_quote = not in_quote
            out.append(char)
        elif char == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(char)
        index += 1
    return "".join(out)


def translate_sql(sql: str) -> str:
    """Portable SQL as the PostgreSQL driver wants it."""
    text = _translate_placeholders(sql)
    text = re.sub(r"\bIFNULL\s*\(", "COALESCE(", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsubstr\s*\(", "substring(", text, flags=re.IGNORECASE)

    # SQLite's INSERT OR IGNORE is PostgreSQL's ON CONFLICT DO NOTHING.
    if re.search(r"\bINSERT\s+OR\s+IGNORE\b", text, flags=re.IGNORECASE):
        text = re.sub(
            r"\bINSERT\s+OR\s+IGNORE\b", "INSERT", text, flags=re.IGNORECASE
        )
        if not re.search(r"\bON\s+CONFLICT\b", text, flags=re.IGNORECASE):
            text = text.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return text


class Result:
    """The small part of a DB-API cursor the codebase uses."""

    def __init__(self, cursor: Any, *, lastrowid: int | None = None) -> None:
        self._cursor = cursor
        self._lastrowid = lastrowid

    def fetchone(self):
        row = self._cursor.fetchone()
        return _normalise_row(row)

    def fetchall(self):
        return [_normalise_row(row) for row in self._cursor.fetchall()]

    @property
    def lastrowid(self) -> int | None:
        if self._lastrowid is not None:
            return self._lastrowid
        return getattr(self._cursor, "lastrowid", None)

    @property
    def rowcount(self) -> int:
        return int(getattr(self._cursor, "rowcount", -1) or 0)


def _normalise_row(row):
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return row
    return row


class Database:
    """A connection that speaks both dialects through one API.

    Callers keep using `conn.execute(...)`, `conn.commit()`, `conn.rollback()`
    and `conn.close()` exactly as before.
    """

    def __init__(self, raw: Any, *, backend: str, url: str | None = None) -> None:
        self.raw = raw
        self.backend = backend
        self.url = url
        self.is_postgres = backend == "postgres"
        # Callers catch this instead of sqlite3.IntegrityError so the same code
        # works on both engines.
        if self.is_postgres:
            from psycopg import errors

            self.integrity_errors: tuple[type[BaseException], ...] = (
                errors.IntegrityError,
                errors.UniqueViolation,
                errors.ForeignKeyViolation,
            )
        else:
            self.integrity_errors = (sqlite3.IntegrityError,)

    # -- statements ---------------------------------------------------------
    def execute(self, sql: str, params: Iterable[Any] | dict | None = None) -> Result:
        if not self.is_postgres:
            statement = sql.strip()
            if statement.upper() == "BEGIN IMMEDIATE":
                try:
                    self.raw.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as exc:
                    # "cannot start a transaction within a transaction"
                    if "within a transaction" not in str(exc).lower():
                        raise
                return Result(self.raw.cursor())
            cursor = self.raw.execute(sql, tuple(params or ()))
            return Result(cursor)

        statement = translate_sql(sql).strip()
        if statement.upper() == "BEGIN IMMEDIATE":
            return Result(self.raw.cursor())

        lastrowid = None
        insert = _INSERT_RE.match(statement)
        wants_id = (
            insert is not None
            and insert.group(1).lower() in _ID_TABLES
            and not _RETURNING_RE.search(statement)
        )
        if wants_id:
            statement = statement.rstrip().rstrip(";") + " RETURNING id"
            cursor = self.raw.execute(statement, tuple(params or ()))
            row = cursor.fetchone()
            if row is not None:
                lastrowid = int(row["id"])
        elif not params:
            cursor = self.raw.execute(statement)
        else:
            cursor = self.raw.execute(statement, tuple(params))
        return Result(cursor, lastrowid=lastrowid)

    def executescript(self, script: str) -> None:
        if not self.is_postgres:
            self.raw.executescript(script)
            return
        # psycopg runs several statements without parameters in one call.
        self.raw.execute(script)

    # -- transactions -------------------------------------------------------
    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()

    def cursor(self):
        return self.raw.cursor()

    def __getattr__(self, name: str):
        # Anything not wrapped (for example psycopg's .info) goes to the driver.
        return getattr(self.raw, name)


def connect_sqlite(path: Path | str) -> Database:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(path, check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA journal_mode = WAL")
    raw.execute("PRAGMA foreign_keys = ON")
    raw.execute("PRAGMA busy_timeout = 5000")
    return Database(raw, backend="sqlite")


def connect_postgres(url: str) -> Database:
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ModuleNotFoundError as exc:  # pragma: no cover - depends on install
        raise RuntimeError(
            "PostgreSQL support needs the psycopg driver: pip install 'psycopg[binary]'."
        ) from exc

    raw = psycopg.connect(url, row_factory=dict_row)
    raw.autocommit = False
    return Database(raw, backend="postgres", url=url)


class PostgresPool:
    """A small blocking pool, so concurrent requests do not share one connection.

    SQLite is a single file and keeps its one process-wide connection. PostgreSQL
    gets a real pool: each request checks one out and returns it.
    """

    def __init__(self, url: str, size: int = 8) -> None:
        self.url = url
        self.size = max(1, size)
        self._idle: queue.Queue[Database] = queue.Queue()
        self._lock = threading.Lock()
        self._created = 0

    def acquire(self) -> Database:
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                self._created += 1
                return connect_postgres(self.url)
        # All connections are out: wait for one to come back. Pool size is small
        # on purpose and the wait is visible in a load test, not silent.
        return self._idle.get(timeout=30)

    def release(self, conn: Database) -> None:
        try:
            if conn.raw.closed:
                raise RuntimeError("closed")
            conn.rollback()
        except Exception:  # noqa: BLE001 - discard a broken connection
            with self._lock:
                self._created = max(0, self._created - 1)
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
            return
        self._idle.put(conn)

    def close_all(self) -> None:
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            conn.close()
            with self._lock:
                self._created = max(0, self._created - 1)


_POOLS: dict[str, PostgresPool] = {}
_POOL_LOCK = threading.Lock()


def pool_for(url: str, size: int = 8) -> PostgresPool:
    with _POOL_LOCK:
        if url not in _POOLS:
            _POOLS[url] = PostgresPool(url, size=size)
        return _POOLS[url]
