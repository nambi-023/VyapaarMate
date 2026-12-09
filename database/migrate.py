"""Versioned SQL migrations.

Each file in `migrations/` is applied once, in filename order, inside a
transaction. `schema_migrations` records the version, filename, sha256 of the
file and when it ran. Re-running the command is a no-op; editing a file that was
already applied raises `MigrationError` instead of silently drifting.

Usage:
    python -m database.migrate            # apply everything pending
    python -m database.migrate --status   # show applied and pending
    python -m database.migrate --db PATH
"""

from __future__ import annotations

import argparse
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import BASE_DIR

MIGRATIONS_DIR = BASE_DIR / "migrations"
POSTGRES_MIGRATIONS_DIR = MIGRATIONS_DIR / "postgres"
FILE_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def _is_postgres(conn: Any) -> bool:
    return getattr(conn, "backend", "sqlite") == "postgres"


def migrations_dir_for(conn: Any) -> Path:
    """The SQLite files by default, or the PostgreSQL variants.

    Two numbered sets are kept on purpose: SQLite's DDL (AUTOINCREMENT,
    strftime) is not valid PostgreSQL, and pretending one file serves both would
    break on the first real server. Checksums are recorded per backend, so the
    two histories never overwrite each other.
    """
    return POSTGRES_MIGRATIONS_DIR if _is_postgres(conn) else MIGRATIONS_DIR


class MigrationError(RuntimeError):
    """A migration is missing, changed after use, or failed to apply."""


def checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_table(conn: Any) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
          version TEXT PRIMARY KEY,
          filename TEXT NOT NULL,
          checksum TEXT NOT NULL,
          applied_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def applied(conn: Any) -> dict[str, dict]:
    ensure_table(conn)
    rows = conn.execute(
        "SELECT version, filename, checksum, applied_at FROM schema_migrations"
    ).fetchall()
    return {str(row["version"]): dict(row) for row in rows}


def available(migrations_dir: Path | None = None) -> list[Path]:
    directory = Path(migrations_dir or MIGRATIONS_DIR)
    if not directory.is_dir():
        raise MigrationError(f"Migration directory not found: {directory}")
    files = [
        path
        for path in directory.iterdir()
        if path.is_file() and FILE_RE.match(path.name)
    ]
    return sorted(files, key=lambda path: path.name)


def pending(
    conn: Any, migrations_dir: Path | None = None
) -> list[Path]:
    done = applied(conn)
    return [
        path
        for path in available(migrations_dir)
        if FILE_RE.match(path.name).group(1) not in done  # type: ignore[union-attr]
    ]


def migrate(
    conn: Any,
    *,
    to_version: str | None = None,
    migrations_dir: Path | None = None,
) -> list[dict]:
    """Apply pending migrations and return the rows that ran."""
    done = applied(conn)
    ran: list[dict] = []
    directory = migrations_dir or migrations_dir_for(conn)

    for path in available(directory):
        match = FILE_RE.match(path.name)
        assert match is not None  # available() filtered
        version = match.group(1)
        if to_version is not None and version > to_version:
            break

        text = path.read_text(encoding="utf-8")
        digest = checksum(text)

        if version in done:
            if done[version]["checksum"] != digest:
                raise MigrationError(
                    f"{path.name} changed after it was applied "
                    f"(stored {done[version]['checksum'][:12]}, now {digest[:12]}). "
                    "Add a new migration instead of editing an applied one."
                )
            continue

        try:
            # SQLite opens an explicit transaction; PostgreSQL is already inside
            # one, because psycopg starts it before the first statement. Both
            # commit the schema change and its bookkeeping row together.
            if _is_postgres(conn):
                conn.executescript(text)
            else:
                conn.executescript("BEGIN;\n" + text)
            conn.execute(
                "INSERT INTO schema_migrations (version, filename, checksum, applied_at) "
                "VALUES (?, ?, ?, ?)",
                (version, path.name, digest, _now()),
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - re-raised with the file name
            conn.rollback()
            raise MigrationError(f"{path.name} failed: {exc}") from exc

        ran.append(
            {"version": version, "filename": path.name, "checksum": digest}
        )

    return ran


def current_version(conn: Any) -> str | None:
    versions = sorted(applied(conn))
    return versions[-1] if versions else None


def status(conn: Any) -> list[dict]:
    done = applied(conn)
    rows: list[dict] = []
    for path in available(migrations_dir_for(conn)):
        version = FILE_RE.match(path.name).group(1)  # type: ignore[union-attr]
        rows.append(
            {
                "version": version,
                "filename": path.name,
                "applied": version in done,
                "applied_at": done.get(version, {}).get("applied_at"),
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    from config import DB_PATH
    from database.connection import connect

    parser = argparse.ArgumentParser(description="Apply VyapaarMate migrations.")
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite path or postgresql:// URL (default: VM_DATABASE_URL or data/vyapaarmate.db)",
    )
    parser.add_argument("--status", action="store_true", help="show status only")
    args = parser.parse_args(argv)

    # None lets connect() choose VM_DATABASE_URL, then the SQLite default.
    conn = connect(args.db)
    try:
        if args.status:
            for row in status(conn):
                mark = "applied" if row["applied"] else "pending"
                print(f"{row['version']}  {mark:8}  {row['filename']}")
            return 0

        ran = migrate(conn)
        if not ran:
            print("No pending migrations.")
        for row in ran:
            print(f"applied {row['version']}  {row['filename']}")
        print(f"current version: {current_version(conn)} ({conn.backend})")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
