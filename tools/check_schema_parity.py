"""Compare the SQLite and PostgreSQL schemas after all migrations.

Two numbered migration sets are kept because the DDL differs. This tool proves
they still produce the same tables and columns, so the two histories cannot drift
apart silently.

    python tools/check_schema_parity.py --postgres postgresql://...

Exit code 0 means the table and column names match; 1 lists the differences. It
does not compare indexes, constraints or types, which are named honestly below.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.connection import connect, init_db  # noqa: E402


def sqlite_shape(conn) -> dict[str, list[str]]:
    tables = [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    shape: dict[str, list[str]] = {}
    for table in tables:
        columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
        shape[table] = sorted(row["name"] for row in columns)
    return shape


def postgres_shape(conn) -> dict[str, list[str]]:
    tables = [
        row["table_name"]
        for row in conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'"
        ).fetchall()
    ]
    shape: dict[str, list[str]] = {}
    for table in tables:
        columns = conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s",
            (table,),
        ).fetchall()
        shape[table] = sorted(row["column_name"] for row in columns)
    return shape


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--postgres",
        default=os.environ.get("VM_DATABASE_URL", ""),
        help="PostgreSQL URL (default: VM_DATABASE_URL)",
    )
    args = parser.parse_args(argv)
    if not args.postgres:
        print("Pass --postgres or set VM_DATABASE_URL.", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        sqlite_conn = connect(Path(tmp) / "parity.db")
        init_db(sqlite_conn)
        sqlite = sqlite_shape(sqlite_conn)
        sqlite_conn.close()

    pg_conn = connect(args.postgres)
    try:
        init_db(pg_conn)
        postgres = postgres_shape(pg_conn)
    finally:
        pg_conn.close()

    only_sqlite = sorted(set(sqlite) - set(postgres) - {"schema_migrations"})
    only_postgres = sorted(set(postgres) - set(sqlite))
    column_issues: list[str] = []
    for table in sorted(set(sqlite) & set(postgres) - {"schema_migrations"}):
        if sqlite[table] != postgres[table]:
            column_issues.append(
                f"{table}: sqlite={sqlite[table]} postgres={postgres[table]}"
            )

    if only_sqlite or only_postgres or column_issues:
        print("Schema drift found:")
        for table in only_sqlite:
            print(f"  only in SQLite: {table}")
        for table in only_postgres:
            print(f"  only in PostgreSQL: {table}")
        for issue in column_issues:
            print(f"  columns differ: {issue}")
        return 1

    print(f"Schema parity ok: {len(sqlite) - 1} tables, same columns on both backends.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
