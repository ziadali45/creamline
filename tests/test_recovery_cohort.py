"""Recovery cohort exposure and command surface."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_recovery_flow import _recovery_scenario

from creamline.domain_recovery_flow import recovery_flow_report


def test_recovery_cohort_exposure(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    cohort = section(recovery_flow_report(seeded, "2026-06"), "cohort")
    assert cohort["open_invoices"] == 2
    assert cohort["open_codes"] == ["inv-b", "inv-c"]
    assert cohort["outstanding_cents"] == 8_000
    assert cohort["buckets"] == {"overdue_1_30": {"invoices": 2, "outstanding_cents": 8_000}}
    assert cohort["overdue_days"] == {
        "count": 2,
        "total": 19,
        "mean": 9,
        "median": 9,
        "min": 6,
        "max": 13,
    }
    assert cohort["customers_with_balance"] == 1
    assert cohort["top_customer"] == {
        "customer": "deli",
        "outstanding_cents": 8_000,
        "share_bp": 10_000,
    }
    assert cohort["noticed_open_codes"] == ["inv-c"]
    assert cohort["promised_open_codes"] == ["inv-c"]
    assert cohort["paid_after_notice_codes"] == []
    assert cohort["collection_rate_bp"] == 5897
    assert cohort["dso_proxy_days"] == 12


def test_recovery_flow_cli(cli_admin: Cli) -> None:
    sales = cli_admin.group("sales")
    sales.add(
        "customer",
        "deli",
        name="Deli Co",
        channel="wholesale",
        payment_terms_days=14,
        credit_limit_cents=100_000,
    )
    sales.add(
        "invoice",
        "inv-cli",
        customer="deli",
        issued_on="2026-06-01",
        due_on="2026-06-15",
        amount_cents=9_000,
    )
    sales.add(
        "payment",
        "pay-cli",
        invoice="inv-cli",
        paid_on="2026-06-14",
        amount_cents=9_000,
        method="bank",
    )
    report = cli_admin.group("finance").json("recovery-flow", "2026-06")
    assert report["invoices"]["amount_cents"] == 9_000
    assert report["payments"]["amount_cents"] == 9_000
    assert report["cohort"]["open_invoices"] == 0
    assert report["cycle"]["paid_share_of_issued_bp"] == 10_000
