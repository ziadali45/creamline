"""Procurement area: approval, receipt ceilings, order completion."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, refuses_segregation, seeder

from creamline.domain_procurement import order_total_cents, procurement_summary


def ensure_vendor(seeded: SeedStore) -> None:
    """Seed the culture vendor once; prerequisite for purchase orders."""
    if seeded.find("vendor", "culture-co") is None:
        seeded.make("vendor", "culture-co", name="Culture Co", supplies="cultures")


seed_order = seeder(
    "purchase_order",
    {"vendor": "culture-co", "ordered_on": "2026-06-01", "expected_on": "2026-06-08"},
    code="po-1",
    needs=(ensure_vendor,),
)


seed_line = seeder(
    "purchase_line",
    {
        "purchase_order": "po-1",
        "description": "Mesophilic culture doses",
        "units": 100,
        "unit_price_cents": 250,
    },
    code="line-1",
)


seed_receipt = seeder(
    "goods_receipt", {"purchase_line": "line-1", "received_on": "2026-06-05", "units": 60}
)


def approved_order(seeded: SeedStore) -> None:
    seed_order(seeded)
    seed_line(seeded)
    seeded.move("purchase_order", "po-1", "approved", actor=ADMIN)


def test_receipts_complete_line_and_order(seeded: SeedStore) -> None:
    approved_order(seeded)
    seed_receipt(seeded, "gr-1")
    line = seeded.get("purchase_line", "line-1")
    assert (line["received_units"], line["status"]) == (60, "open")
    with refuses("order_incomplete"):
        seeded.move("purchase_order", "po-1", "received")
    with refuses("receipt_exceeds_order"):
        seed_receipt(seeded, "gr-2", units=41)
    seed_receipt(seeded, "gr-2", units=40, lot_reference="LOT-9")
    line = seeded.get("purchase_line", "line-1")
    assert (line["received_units"], line["status"]) == (100, "complete")
    assert seeded.move("purchase_order", "po-1", "received")["status"] == "received"
    assert order_total_cents(seeded, "po-1")["total_cents"] == 25_000


def test_receipt_needs_approved_order_and_lines_freeze(seeded: SeedStore) -> None:
    seed_order(seeded)
    seed_line(seeded)
    with refuses("order_not_approved"):
        seed_receipt(seeded, "gr-1")
    refuses_segregation(lambda: seeded.move("purchase_order", "po-1", "approved", actor=MAKER))
    seeded.move("purchase_order", "po-1", "approved", actor=ADMIN)
    with refuses("order_not_draft"):
        seed_line(seeded, "line-2", description="late addition")


def test_procurement_summary_overdue_and_open_value(seeded: SeedStore) -> None:
    approved_order(seeded)
    summary = procurement_summary(seeded, date(2026, 6, 20))
    assert summary["overdue_count"] == 1
    assert summary["open_order_value_cents"] == 25_000
    assert summary["orders_by_status"]["approved"] == 1


def test_procurement_cli(cli_admin: Cli) -> None:
    procurement_cli = cli_admin.group("procurement")
    procurement_cli.add("vendor", "culture-co", name="Culture Co", supplies="cultures")
    procurement_cli.add(
        "purchase-order",
        "po-1",
        vendor="culture-co",
        ordered_on="2026-06-01",
        expected_on="2026-06-08",
    )
    procurement_cli.add(
        "purchase-line",
        "line-1",
        purchase_order="po-1",
        description="Mesophilic culture doses",
        units=100,
        unit_price_cents=250,
    )
    total = procurement_cli.json("order-total", "po-1")
    assert total["total_cents"] == 25_000
    assert total["lines"][0]["line_total_cents"] == 25_000
    summary = procurement_cli.json("summary")
    assert summary["vendors_by_status"]["active"] == 1
