"""Receivables recovery depth: customer cells and method splits."""

from __future__ import annotations

from conftest import SeedStore, section
from test_finance import seed_invoice, seed_payment
from test_recovery_flow import _recovery_scenario

from creamline.domain_recovery_flow import recovery_flow_report


def test_recovery_customer_cells(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    recovery_depth_result = recovery_flow_report(seeded, "2026-06")
    invoices = section(recovery_depth_result, "invoices")
    assert invoices["by_customer"] == {
        "deli": {
            "invoices": 3,
            "amount_cents": 19_500,
            "paid_cents": 11_500,
            "outstanding_cents": 8_000,
        }
    }
    assert invoices["largest_invoice"] == {
        "invoice": "inv-a",
        "customer": "deli",
        "amount_cents": 10_000,
        "share_bp": 5128,
    }
    assert invoices["amount_distribution_cents"] == {
        "count": 3,
        "total": 19_500,
        "mean": 6_500,
        "median": 5_500,
        "min": 4_000,
        "max": 10_000,
    }
    payments = section(recovery_depth_result, "payments")
    assert payments["by_customer"] == {"deli": {"payments": 3, "amount_cents": 11_500}}
    assert payments["amount_distribution_cents"]["median"] == 4_000
    assert payments["issue_to_payment_days"] == {
        "count": 3,
        "total": 54,
        "mean": 18,
        "median": 19,
        "min": 13,
        "max": 22,
    }


def test_recovery_second_customer_and_methods(seeded: SeedStore) -> None:
    seeded.make(
        "customer",
        "cafe",
        name="Cafe Co",
        channel="wholesale",
        payment_terms_days=21,
        credit_limit_cents=50_000,
    )
    seed_invoice(
        seeded,
        "inv-cafe",
        customer="cafe",
        issued_on="2026-06-02",
        due_on="2026-06-23",
        amount_cents=7_500,
    )
    seed_payment(
        seeded,
        "pay-cafe",
        invoice="inv-cafe",
        paid_on="2026-06-23",
        amount_cents=7_500,
        method="card",
    )
    seed_invoice(
        seeded, "inv-deli", issued_on="2026-06-05", due_on="2026-06-12", amount_cents=2_500
    )
    seed_payment(
        seeded,
        "pay-deli",
        invoice="inv-deli",
        paid_on="2026-06-30",
        amount_cents=1_000,
        method="cash",
    )
    recovery_depth_result = recovery_flow_report(seeded, "2026-06")
    invoices = section(recovery_depth_result, "invoices")
    assert invoices["by_customer"]["cafe"]["outstanding_cents"] == 0
    assert invoices["by_customer"]["deli"]["outstanding_cents"] == 1_500
    payments = section(recovery_depth_result, "payments")
    assert payments["by_method"] == {
        "card": {"payments": 1, "amount_cents": 7_500, "share_bp": 8824},
        "cash": {"payments": 1, "amount_cents": 1_000, "share_bp": 1176},
    }
    assert payments["late_payments"] == 1
    assert payments["early_or_on_time_payments"] == 1
    assert payments["due_to_payment_days"]["max"] == 18


def test_recovery_empty_period(seeded: SeedStore) -> None:
    recovery_depth_result = recovery_flow_report(seeded, "2026-06")
    invoices = section(recovery_depth_result, "invoices")
    assert invoices["invoices"] == 0
    assert invoices["amount_cents"] == 0
    assert invoices["paid_share_bp"] is None
    assert invoices["largest_invoice"] is None
    payments = section(recovery_depth_result, "payments")
    assert payments["payments"] == 0
    assert payments["amount_distribution_cents"]["mean"] is None
    cycle = section(recovery_depth_result, "cycle")
    assert cycle["paid_share_of_issued_bp"] is None
    previous = section(recovery_depth_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["issued_delta_cents"] == 0
