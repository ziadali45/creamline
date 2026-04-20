"""Receivables recovery flow: exact invoice-to-write-off figures."""

from __future__ import annotations

from conftest import ADMIN, SeedStore, section
from test_finance import seed_credit, seed_invoice, seed_payment
from test_finance_ageing import seed_hold, seed_notice, seed_promise, seed_write_off

from creamline.domain_recovery_flow import recovery_flow_report


def _recovery_scenario(seeded: SeedStore) -> None:
    seed_invoice(seeded, "inv-may", issued_on="2026-05-04", due_on="2026-05-18", amount_cents=8_000)
    seed_payment(seeded, "pay-may", invoice="inv-may", paid_on="2026-05-20", amount_cents=8_000)
    seed_invoice(seeded, "inv-a", issued_on="2026-06-01", due_on="2026-06-15", amount_cents=10_000)
    seed_invoice(seeded, "inv-b", issued_on="2026-06-03", due_on="2026-06-24", amount_cents=6_000)
    seed_invoice(seeded, "inv-c", issued_on="2026-06-10", due_on="2026-06-17", amount_cents=4_000)
    seed_payment(seeded, "pay-a1", invoice="inv-a", paid_on="2026-06-14", amount_cents=6_000)
    seed_payment(seeded, "pay-a2", invoice="inv-a", paid_on="2026-06-20", amount_cents=4_000)
    seed_payment(seeded, "pay-b", invoice="inv-b", paid_on="2026-06-25", amount_cents=1_500)
    seed_notice(seeded, "dun-c1", invoice="inv-c", sent_on="2026-06-19", level=1)
    seed_notice(
        seeded,
        "dun-c2",
        invoice="inv-c",
        sent_on="2026-06-26",
        level=2,
        channel="post",
        fee_cents=500,
    )
    seed_promise(seeded, "prom-c", invoice="inv-c", promised_on="2026-06-28", amount_cents=2_000)
    seeded.move("invoice", "inv-c", "overdue")
    seed_write_off(seeded, "wo-c", invoice="inv-c", proposed_on="2026-06-29", amount_cents=1_000)
    seeded.move("bad_debt_write_off", "wo-c", "approved", actor=ADMIN)
    seed_credit(seeded, "cn-b", invoice="inv-b", issued_on="2026-06-27", amount_cents=500)
    seeded.move("credit_note", "cn-b", "issued")
    seed_hold(seeded, "hold-1", placed_on="2026-06-21", overdue_cents_at_placement=4_000)


def test_recovery_invoice_and_payment_figures(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    recovery_flow_result = recovery_flow_report(seeded, "2026-06")
    invoices = section(recovery_flow_result, "invoices")
    assert invoices["invoices"] == 3
    assert invoices["amount_cents"] == 19_500
    assert invoices["paid_cents"] == 11_500
    assert invoices["outstanding_cents"] == 8_000
    assert invoices["paid_share_bp"] == 5897
    assert invoices["by_status"] == {"overdue": 1, "paid": 1, "part_paid": 1}
    assert invoices["overdue_codes"] == ["inv-c"]
    assert invoices["due_in_period"] == 3
    assert invoices["terms_days"] == {
        "count": 3,
        "total": 42,
        "mean": 14,
        "median": 14,
        "min": 7,
        "max": 21,
    }
    payments = section(recovery_flow_result, "payments")
    assert payments["payments"] == 3
    assert payments["amount_cents"] == 11_500
    assert payments["invoices_paid"] == 2
    assert payments["late_payments"] == 2
    assert payments["early_or_on_time_payments"] == 1
    assert payments["due_to_payment_days"]["total"] == 5
    cycle = section(recovery_flow_result, "cycle")
    assert cycle["paid_share_of_issued_bp"] == 5897
    assert cycle["notices_sent"] == 2
    previous = section(recovery_flow_result, "previous")
    assert previous["issued_cents"] == 8_000
    assert previous["paid_cents"] == 8_000
    assert previous["issued_delta_cents"] == 11_500
    assert previous["paid_delta_cents"] == 3_500


def test_recovery_escalation_figures(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    recovery_flow_result = recovery_flow_report(seeded, "2026-06")
    dunning = section(recovery_flow_result, "dunning")
    assert dunning["notices"] == 2
    assert dunning["fees_cents"] == 500
    assert dunning["repeat_invoices"] == ["inv-c"]
    assert dunning["highest_level"] == 2
    assert dunning["due_to_notice_days"]["total"] == 11
    promises = section(recovery_flow_result, "promises")
    assert promises["promises"] == 1
    assert promises["live_cents"] == 2_000
    assert promises["kept_bp"] is None
    holds = section(recovery_flow_result, "holds_writeoffs")
    assert holds["holds_placed"] == 1
    assert holds["overdue_at_placement_cents"] == 4_000
    assert holds["approved_write_off_cents"] == 1_000
    assert holds["issued_credit_cents"] == 500
    gaps = section(recovery_flow_result, "gaps")
    assert gaps["promise_decided_on"] is None
    assert gaps["hold_released_on"] is None
