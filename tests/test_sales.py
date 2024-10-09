"""Sales area: FEFO fulfilment, invoicing, payments, receivables."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, make, refuses, seeder
from test_packaging import seed_lot

from creamline.domain_receivables import receivables
from creamline.domain_sales import fulfil_order, invoice_order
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
    seed_line(store, "line-1", units=units)


seed_line = seeder(
    "order_line",
    {"order": "order-1", "product_name": "Cheddar 500g", "units": 40, "unit_price_cents": 900},
)


seed_payment = seeder(
    "payment",
    {"invoice": "inv-1", "paid_on": "2026-09-20", "amount_cents": 10_000, "method": "bank"},
)


seed_invoice = seeder(
    "invoice",
    {
        "customer": "deli",
        "issued_on": "2026-08-01",
        "due_on": "2026-08-15",
        "amount_cents": 5_000,
    },
)


def seed_stock(store: Store) -> None:
    seed_lot(store, "lot-early", units=30, packed_on="2026-08-01", expires_on="2026-10-30")
    seed_lot(store, "lot-late", units=50)


def test_fulfil_allocates_fefo_and_invoices(seeded: Store) -> None:
    seed_stock(seeded)
    seed_order(seeded)
    with refuses("order_not_confirmed"):
        fulfil_order(seeded, "order-1", MAKER)
    seeded.move("sales_order", "order-1", "confirmed")
    with refuses("order_not_draft"):
        seed_line(seeded, "line-2", units=1)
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
    with refuses("order_already_invoiced"):
        invoice_order(seeded, "order-1", "inv-2", date(2026, 9, 12), MAKER)


def test_fulfil_insufficient_stock_is_atomic(seeded: Store) -> None:
    seed_stock(seeded)
    seed_order(seeded, units=81)
    seeded.move("sales_order", "order-1", "confirmed")
    with refuses("insufficient_stock"):
        fulfil_order(seeded, "order-1", MAKER)
    assert seeded.get("finished_lot", "lot-early")["units"] == 30
    assert seeded.get("sales_order", "order-1")["status"] == "confirmed"
    assert seeded.get("order_line", "line-1")["status"] == "pending"


def test_payments_update_invoice_and_refuse_overpay(seeded: Store) -> None:
    seed_stock(seeded)
    seed_order(seeded)
    seeded.move("sales_order", "order-1", "confirmed")
    fulfil_order(seeded, "order-1", MAKER)
    invoice_order(seeded, "order-1", "inv-1", date(2026, 9, 12), MAKER)
    seed_payment(seeded, "pay-1")
    invoice = seeded.get("invoice", "inv-1")
    assert (invoice["paid_cents"], invoice["status"]) == (10_000, "part_paid")
    with refuses("payment_exceeds_outstanding"):
        seed_payment(seeded, "pay-2", paid_on="2026-09-21", amount_cents=26_001)
    seed_payment(seeded, "pay-2", paid_on="2026-09-21", amount_cents=26_000)
    assert seeded.get("invoice", "inv-1")["status"] == "paid"
    with refuses("invoice_not_open"):
        seed_payment(seeded, "pay-3", paid_on="2026-09-22", amount_cents=1)
    report = receivables(seeded, date(2026, 10, 30))
    assert report["total_outstanding_cents"] == 0


def test_receivables_aging_and_expense_approval(seeded: Store) -> None:
    seeded.make("customer", "deli", name="Deli Co")
    seed_invoice(seeded, "inv-old")
    seed_invoice(
        seeded,
        "inv-new",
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
    seeded.make(
        "expense",
        "exp-1",
        category="cultures",
        incurred_on="2026-09-01",
        amount_cents=12_500,
    )
    with refuses():
        seeded.move("expense", "exp-1", "approved", MAKER)
    assert seeded.move("expense", "exp-1", "approved", ADMIN)["status"] == "approved"


def test_sales_cli(cli_admin: Cli) -> None:
    sales_cli = cli_admin.group("sales")
    sales_cli.add("customer", "deli", name="Deli Co")
    sales_cli.add("sales-order", "order-1", customer="deli", ordered_on="2026-09-10")
    sales_cli.add(
        "order-line",
        "line-1",
        order="order-1",
        product_name="Cheddar 500g",
        units="2",
        unit_price_cents="900",
    )
    total = sales_cli.json("order-total", "order-1")
    assert total["total_cents"] == 1_800
    short = sales_cli.run("fulfil", "order-1", actor=MAKER)
    assert short.code == 1 and "order_not_confirmed" in short.err
    summary = sales_cli.json("summary")
    assert summary["orders_by_status"]["draft"] == 1
    report = sales_cli.json("receivables", "--on", "2026-10-01")
    assert report["total_outstanding_cents"] == 0


def test_customer_statement_balance_and_overdue(seeded: Store) -> None:
    seeded.make("customer", "deli", name="Deli Co")
    seed_invoice(
        seeded,
        "inv-1",
        issued_on="2026-06-01",
        due_on="2026-06-15",
        amount_cents=10_000,
    )
    seed_invoice(
        seeded,
        "inv-2",
        issued_on="2026-05-01",
        due_on="2026-05-15",
        amount_cents=5_000,
    )
    seeded.make(
        "payment",
        "pay-1",
        invoice="inv-1",
        paid_on="2026-06-10",
        amount_cents=4000,
    )
    seeded.make(
        "credit_note",
        "cn-1",
        invoice="inv-1",
        issued_on="2026-06-11",
        amount_cents=1000,
        reason="damaged",
    )
    seeded.move("credit_note", "cn-1", "issued")
    from creamline.domain_receivables import customer_statement

    statement = customer_statement(seeded, "deli", date(2026, 6, 20))
    # inv-1: 10000 - 1000 credit - 4000 paid = 5000, due 06-15 so also
    # overdue at 06-20; inv-2: 5000 overdue since 05-15.
    assert statement["outstanding_cents"] == 10_000
    assert statement["payments_cents"] == 4000
    assert statement["credits_issued_cents"] == 1000
    assert statement["overdue_invoices"] == ["inv-1", "inv-2"]
    assert statement["overdue_cents"] == 10_000
    early = customer_statement(seeded, "deli", date(2026, 6, 14))
    assert early["overdue_invoices"] == ["inv-2"]


seed_standing = seeder(
    "standing_order",
    {
        "customer": "deli",
        "product_name": "Cheddar 500g",
        "units": 24,
        "unit_price_cents": 850,
        "weekday": "monday",
        "starts_on": "2026-06-01",
    },
    code="standing-1",
)


def test_standing_order_due_and_generation(seeded: Store) -> None:
    seeded.make("customer", "deli", name="Deli Co")
    seed_standing(seeded)
    from creamline.domain_standing_orders import generate_standing_order, standing_orders_due

    monday = date(2026, 6, 8)
    assert monday.strftime("%A") == "Monday"
    due = standing_orders_due(seeded, monday)
    assert [row["code"] for row in due] == ["standing-1"]
    assert due[0]["value_cents"] == 24 * 850
    assert standing_orders_due(seeded, date(2026, 6, 9)) == []
    with refuses("standing_order_not_due"):
        generate_standing_order(seeded, "standing-1", "order-x", date(2026, 6, 9), MAKER)
    result = generate_standing_order(seeded, "standing-1", "order-9", monday, MAKER)
    assert result["value_cents"] == 24 * 850
    lines = seeded.all_records("order_line", filters={"order": "order-9"})
    assert len(lines) == 1
    assert lines[0]["units"] == 24
    with refuses("order_code_taken"):
        generate_standing_order(seeded, "standing-1", "order-9", monday, MAKER)
    seeded.move("standing_order", "standing-1", "paused")
    assert standing_orders_due(seeded, date(2026, 6, 15)) == []


def test_standing_order_window_and_cli(cli_admin: Cli) -> None:
    sales_cli = cli_admin.group("sales")
    sales_cli.add("customer", "deli", name="Deli Co")
    sales_cli.add(
        "standing-order",
        "standing-1",
        customer="deli",
        product_name="Cheddar 500g",
        units=24,
        unit_price_cents=850,
        weekday="monday",
        starts_on="2026-06-01",
    )
    due = sales_cli.json("standing-due", "--on", "2026-06-08")
    assert due["count"] == 1
    generated = sales_cli.json(
        "generate-standing",
        "standing-1",
        "--order",
        "order-9",
        "--on",
        "2026-06-08",
    )
    assert generated["order"] == "order-9"
    assert generated["value_cents"] == 20400
