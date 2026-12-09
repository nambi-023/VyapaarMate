"""Versioned migrations: fresh, existing, repeated and tampered databases."""

from __future__ import annotations

import pytest

from database.connection import connect, init_db
from database.migrate import MigrationError, applied, migrate


def _tables(conn) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    return {str(row["name"]) for row in rows}


def test_fresh_database_reaches_the_latest_version(tmp_path):
    conn = connect(tmp_path / "fresh.db")
    init_db(conn)

    done = applied(conn)
    assert set(done) == {"0001", "0002", "0003", "0004", "0005"}
    assert {
        "schema_migrations",
        "sessions",
        "business_memberships",
        "idempotency_records",
    } <= _tables(conn)
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    assert {"email", "password_hash", "is_active", "created_at"} <= columns
    product_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(products)").fetchall()
    }
    assert "reorder_level" in product_columns
    conn.close()


def test_repeating_the_migration_changes_nothing(tmp_path):
    conn = connect(tmp_path / "repeat.db")
    init_db(conn)
    before = applied(conn)

    ran = migrate(conn)

    assert ran == []
    assert applied(conn)["0001"]["applied_at"] == before["0001"]["applied_at"]
    conn.close()


def test_an_existing_prototype_database_is_upgraded(tmp_path):
    conn = connect(tmp_path / "old.db")
    migrate(conn, to_version="0001")
    assert "sessions" not in _tables(conn)

    conn.execute("INSERT INTO businesses (name, type) VALUES ('Old shop', 'retailer')")
    conn.execute(
        "INSERT INTO users (business_id, name, role) VALUES (1, 'Owner', 'owner')"
    )
    conn.commit()

    init_db(conn)

    user = conn.execute("SELECT email FROM users WHERE id = 1").fetchone()
    assert user["email"] == "owner@local"
    membership = conn.execute("SELECT * FROM business_memberships").fetchone()
    assert membership["business_id"] == 1
    assert membership["role"] == "owner"
    conn.close()


def test_a_changed_migration_is_refused(tmp_path):
    directory = tmp_path / "migrations"
    directory.mkdir()
    first = directory / "0001_one.sql"
    first.write_text("CREATE TABLE one (id INTEGER);", encoding="utf-8")

    conn = connect(tmp_path / "tamper.db")
    migrate(conn, migrations_dir=directory)

    first.write_text(
        "CREATE TABLE one (id INTEGER, extra TEXT);", encoding="utf-8"
    )
    with pytest.raises(MigrationError, match="changed"):
        migrate(conn, migrations_dir=directory)
    conn.close()


def test_a_partial_upgrade_can_be_completed(tmp_path):
    directory = tmp_path / "migrations"
    directory.mkdir()
    (directory / "0001_one.sql").write_text(
        "CREATE TABLE one (id INTEGER);", encoding="utf-8"
    )
    (directory / "0002_two.sql").write_text(
        "CREATE TABLE two (id INTEGER);", encoding="utf-8"
    )

    conn = connect(tmp_path / "partial.db")
    migrate(conn, to_version="0001", migrations_dir=directory)
    assert "two" not in _tables(conn)

    migrate(conn, migrations_dir=directory)
    assert "two" in _tables(conn)
    conn.close()
