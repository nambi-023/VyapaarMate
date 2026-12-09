"""SQLite connection.

One file database, WAL mode, foreign keys on. Money is stored as integer paise in
`*_minor` columns; quantities as integers. Every business-owned row carries a
`business_id` and application queries filter on it.

The schema is no longer built by a constant in this module. `init_db()` applies
the versioned SQL files in `migrations/`, so a fresh database and an existing
prototype database reach the same schema through the same path. SQLite is right
for a single-instance prototype, not a claim of unlimited concurrency; that limit
is stated in docs/ARCHITECTURE.md.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config import DB_PATH

_CACHE: dict[str, sqlite3.Connection] = {}


def connect(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    # Wait for a writer instead of failing immediately when two processes write.
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Bring the database to the latest migration. Safe to call repeatedly."""
    from database.migrate import migrate

    migrate(conn)


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Process-wide connection for the dashboard/API (schema ensured once)."""
    key = str(Path(db_path))
    if key not in _CACHE:
        conn = connect(db_path)
        init_db(conn)
        _CACHE[key] = conn
    return _CACHE[key]


def reset_cache() -> None:
    for conn in _CACHE.values():
        conn.close()
    _CACHE.clear()
