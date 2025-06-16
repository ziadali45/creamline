"""Collection analytics: ageing migration matrix and dunning effectiveness."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_finance import seed_credit, seed_payment
from test_sales import seed_invoice

from creamline.domain_collection_analytics import (
    ageing_migration_report,
    dunning_effectiveness_report,
)

INVOICES = [
    ("inv-roll", "2026-05-01", "2026-05-20", 10_000),
    ("inv-cure", "2026-04-01", "2026-04-15", 8_000),
    ("inv-stay", "2026-05-25", "2026-06-20", 5_000),
    ("inv-new", "2026-06-10", "2026-06-25", 3_000),
    ("inv-fresh", "2026-06-28", "2026-07-12", 2_000),
    ("inv-credit", "2026-05-10", "2026-05-24", 6_000),
    ("inv-settled", "2026-05-01", "2026-05-15", 1_000),
]
PAYMENTS = [
    ("pay-roll", "inv-roll", "2026-06-10", 4_000),
    ("pay-cure", "inv-cure", "2026-06-05", 8_000),
    ("pay-credit", "inv-credit", "2026-06-20", 1_000),
    ("pay-settled", "inv-settled", "2026-05-20", 1_000),
]


def _seed_migration(seeded: SeedStore) -> None:
    for code, issued, due, amount in INVOICES:
        seed_invoice(seeded, code, issued_on=issued, due_on=due, amount_cents=amount)
    seed_credit(seeded, "cn-1", invoice="inv-credit", issued_on="2026-06-12", amount_cents=2_000)
    seeded.move("credit_note", "cn-1", "issued")
    for code, invoice, paid_on, amount in PAYMENTS:
        seed_payment(seeded, code, invoice=invoice, paid_on=paid_on, amount_cents=amount)


def test_ageing_migration_matrix_roll_and_cure(seeded: SeedStore) -> None:
    _seed_migration(seeded)
    report = ageing_migration_report(seeded, "2026-06")
    assert report["from_date"] == "2026-05-31"
    assert report["to_date"] == "2026-06-30"
    assert report["opening_buckets_cents"] == {
        "current": 5_000,
        "days_1_30": 16_000,
        "days_31_60": 8_000,
        "days_61_90": 0,
        "over_90": 0,
    }
    assert report["closing_buckets_cents"] == {
        "current": 2_000,
        "days_1_30": 8_000,
        "days_31_60": 9_000,
        "days_61_90": 0,
        "over_90": 0,
    }
    assert (report["opening_total_cents"], report["closing_total_cents"]) == (29_000, 19_000)
    assert report["matrix"] == {
        "current": {"days_1_30": {"invoices": 1, "from_cents": 5_000, "to_cents": 5_000}},
        "days_1_30": {"days_31_60": {"invoices": 2, "from_cents": 16_000, "to_cents": 9_000}},
        "days_31_60": {"settled": {"invoices": 1, "from_cents": 8_000, "to_cents": 0}},
        "days_61_90": {},
        "over_90": {},
        "new": {
            "days_1_30": {"invoices": 1, "from_cents": 0, "to_cents": 3_000},
            "current": {"invoices": 1, "from_cents": 0, "to_cents": 2_000},
        },
        "settled": {"settled": {"invoices": 1, "from_cents": 0, "to_cents": 0}},
    }
    assert report["roll_rates"] == [
        {
            "bucket": "current",
            "opening_cents": 5_000,
            "roll_bp": 10_000,
            "cure_bp": 0,
            "stayed_bp": 0,
        },
        {
            "bucket": "days_1_30",
            "opening_cents": 16_000,
            "roll_bp": 10_000,
            "cure_bp": 0,
            "stayed_bp": 0,
        },
        {
            "bucket": "days_31_60",
            "opening_cents": 8_000,
            "roll_bp": 0,
            "cure_bp": 10_000,
            "stayed_bp": 0,
        },
        {
            "bucket": "days_61_90",
            "opening_cents": 0,
            "roll_bp": None,
            "cure_bp": None,
            "stayed_bp": None,
        },
        {
            "bucket": "over_90",
            "opening_cents": 0,
            "roll_bp": None,
            "cure_bp": None,
            "stayed_bp": None,
        },
    ]
    assert (report["new_overdue_invoices"], report["new_overdue_cents"]) == (2, 8_000)
    assert (report["collected_payments"], report["collected_cents"]) == (3, 13_000)
    assert (report["credits_issued"], report["credits_issued_cents"]) == (1, 2_000)


def test_ageing_migration_empty_and_invalid_period(seeded: SeedStore) -> None:
    report = ageing_migration_report(seeded, "2026-06")
    assert report["opening_total_cents"] == report["closing_total_cents"] == 0
    assert all(not cells for cells in report["matrix"].values())  # type: ignore[union-attr]
    assert report["roll_rates"][0]["roll_bp"] is None  # type: ignore[index]
    with refuses("invalid_period"):
        ageing_migration_report(seeded, "2026-13")
    with refuses("invalid_period"):
        dunning_effectiveness_report(seeded, "June 2026")


def test_collection_analytics_cli(cli_admin: Cli) -> None:
    cli_admin.group("sales").add("customer", "deli", name="Deli Co")
    cli_admin.group("sales").add(
        "invoice",
        "inv-1",
        customer="deli",
        issued_on="2026-05-01",
        due_on="2026-05-15",
        amount_cents=10_000,
    )
    finance = cli_admin.group("finance")
    finance.add(
        "dunning-notice", "dun-1", invoice="inv-1", sent_on="2026-06-01", level=1, channel="email"
    )
    migration = finance.json("ageing-migration", "2026-06")
    assert migration["opening_buckets_cents"]["days_1_30"] == 10_000
    assert migration["closing_buckets_cents"]["days_31_60"] == 10_000
    assert migration["collected_cents"] == 0
    effectiveness = finance.json("dunning-effectiveness", "2026-06")
    assert effectiveness["notices_by_level"][0]["notices"] == 1
    assert effectiveness["notices_by_level"][0]["paid_in_full_within_30_days"] == 0
    assert effectiveness["dso"]["invoiced_cents"] == 0
    assert effectiveness["dso"]["dso_days"] is None
    assert effectiveness["dso"]["outstanding_cents"] == 10_000
