"""Backup and restore drill for the SQLite database."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from tools import db_backup


def _make_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, note TEXT)")
    conn.execute("CREATE TABLE stock_movements (id INTEGER PRIMARY KEY, delta INTEGER)")
    conn.execute("INSERT INTO orders (note) VALUES ('first')")
    conn.execute("INSERT INTO stock_movements (delta) VALUES (5)")
    conn.commit()
    conn.close()


def test_backup_verifies_and_restores(tmp_path):
    live = tmp_path / "live.db"
    _make_db(live)
    copy = tmp_path / "backups" / "copy.db"

    target = db_backup.backup(live, copy)
    report = db_backup.verify(target)

    assert report["integrity"] == "ok"
    assert report["counts"]["orders"] == 1
    assert report["counts"]["stock_movements"] == 1

    restored = tmp_path / "restored.db"
    db_backup.restore(target, restored)

    check = sqlite3.connect(restored)
    try:
        assert check.execute("SELECT note FROM orders").fetchone()[0] == "first"
    finally:
        check.close()


def test_restore_refuses_to_replace_without_force(tmp_path):
    live = tmp_path / "live.db"
    _make_db(live)
    copy = db_backup.backup(live, tmp_path / "copy.db")

    with pytest.raises(SystemExit):
        db_backup.restore(copy, live)

    # --force replaces the file and the data comes from the backup.
    db_backup.restore(copy, live, force=True)
    check = sqlite3.connect(live)
    try:
        assert check.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1
    finally:
        check.close()


def test_verify_rejects_a_file_that_is_not_a_database(tmp_path):
    junk = tmp_path / "not-a-db.db"
    junk.write_text("this is not sqlite")

    with pytest.raises(sqlite3.DatabaseError):
        db_backup.verify(junk)
