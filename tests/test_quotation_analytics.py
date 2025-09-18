"""Quotation economics analytics: exact January 2027 funnel figures.

January 2027 because sending refuses a validity window already
closed against today; the cohort dates must sit in the future.
"""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, refuses
from test_sales_margin import seed_market, seed_orders

from creamline.domain_quotation_analytics import quotation_economics_report

JAN_PRICES = [
    ("px-cheddar-early", "cheddar", "wholesale", 1000, "2026-12-01"),
    ("px-brie", "brie", "wholesale", 2000, "2026-12-01"),
    ("px-cheddar-retail", "cheddar", "retail", 1500, "2026-12-01"),
    ("px-cheddar-late", "cheddar", "wholesale", 1200, "2027-01-15"),
]
# code, customer, quoted on, valid until, final status
JAN_QUOTES = [
    ("q1", "deli", "2027-01-02", "2027-01-16", "accepted"),
    ("q2", "deli", "2027-01-18", "2027-02-01", "declined"),
    ("q3", "cafe", "2027-01-20", "2027-01-25", "sent"),
    ("q4", "cafe", "2027-01-22", "2027-02-19", "draft"),
    ("q5", "deli", "2027-01-25", "2027-02-08", "expired"),
]
# code, quotation, product, units, unit price cents, withdrawn afterwards
JAN_QLINES = [
    ("q1a", "q1", "cheddar", 20, 900, False),
    ("q1b", "q1", "brie", 5, 1900, False),
    ("q2a", "q2", "cheddar", 10, 1000, False),
    ("q3a", "q3", "cheddar", 10, 1400, False),
    ("q4a", "q4", "mystery", 3, 700, False),
    ("q4b", "q4", "brie", 2, 2000, True),
    ("q5a", "q5", "brie", 4, 1800, False),
]
# Candidate orders matching q1's lines: only ord-q1 is deli's and after q1.
CANDIDATE_ORDERS = [
    ("ord-q1", "deli", "2027-01-05", "confirmed"),
    ("ord-early", "deli", "2026-12-20", "confirmed"),
    ("ord-cafe", "cafe", "2027-01-06", "confirmed"),
]
CANDIDATE_LINES = [
    (f"{order}-{suffix}", order, product, units, price)
    for order, _customer, _on, _status in CANDIDATE_ORDERS
    for suffix, product, units, price in (("a", "cheddar", 20, 900), ("b", "brie", 5, 1900))
]


def _quotation_scenario(seeded: SeedStore) -> None:
    seed_market(seeded, JAN_PRICES)
    for code, customer, quoted_on, valid_until, _status in JAN_QUOTES:
        seeded.make(
            "quotation", code, customer=customer, quoted_on=quoted_on, valid_until=valid_until
        )
    fields = ("quotation", "product_name", "units", "unit_price_cents")
    for code, *rest, withdrawn in JAN_QLINES:
        seeded.make("quotation_line", code, **dict(zip(fields, rest, strict=True)))
        if withdrawn:
            seeded.move("quotation_line", code, "withdrawn")
    for code, _customer, _quoted, _valid, status in JAN_QUOTES:
        if status != "draft":
            seeded.move("quotation", code, "sent")
        if status in ("accepted", "declined", "expired"):
            seeded.move("quotation", code, status, ADMIN)
    seed_orders(seeded, CANDIDATE_ORDERS, CANDIDATE_LINES)


