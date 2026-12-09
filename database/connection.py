"""Database connections for SQLite (default) and PostgreSQL (M7).

One backend is chosen at start: `VM_DATABASE_URL` (or an explicit argument) that
starts with `postgresql://` selects PostgreSQL; anything else is a SQLite file.
Money is stored as integer paise in `*_minor` columns; quantities as integers.

`init_db()` applies the versioned migrations for the chosen backend, so a fresh
database and an existing prototype reach the same schema by one path.
"""

from __future__ import annotations

import os
from pathlib import Path

from config import DB_PATH
from database.dialect import (
    Database,
    connect_postgres,
    connect_sqlite,
    is_postgres_target,
    pool_for,
)

_CACHE: dict[str, Database] = {}


def database_url() -> str | None:
    """The configured PostgreSQL URL, if any."""
    url = os.environ.get("VM_DATABASE_URL", "").strip()
    return url or None


def connect(target: Path | str | None = None) -> Database:
    """Open a new connection. A postgres URL selects PostgreSQL."""
    if target is None:
        url = database_url()
        if url:
            return connect_postgres(url)
        target = DB_PATH
    if is_postgres_target(target):
        return connect_postgres(str(target))
    return connect_sqlite(target)


def init_db(conn: Database) -> None:
    """Bring the database to the latest migration. Safe to call repeatedly."""
    from database.migrate import migrate

    migrate(conn)


def get_connection(db_path: Path | str | None = None) -> Database:
    """Process-wide connection for the dashboard/API (schema ensured once)."""
    if db_path is None:
        url = database_url()
        key = url or str(Path(DB_PATH))
    else:
        key = str(db_path)
    if key not in _CACHE:
        conn = connect(db_path)
        init_db(conn)
        _CACHE[key] = conn
    return _CACHE[key]


def acquire_connection() -> Database:
    """A connection for one HTTP request.

    PostgreSQL takes one from the pool, so requests do not queue behind one
    connection. SQLite keeps the single shared connection; the API serialises it
    with the lock in `api/deps.py`.
    """
    url = database_url()
    if url:
        conn = pool_for(url).acquire()
        return conn
    return get_connection()


def release_connection(conn: Database) -> None:
    url = database_url()
    if url and conn.backend == "postgres":
        pool_for(url).release(conn)


def reset_cache() -> None:
    for conn in _CACHE.values():
        try:
            conn.close()
        except Exception:  # noqa: BLE001 - already closed
            pass
    _CACHE.clear()
