"""Sales area: FEFO fulfilment, invoicing, payments, receivables."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import ADMIN, MAKER, Cli, make, move
from test_packaging import seed_lot

from creamline.domain_sales import fulfil_order, invoice_order, receivables
from creamline.errors import ConflictError, TransitionError
from creamline.store import Store


def seed_order(store: Store, units: int = 40) -> None:
    make(store, "customer", "deli", name="Deli Co", channel="wholesale", payment_terms_days=14)
    make(
        store,
        "sales_order",
        "order-1",
        customer="deli",
        ordered_on="2026-09-10",
        due_on="2026-09-17",
    )
    make(
        store,
        "order_line",
        "line-1",
        order="order-1",
        product_name="Cheddar 500g",
        units=units,
        unit_price_cents=900,
    )


def seed_stock(store: Store) -> None:
    seed_lot(store, "lot-early", units=30, packed_on="2026-08-01", expires_on="2026-10-30")
    seed_lot(store, "lot-late", units=50)


def test_fulfil_allocates_fefo_and_invoices(seeded: Store) -> None:
    seed_stock(seeded)
    seed_order(seeded)
    with pytest.raises(ConflictError) as caught:
        fulfil_order(seeded, "order-1", MAKER)
    assert caught.value.code == "order_not_confirmed"
    move(seeded, "sales_order", "order-1", "confirmed")
    with pytest.raises(ConflictError) as caught:
        make(
            seeded,
            "order_line",
            "line-2",
            order="order-1",
            product_name="Cheddar 500g",
            units=1,
            unit_price_cents=900,
        )
    assert caught.value.code == "order_not_draft"
    result = fulfil_order(seeded, "order-1", MAKER)
    allocations = result["allocations"]
    assert [(row["lot"], row["units"]) for row in allocations] == [
        ("lot-early", 30),
        ("lot-late", 10),
    ]
    assert seeded.get("finished_lot", "lot-early")["status"] == "shipped"
    assert seeded.get("finished_lot", "lot-late")["units"] == 40
    assert seeded.get("order_line", "line-1")["status"] == "shipped"
    invoice = invoice_order(seeded, "order-1", "inv-1", date(2026, 9, 12), MAKER)
    assert invoice["amount_cents"] == 36_000
    assert invoice["due_on"] == "2026-09-26"
    with pytest.raises(ConflictError) as caught:
        invoice_order(seeded, "order-1", "inv-2", date(2026, 9, 12), MAKER)
    assert caught.value.code == "order_already_invoiced"


def test_fulfil_insufficient_stock_is_atomic(seeded: Store) -> None:
    seed_stock(seeded)
    seed_order(seeded, units=81)
    move(seeded, "sales_order", "order-1", "confirmed")
    with pytest.raises(ConflictError) as caught:
        fulfil_order(seeded, "order-1", MAKER)
    assert caught.value.code == "insufficient_stock"
    assert seeded.get("finished_lot", "lot-early")["units"] == 30
    assert seeded.get("sales_order", "order-1")["status"] == "confirmed"
    assert seeded.get("order_line", "line-1")["status"] == "pending"


def test_payments_update_invoice_and_refuse_overpay(seeded: Store) -> None:
    seed_stock(seeded)
    seed_order(seeded)
    move(seeded, "sales_order", "order-1", "confirmed")
    fulfil_order(seeded, "order-1", MAKER)
    invoice_order(seeded, "order-1", "inv-1", date(2026, 9, 12), MAKER)
    make(
        seeded,
        "payment",
        "pay-1",
        invoice="inv-1",
        paid_on="2026-09-20",
        amount_cents=10_000,
        method="bank",
    )
    invoice = seeded.get("invoice", "inv-1")
    assert (invoice["paid_cents"], invoice["status"]) == (10_000, "part_paid")
    with pytest.raises(ConflictError) as caught:
        make(seeded, "payment", "pay-2", invoice="inv-1", paid_on="2026-09-21", amount_cents=26_001)
    assert caught.value.code == "payment_exceeds_outstanding"
    make(seeded, "payment", "pay-2", invoice="inv-1", paid_on="2026-09-21", amount_cents=26_000)
    assert seeded.get("invoice", "inv-1")["status"] == "paid"
    with pytest.raises(ConflictError) as caught:
        make(seeded, "payment", "pay-3", invoice="inv-1", paid_on="2026-09-22", amount_cents=1)
    assert caught.value.code == "invoice_not_open"
    report = receivables(seeded, date(2026, 10, 30))
    assert report["total_outstanding_cents"] == 0


def test_receivables_aging_and_expense_approval(seeded: Store) -> None:
    make(seeded, "customer", "deli", name="Deli Co")
    make(
        seeded,
        "invoice",
        "inv-old",
        customer="deli",
        issued_on="2026-08-01",
        due_on="2026-08-15",
        amount_cents=5_000,
    )
    make(
        seeded,
        "invoice",
        "inv-new",
        customer="deli",
        issued_on="2026-09-20",
        due_on="2026-10-04",
        amount_cents=7_000,
        paid_cents=2_000,
    )
    report = receivables(seeded, date(2026, 10, 1))
    assert report["buckets_cents"] == {
        "current": 5_000,
        "1_30_days": 0,
        "31_60_days": 5_000,
        "over_60_days": 0,
    }
    assert report["total_outstanding_cents"] == 10_000
    make(
        seeded,
        "expense",
        "exp-1",
        category="cultures",
        incurred_on="2026-09-01",
        amount_cents=12_500,
    )
    with pytest.raises(TransitionError):
        move(seeded, "expense", "exp-1", "approved", MAKER)
    assert move(seeded, "expense", "exp-1", "approved", ADMIN)["status"] == "approved"


def test_sales_cli(cli_admin: Cli) -> None:
    cli_admin.ok("sales", "customer", "add", "--code", "deli", "--name", "Deli Co", actor=MAKER)
    cli_admin.ok(
        "sales",
        "sales-order",
        "add",
        "--code",
        "order-1",
        "--customer",
        "deli",
        "--ordered-on",
        "2026-09-10",
        actor=MAKER,
    )
    cli_admin.ok(
        "sales",
        "order-line",
        "add",
        "--code",
        "line-1",
        "--order",
        "order-1",
        "--product-name",
        "Cheddar 500g",
        "--units",
        "2",
        "--unit-price-cents",
        "900",
        actor=MAKER,
    )
    total = cli_admin.ok("sales", "order-total", "order-1", json_output=True).json()
    assert total["total_cents"] == 1_800
    short = cli_admin.run("sales", "fulfil", "order-1", actor=MAKER)
    assert short.code == 1 and "order_not_confirmed" in short.err
    summary = cli_admin.ok("sales", "summary", json_output=True).json()
    assert summary["orders_by_status"]["draft"] == 1
    report = cli_admin.ok("sales", "receivables", "--on", "2026-10-01", json_output=True).json()
    assert report["total_outstanding_cents"] == 0
