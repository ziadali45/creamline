"""Dunning effectiveness: notice conversion, promises, plans, holds, DSO."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, SeedStore
from test_finance import seed_payment
from test_finance_ageing import seed_hold, seed_notice, seed_promise, seed_write_off
from test_sales import seed_invoice

from creamline.domain_collection_analytics import dunning_effectiveness_report
from creamline.domain_payment_plans import create_payment_plan, pay_instalment

DUNNING_INVOICES = [
    ("inv-a", "deli", "2026-05-01", "2026-05-15", 10_000),
    ("inv-b", "deli", "2026-05-01", "2026-05-15", 6_000),
    ("inv-c", "cafe", "2026-05-20", "2026-06-03", 4_000),
    ("inv-d", "deli", "2026-05-01", "2026-05-15", 9_000),
    ("inv-e", "cafe", "2026-06-01", "2026-07-01", 12_000),
    ("inv-f", "deli", "2026-06-15", "2026-06-29", 5_000),
    ("inv-g", "shop", "2026-05-01", "2026-05-15", 1_000),
]


def _seed_dunning(seeded: SeedStore) -> None:
    seeded.make("customer", "cafe", name="Cafe Co")
    seeded.make("customer", "shop", name="Shop Co")
    for code, customer, issued, due, amount in DUNNING_INVOICES:
        seed_invoice(
            seeded, code, customer=customer, issued_on=issued, due_on=due, amount_cents=amount
        )
    notices = [
        ("dun-a1", "inv-a", "2026-06-01", 1, 0, "email"),
        ("dun-a2", "inv-a", "2026-06-08", 2, 500, "post"),
        ("dun-b1", "inv-b", "2026-06-02", 1, 0, "email"),
        ("dun-c1", "inv-c", "2026-06-05", 1, 0, "email"),
    ]
    for code, invoice, sent, level, fee, channel in notices:
        seed_notice(
            seeded, code, invoice=invoice, sent_on=sent, level=level, fee_cents=fee, channel=channel
        )
    promises = [
        ("prom-a", "inv-a", "2026-06-07", 10_000, "kept"),
        ("prom-b", "inv-b", "2026-06-18", 2_000, "kept"),
        ("prom-c", "inv-c", "2026-06-10", 4_000, "broken"),
    ]
    for code, invoice, promised, amount, outcome in promises:
        seed_promise(seeded, code, invoice=invoice, promised_on=promised, amount_cents=amount)
        seeded.move("payment_promise", code, outcome)
    create_payment_plan(seeded, "plan-1", "inv-d", 3, date(2026, 6, 5), 10, MAKER)
    pay_instalment(seeded, "plan-1-i1", 3_000, date(2026, 6, 5), MAKER)
    pay_instalment(seeded, "plan-1-i2", 3_000, date(2026, 6, 20), MAKER)
    payments = [
        ("pay-a", "inv-a", "2026-06-12", 10_000),
        ("pay-b1", "inv-b", "2026-06-20", 2_000),
        ("pay-c", "inv-c", "2026-06-25", 4_000),
        ("pay-f", "inv-f", "2026-06-28", 5_000),
    ]
    for code, invoice, paid_on, amount in payments:
        seed_payment(seeded, code, invoice=invoice, paid_on=paid_on, amount_cents=amount)
    for code in ("inv-b", "inv-g"):
        seeded.move("invoice", code, "overdue")
    seed_write_off(seeded, "wo-b", invoice="inv-b", proposed_on="2026-06-21", amount_cents=4_000)
    seeded.move("bad_debt_write_off", "wo-b", "approved", actor=ADMIN)
    seed_payment(seeded, "pay-b2", invoice="inv-b", paid_on="2026-06-27", amount_cents=1_000)
    seed_write_off(
        seeded,
        "wo-g",
        invoice="inv-g",
        proposed_on="2026-06-22",
        amount_cents=1_000,
        reason="untraceable",
    )
    seeded.move("bad_debt_write_off", "wo-g", "rejected", actor=ADMIN)
    seed_hold(seeded)
    seed_hold(seeded, "hold-cafe", customer="cafe", placed_on="2026-06-02", reason="limit_breach")
    seeded.move("credit_hold", "hold-cafe", "released", actor=ADMIN)


def test_dunning_effectiveness_exact_figures(seeded: SeedStore) -> None:
    _seed_dunning(seeded)
    report = dunning_effectiveness_report(seeded, "2026-06")
    levels = report["notices_by_level"]
    assert levels[0] == {  # type: ignore[index]
        "level": 1,
        "notices": 3,
        "invoices": 3,
        "fees_cents": 0,
        "settled_after_notice": 2,
        "mean_days_to_settlement": 15,
        "paid_in_full_within_7_days": 0,
        "paid_in_full_within_7_days_bp": 0,
        "paid_in_full_within_14_days": 1,
        "paid_in_full_within_14_days_bp": 3_333,
        "paid_in_full_within_30_days": 2,
        "paid_in_full_within_30_days_bp": 6_667,
    }
    assert levels[1]["paid_in_full_within_7_days_bp"] == 10_000  # type: ignore[index]
    assert levels[1]["mean_days_to_settlement"] == 4  # type: ignore[index]
    assert levels[1]["fees_cents"] == 500  # type: ignore[index]
    assert levels[2]["notices"] == levels[3]["notices"] == 0  # type: ignore[index]
    assert levels[2]["paid_in_full_within_30_days_bp"] is None  # type: ignore[index]
    assert report["promises"] == {
        "promises": 3,
        "kept": 2,
        "broken": 1,
        "cancelled": 0,
        "live": 0,
        "kept_bp": 6_667,
        "broken_bp": 3_333,
        "mean_days_late_kept": 5,
        "kept_without_settlement": 1,
        "promised_cents": 16_000,
    }
    assert report["plan_adherence"] == {
        "instalments_due": 3,
        "paid_without_payment_record": 0,
        "mean_days_late": 5,
        "on_time": 1,
        "on_time_bp": 3_333,
        "late": 1,
        "late_bp": 3_333,
        "missed": 1,
        "missed_bp": 3_333,
        "waived": 0,
    }
    assert report["write_offs"] == {
        "proposed": 2,
        "approved": 1,
        "proposed_cents": 5_000,
        "approved_cents": 4_000,
        "recovery_cents": 1_000,
        "recovered": 0,
        "rejected": 1,
        "recovery_bp": 2_500,
    }
    assert report["credit_holds"] == {
        "placed_in_period": 2,
        "held_customers": 1,
        "active": 1,
        "placed_in_period_released": 1,
        "held_outstanding_cents": 6_000,
        "held_overdue_cents": 6_000,
    }
    assert report["dso"] == {
        "days_in_period": 30,
        "invoiced_cents": 17_000,
        "outstanding_cents": 19_000,
        "slowest_customers": [
            {
                "customer": "deli",
                "name": "Deli Co",
                "invoiced_cents": 5_000,
                "outstanding_cents": 6_000,
                "dso_days": 36,
            },
            {
                "customer": "cafe",
                "name": "Cafe Co",
                "invoiced_cents": 12_000,
                "outstanding_cents": 12_000,
                "dso_days": 30,
            },
        ],
        "dso_days": 33,
        "outstanding_without_period_invoicing_customers": 1,
        "outstanding_without_period_invoicing_cents": 1_000,
    }
