"""Stock moves through one append-only ledger, and the matcher reads SQLite."""

from __future__ import annotations

import pytest

import order_engine
from core.approval import commit
from database import repositories
from helpers import install_stub, prepared
from services import inventory_service


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def stock_of(conn, sku: str) -> int:
    row = conn.execute("SELECT stock_qty FROM products WHERE sku = ?", (sku,)).fetchone()
    return int(row["stock_qty"])


def test_restock_updates_stock_and_writes_a_ledger_row(db):
    conn, business = db
    before = stock_of(conn, "P007")

    result = inventory_service.restock(conn, business, "P007", 12, note="supplier bill 41")

    assert result["stock"] == before + 12
    assert stock_of(conn, "P007") == before + 12
    movement = repositories.list_stock_movements(conn, business["id"], limit=1)[0]
    assert movement["reason"] == "restock"
    assert movement["delta"] == 12
    assert movement["balance_after"] == before + 12
    assert movement["note"] == "supplier bill 41"


def test_stock_out_cannot_go_below_zero(db):
    conn, business = db
    before = stock_of(conn, "P010")

    with pytest.raises(inventory_service.InventoryError):
        inventory_service.adjust(conn, business, "P010", -(before + 1), reason="damage")

    assert stock_of(conn, "P010") == before
    assert repositories.list_stock_movements(conn, business["id"]) == []


def test_stock_out_records_the_reason(db):
    conn, business = db
    before = stock_of(conn, "P006")

    inventory_service.adjust(conn, business, "P006", -3, reason="damage", note="torn bags")

    assert stock_of(conn, "P006") == before - 3
    movement = repositories.list_stock_movements(conn, business["id"], limit=1)[0]
    assert movement["reason"] == "damage"
    assert movement["delta"] == -3


def test_approval_writes_a_sale_movement(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")
    before = stock_of(conn, "P007")

    commit(conn, order["db_order_id"], idempotency_key="sale-move")

    movement = repositories.list_stock_movements(conn, business["id"], limit=1)[0]
    assert movement["reason"] == "sale"
    assert movement["delta"] == -2
    assert movement["order_id"] == order["db_order_id"]
    assert movement["balance_after"] == before - 2


def test_matcher_reads_live_stock_not_products_json(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")
    commit(conn, order["db_order_id"], idempotency_key="live-stock")

    catalogue = order_engine.catalogue(conn, business)
    parle = next(row for row in catalogue if row["id"] == "P007")
    assert parle["stock"] == stock_of(conn, "P007")


def test_new_sku_and_price_are_visible_to_the_matcher(db):
    conn, business = db

    repositories.create_product(
        conn,
        business["id"],
        sku="P011",
        name="Amul Butter 500g",
        price_minor=28_000,
        stock_qty=14,
        pack_size="500g",
        unit="g",
    )
    repositories.set_product_price(conn, business["id"], "P007", 3_000)

    catalogue = {row["id"]: row for row in order_engine.catalogue(conn, business)}
    assert catalogue["P011"]["name"] == "Amul Butter 500g"
    assert catalogue["P011"]["price"] == 280
    assert catalogue["P011"]["stock"] == 14
    assert catalogue["P007"]["price"] == 30


def test_paise_prices_survive_the_matcher(db, stub):
    conn, business = db
    repositories.set_product_price(conn, business["id"], "P007", 2_550)

    order = prepared(conn, business, "1 packet parle-g")

    assert order["items"][0]["unit_price_paise"] == 2_550
    assert order["total_paise"] == 2_550


def test_duplicate_sku_is_refused(db):
    conn, business = db
    with pytest.raises(ValueError):
        repositories.create_product(
            conn,
            business["id"],
            sku="P001",
            name="Duplicate",
            price_minor=100,
            stock_qty=1,
        )