def test_quotation_economics_exact_figures(seeded: SeedStore) -> None:
    _quotation_scenario(seeded)
    report = quotation_economics_report(seeded, "2027-01")
    assert report["quotations"] == 5
    # Sorted status keys: accepted, declined, draft, expired, sent.
    assert tuple(report["quotations_by_status"].values()) == (1, 1, 1, 1, 1)  # type: ignore[attr-defined]
    # Live values 27,500 + 10,000 + 14,000 + 2,100 + 7,200; q4b apart.
    assert report["quoted_value_cents"] == 60_800
    assert (report["withdrawn_lines"], report["withdrawn_value_cents"]) == (1, 4000)
    funnel = report["funnel"]  # type: ignore[attr-defined]
    assert [row["status"] for row in funnel] == ["accepted", "sent", "declined", "expired", "draft"]
    assert (funnel[0]["value_cents"], funnel[0]["share_of_value_bp"]) == (27_500, 4523)
    assert (funnel[0]["lines"], funnel[0]["units"]) == (2, 25)
    # Decided q1/q2/q5: one win of three, 27,500 of 44,700 by value.
    assert (report["decided"], report["accepted"], report["win_bp"]) == (3, 1, 3333)
    assert (report["win_value_bp"], report["decided_value_cents"]) == (6152, 44_700)
    assert report["sent_past_validity"] == ["q3"]
    assert report["sent_expiring_within_7d"] == []
    validity = report["validity_days"]  # type: ignore[attr-defined]
    assert [validity[k] for k in ("count", "total", "mean", "median", "min", "max")] == [
        5,
        75,
        15,
        14,
        5,
        28,
    ]
    assert report["lines_per_quotation"]["median"] == 1  # type: ignore[index]
    values = report["quotation_value_cents"]  # type: ignore[attr-defined]
    assert [values[k] for k in ("count", "total", "mean", "median", "min", "max")] == [
        5,
        60_800,
        12_160,
        10_000,
        2100,
        27_500,
    ]
    # Priced quoted revenue 58,700 against list 65,000 (q4a unpriced).
    assert (report["list_cents"], report["leakage_cents"]) == (65_000, 6300)
    assert (report["realisation_bp"], report["discount_bp"]) == (9031, 969)
    assert report["unpriced_lines"] == ["q4a"]
    assert report["expected_discount_cents"] is None  # quotations unjudged
    by_status = {row["status"]: row for row in report["by_status"]}  # type: ignore[attr-defined]
    assert (by_status["accepted"]["discount_bp"], by_status["declined"]["discount_bp"]) == (
        833,
        1667,
    )
    assert (by_status["sent"]["discount_bp"], by_status["expired"]["discount_bp"]) == (667, 1000)
    assert by_status["draft"]["realisation_bp"] is None
    by_customer = {row["customer"]: row for row in report["by_customer"]}  # type: ignore[attr-defined]
    assert (by_customer["deli"]["quotations"], by_customer["deli"]["win_bp"]) == (3, 3333)
    assert (by_customer["cafe"]["value_cents"], by_customer["cafe"]["win_bp"]) == (16_100, None)
    assert [row["customer"] for row in report["repeat_customers"]] == ["deli", "cafe"]  # type: ignore[attr-defined]
    assert report["customers_never_accepted"] == ["cafe"]
    assert report["products_never_accepted"] == ["mystery"]
    assert report["product_line_counts"] == {"brie": 2, "cheddar": 3, "mystery": 1}
    # ord-early predates q1 and ord-cafe is another customer's order.
    assert report["candidate_orders"] == [{"quotation": "q1", "candidate_orders": ["ord-q1"]}]
    assert report["accepted_without_candidate"] == []
    assert report["converted_orders"] is None


def test_quotation_economics_empty_expiring_and_invalid(seeded: SeedStore) -> None:
    report = quotation_economics_report(seeded, "2026-04")
    assert (report["quotations"], report["win_bp"], report["funnel"]) == (0, None, [])
    seed_market(seeded, JAN_PRICES)
    seeded.make(
        "quotation", "q9", customer="cafe", quoted_on="2027-02-20", valid_until="2027-03-05"
    )
    seeded.make(
        "quotation_line",
        "q9a",
        quotation="q9",
        product_name="mystery",
        units=1,
        unit_price_cents=100,
    )
    seeded.move("quotation", "q9", "sent")
    february = quotation_economics_report(seeded, "2027-02")
    assert february["sent_expiring_within_7d"] == ["q9"]
    assert february["sent_past_validity"] == []
    with refuses("invalid_period"):
        quotation_economics_report(seeded, "Jan 2027")


def test_quotation_economics_cli(cli_admin: Cli) -> None:
    commercial = cli_admin.group("commercial")
    report = commercial.json("quotation-economics", "2027-01")
    assert (report["period"], report["quotations"], report["converted_orders"]) == (
        "2027-01",
        0,
        None,
    )
