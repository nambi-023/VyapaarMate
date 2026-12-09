"""Backup, verify and restore the SQLite database (M9).

Uses SQLite's own online backup API, so a copy is consistent even while the desk
or API holds the database open. Read the backup back and run `PRAGMA
integrity_check` before you trust it.

Run:
    .venv/bin/python tools/db_backup.py backup --out backups/vm.db
    .venv/bin/python tools/db_backup.py verify --backup backups/vm.db
    .venv/bin/python tools/db_backup.py restore --backup backups/vm.db --db data/vyapaarmate.db --force

A restore replaces the target file. Stop the desk and API first.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

# Running this file directly puts tools/ on sys.path, not the project root.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config

TABLES = ("orders", "order_items", "products", "customers", "stock_movements", "audit_events")


def backup(db_path: Path | str = config.DB_PATH, out_path: Path | str | None = None) -> Path:
    source = Path(db_path)
    if not source.exists():
        raise SystemExit(f"No database at {source}")
    if out_path is None:
        stamp = __import__("datetime").datetime.now().strftime("%Y%m%d-%H%M%S")
        out_path = source.parent / "backups" / f"{source.stem}-{stamp}.db"
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return target


def verify(path: Path | str) -> dict:
    """Open a backup, check integrity and count the main tables."""
    candidate = Path(path)
    conn = sqlite3.connect(f"file:{candidate}?mode=ro", uri=True)
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise SystemExit(f"Integrity check failed for {candidate}: {result}")
        counts = {}
        for table in TABLES:
            try:
                counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.DatabaseError:
                counts[table] = None
        return {"path": str(candidate), "integrity": "ok", "counts": counts}
    finally:
        conn.close()


def restore(backup_path: Path | str, db_path: Path | str = config.DB_PATH, *, force: bool = False) -> Path:
    source = Path(backup_path)
    target = Path(db_path)
    verify(source)  # never restore a file that does not pass integrity_check
    if target.exists() and not force:
        raise SystemExit(f"{target} exists. Pass --force to replace it.")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Back up or restore the VyapaarMate database.")
    sub = parser.add_subparsers(dest="command", required=True)

    do_backup = sub.add_parser("backup", help="copy the live database")
    do_backup.add_argument("--db", default=str(config.DB_PATH))
    do_backup.add_argument("--out", default=None)

    do_verify = sub.add_parser("verify", help="check a backup file")
    do_verify.add_argument("--backup", required=True)

    do_restore = sub.add_parser("restore", help="replace the live database from a backup")
    do_restore.add_argument("--backup", required=True)
    do_restore.add_argument("--db", default=str(config.DB_PATH))
    do_restore.add_argument("--force", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "backup":
        target = backup(args.db, args.out)
        print(verify(target))
        return 0
    if args.command == "verify":
        print(verify(args.backup))
        return 0
    target = restore(args.backup, args.db, force=args.force)
    print(f"restored {args.backup} -> {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
