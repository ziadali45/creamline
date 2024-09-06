"""Commercial area: one current price, quotation conversion."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import ADMIN, Cli, SeedStore, refuses, seeder

from creamline.domain_commercial import (
    convert_quotation,
    current_price,
    quotation_total_cents,
)

seed_price = seeder(
    "price_entry",
    {
        "product_name": "cheddar 250g",
        "channel": "wholesale",
        "price_cents": 850,
        "effective_from": "2026-06-01",
    },
)

seed_quotation = seeder(
    "quotation",
    {"customer": "deli", "quoted_on": "2026-12-01", "valid_until": "2027-01-15"},
    code="quote-1",
)

seed_line = seeder(
    "quotation_line",
    {"quotation": "quote-1", "product_name": "cheddar 250g", "units": 40, "unit_price_cents": 850},
)


def test_one_active_price_per_product_channel(seeded: SeedStore) -> None:
    seed_price(seeded, "price-1")
    assert current_price(seeded, "cheddar 250g", "wholesale") is None
    seeded.move("price_entry", "price-1", "active")
    assert current_price(seeded, "cheddar 250g", "wholesale") == 850
    seed_price(seeded, "price-2", price_cents=900, effective_from="2026-07-01")
    seeded.move("price_entry", "price-2", "active")
    assert seeded.get("price_entry", "price-1")["status"] == "retired"
    assert current_price(seeded, "cheddar 250g", "wholesale") == 900
    seed_price(seeded, "price-3", channel="retail", price_cents=1200)
    seeded.move("price_entry", "price-3", "active")
    assert current_price(seeded, "cheddar 250g", "retail") == 1200
    assert current_price(seeded, "cheddar 250g", "wholesale") == 900


def seed_customer_quotation(seeded: SeedStore) -> None:
    if seeded.find("customer", "deli") is None:
        seeded.make("customer", "deli", name="Deli Co")
    seed_quotation(seeded)


def test_quotation_send_rules_and_total(seeded: SeedStore) -> None:
    seed_customer_quotation(seeded)
    with refuses("quotation_has_no_lines"):
        seeded.move("quotation", "quote-1", "sent")
    seed_line(seeded, "qline-1")
    seed_line(seeded, "qline-2", product_name="brie 200g", units=10, unit_price_cents=1100)
    assert quotation_total_cents(seeded, "quote-1") == 40 * 850 + 10 * 1100
    seeded.move("quotation_line", "qline-2", "withdrawn")
    assert quotation_total_cents(seeded, "quote-1") == 40 * 850
    seeded.move("quotation", "quote-1", "sent")
    with refuses("quotation_not_draft"):
        seed_line(seeded, "qline-3")


def test_expired_quotation_cannot_send(seeded: SeedStore) -> None:
    if seeded.find("customer", "deli") is None:
        seeded.make("customer", "deli", name="Deli Co")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    seed_quotation(
        seeded,
        quoted_on="2026-01-01",
        valid_until=yesterday,
    )
    seed_line(seeded, "qline-1")
    with refuses("quotation_expired"):
        seeded.move("quotation", "quote-1", "sent")


def test_accepted_quotation_converts_once(seeded: SeedStore) -> None:
    seed_customer_quotation(seeded)
    seed_line(seeded, "qline-1")
    with refuses("quotation_not_accepted"):
        convert_quotation(seeded, "quote-1", "order-1", "mia")
    seeded.move("quotation", "quote-1", "sent")
    seeded.move("quotation", "quote-1", "accepted", actor=ADMIN)
    result = convert_quotation(seeded, "quote-1", "order-1", "mia")
    assert result["total_cents"] == 40 * 850
    order = seeded.get("sales_order", "order-1")
    assert order["status"] == "draft"
    assert order["customer"] == "deli"
    lines = seeded.all_records("order_line", filters={"order": "order-1"})
    assert len(lines) == 1
    assert lines[0]["units"] == 40
    with refuses("order_code_taken"):
        convert_quotation(seeded, "quote-1", "order-1", "mia")


def test_commercial_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "commercial",
        "price-entry",
        "price-1",
        product_name="cheddar 250g",
        channel="wholesale",
        price_cents=850,
        effective_from="2026-06-01",
    )
    cli_admin.run("commercial", "price-entry", "transition", "price-1", "active")
    price = cli_admin.json("commercial", "current-price", "cheddar 250g", "--channel", "wholesale")
    assert price["price_cents"] == 850
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    valid = (date.today() + timedelta(days=30)).isoformat()
    cli_admin.add(
        "commercial",
        "quotation",
        "quote-1",
        customer="deli",
        quoted_on=date.today().isoformat(),
        valid_until=valid,
    )
    cli_admin.add(
        "commercial",
        "quotation-line",
        "qline-1",
        quotation="quote-1",
        product_name="cheddar 250g",
        units=40,
        unit_price_cents=850,
    )
    total = cli_admin.json("commercial", "quotation-total", "quote-1")
    assert total["total_cents"] == 34000
    cli_admin.run("commercial", "quotation", "transition", "quote-1", "sent")
    cli_admin.run("commercial", "quotation", "transition", "quote-1", "accepted")
    converted = cli_admin.json("commercial", "convert-quotation", "quote-1", "--order", "order-1")
    assert converted["order"] == "order-1"
    summary = cli_admin.json("commercial", "summary")
    assert summary["active_prices"] == 1
