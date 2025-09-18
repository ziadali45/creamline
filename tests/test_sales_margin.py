"""Sales margin analytics: exact June 2026 realisation figures."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, refuses

from creamline.domain_sales_margin import sales_margin_report

# code, name, channel
CUSTOMERS = [("deli", "Deli North", "wholesale"), ("cafe", "Cafe Luna", "retail")]
# code, product, channel, list cents, effective from
JUNE_PRICES = [
    ("px-cheddar-early", "cheddar", "wholesale", 1000, "2026-01-01"),
    ("px-brie", "brie", "wholesale", 2000, "2026-01-01"),
    ("px-cheddar-retail", "cheddar", "retail", 1500, "2026-01-01"),
    ("px-cheddar-late", "cheddar", "wholesale", 1200, "2026-06-15"),
]
# code, customer, ordered on, final status
JUNE_ORDERS = [
    ("may-1", "deli", "2026-05-10", "fulfilled"),
    ("jun-1", "deli", "2026-06-05", "fulfilled"),
    ("jun-2", "cafe", "2026-06-20", "fulfilled"),
    ("jun-3", "deli", "2026-06-20", "fulfilled"),
    ("jun-4", "deli", "2026-06-21", "confirmed"),
    ("jun-5", "cafe", "2026-06-22", "cancelled"),
    ("jun-6", "deli", "2026-06-23", "draft"),
]
# code, order, product, units, unit price cents
LINES = [
    ("m1", "may-1", "cheddar", 10, 1000),
    ("a1", "jun-1", "cheddar", 20, 900),
    ("a2", "jun-1", "brie", 5, 1900),
    ("b1", "jun-2", "cheddar", 10, 1650),
    ("b2", "jun-2", "mystery", 4, 500),
    ("c1", "jun-3", "cheddar", 10, 1000),
    ("d1", "jun-4", "cheddar", 2, 1100),
    ("e1", "jun-5", "cheddar", 3, 1000),
    ("f1", "jun-6", "brie", 1, 2000),
]
# code, customer, order, issued, due, amount cents (inv-1 before its credit)
JUNE_INVOICES = [
    ("inv-1", "deli", "jun-1", "2026-06-06", "2026-06-20", 27_500),
    ("inv-2", "cafe", "jun-2", "2026-06-21", "2026-07-05", 18_500),
    ("inv-3", "cafe", None, "2026-06-22", "2026-07-06", 3000),
]
# code, category, incurred, amount cents, approved afterwards
JUNE_EXPENSES = [
    ("exp-pack", "packaging", "2026-06-03", 4000, True),
    ("exp-van", "transport", "2026-06-09", 1500, True),
    ("exp-lab", "labour", "2026-06-11", 9999, False),
]


def seed_market(seeded: SeedStore, prices: list[tuple] = JUNE_PRICES) -> None:
    for code, name, channel in CUSTOMERS:
        seeded.make("customer", code, name=name, channel=channel)
    fields = ("product_name", "channel", "price_cents", "effective_from")
    for code, *rest in prices:
        seeded.make("price_entry", code, **dict(zip(fields, rest, strict=True)))
        seeded.move("price_entry", code, "active")


def seed_orders(seeded: SeedStore, orders: list[tuple], lines: list[tuple]) -> None:
    for code, customer, ordered_on, _status in orders:
        seeded.make("sales_order", code, customer=customer, ordered_on=ordered_on)
    fields = ("order", "product_name", "units", "unit_price_cents")
    for code, *rest in lines:
        seeded.make("order_line", code, **dict(zip(fields, rest, strict=True)))
    for code, _customer, _on, status in orders:
        if status in ("confirmed", "fulfilled"):
            seeded.move("sales_order", code, "confirmed")
        if status in ("fulfilled", "cancelled"):
            seeded.move("sales_order", code, status)


def _margin_scenario(seeded: SeedStore) -> None:
    seed_market(seeded)
    agreement = ("deli", "cheddar", 1000, 10, "2026-06-01", "2026-06-30")
    fields = ("customer", "product_name", "discount_bp", "minimum_units", "starts_on", "ends_on")
    seeded.make("discount_agreement", "disc-cheddar", **dict(zip(fields, agreement, strict=True)))
    seeded.move("discount_agreement", "disc-cheddar", "active")
    seed_orders(seeded, JUNE_ORDERS, LINES)
    fields = ("customer", "order", "issued_on", "due_on", "amount_cents")
    for code, *rest in JUNE_INVOICES:
        seeded.make("invoice", code, **dict(zip(fields, rest, strict=True)))
    credit = ("inv-1", "2026-06-07", 500, "pricing")
    fields = ("invoice", "issued_on", "amount_cents", "reason")
    seeded.make("credit_note", "cn-1", **dict(zip(fields, credit, strict=True)))
    seeded.move("credit_note", "cn-1", "issued")  # inv-1 now stands at 27,000
    fields = ("category", "incurred_on", "amount_cents")
    for code, *rest, approved in JUNE_EXPENSES:
        seeded.make("expense", code, **dict(zip(fields, rest, strict=True)))
        if approved:
            seeded.move("expense", code, "approved", ADMIN)


def test_sales_margin_exact_figures(seeded: SeedStore) -> None:
    _margin_scenario(seeded)
    report = sales_margin_report(seeded, "2026-06")
    assert report["orders"] == 3
    # Sorted status keys: cancelled, confirmed, draft, fulfilled.
    assert tuple(report["orders_by_status"].values()) == (1, 1, 1, 3)  # type: ignore[attr-defined]
    assert (report["pipeline_cents"], report["cancelled_cents"]) == (2200, 3000)
    # Revenue 18,000+9,500+16,500+2,000+10,000; priced list 20,000+10,000+15,000+12,000.
    assert (report["lines"], report["units"], report["revenue_cents"]) == (5, 49, 56_000)
    assert (report["priced_lines"], report["priced_units"]) == (4, 45)
    assert (report["list_cents"], report["leakage_cents"]) == (57_000, 3000)
    assert (report["realisation_bp"], report["discount_bp"]) == (9474, 526)
    assert report["priced_revenue_share_bp"] == 9643  # 54,000 of 56,000
    assert report["unpriced_lines"] == ["b2"]
    # Agreement expects 2,000 on a1 and 1,200 on c1; signed excess nets
    # a2's unagreed 500 and b1's 1,500 above list against c1's 800 over.
    assert (report["expected_discount_cents"], report["excess_leakage_cents"]) == (3200, -200)
    # Category order: within, beyond, unagreed-discounted, above list, at list.
    assert tuple(report["line_categories"].values()) == (1, 1, 1, 1, 0)  # type: ignore[attr-defined]
    spread = report["discount_bp_distribution"]  # type: ignore[attr-defined]
    assert [spread[k] for k in ("count", "total", "mean", "median", "min", "max")] == [
        4,
        2167,
        541,
        750,
        -1000,
        1667,
    ]
    assert [row["code"] for row in report["worst_leakage_lines"]] == ["a1", "c1", "a2"]  # type: ignore[attr-defined]
    by_product = {row["product_name"]: row for row in report["by_product"]}  # type: ignore[attr-defined]
    cheddar = by_product["cheddar"]
    assert (cheddar["revenue_cents"], cheddar["list_cents"], cheddar["leakage_cents"]) == (
        44_500,
        47_000,
        2500,
    )
    assert (cheddar["realisation_bp"], cheddar["share_of_revenue_bp"]) == (9468, 7946)
    assert by_product["mystery"]["realisation_bp"] is None
    by_channel = {row["channel"]: row for row in report["by_channel"]}  # type: ignore[attr-defined]
    assert (by_channel["wholesale"]["realisation_bp"], by_channel["retail"]["realisation_bp"]) == (
        8929,
        11_000,
    )
    # May: one order at list, so realisation fell 526bp on 46,000 more revenue.
    assert (report["previous_revenue_cents"], report["revenue_delta_cents"]) == (10_000, 46_000)
    assert (report["previous_realisation_bp"], report["realisation_delta_bp"]) == (10_000, -526)
    # inv-1 stands net of its credit: 27,000 against a 27,500 order.
    assert (report["invoiced_cents"], report["invoice_variance_cents"]) == (48_500, -500)
    assert (report["invoices_exact"], report["invoices_under_order"]) == (1, 1)
    assert report["unlinked_invoices"] == ["inv-3"]
    assert report["fulfilled_without_invoice"] == ["jun-3"]
    assert (report["credits_cents"], report["credits_by_reason_cents"]) == (500, {"pricing": 500})
    assert report["expenses_by_category_cents"] == {"packaging": 4000, "transport": 1500}
    assert report["unapproved_expenses_cents"] == 9999
    assert (report["contribution_cents"], report["contribution_bp"]) == (43_000, 8866)
    assert report["gross_margin_cents"] is None


def test_sales_margin_empty_and_invalid_period(seeded: SeedStore) -> None:
    report = sales_margin_report(seeded, "2026-04")
    assert (report["orders"], report["revenue_cents"], report["realisation_bp"]) == (0, 0, None)
    assert (report["contribution_cents"], report["contribution_bp"]) == (0, None)
    assert report["by_product"] == [] and report["worst_leakage_lines"] == []
    with refuses("invalid_period"):
        sales_margin_report(seeded, "2026-13")


def test_sales_margin_cli(cli_admin: Cli) -> None:
    sales = cli_admin.group("sales")
    sales.add("customer", "deli", name="Deli North", channel="wholesale")
    report = sales.json("sales-margin", "2026-06")
    assert (report["period"], report["revenue_cents"], report["gross_margin_cents"]) == (
        "2026-06",
        0,
        None,
    )
