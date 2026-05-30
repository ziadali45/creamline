"""Receivables recovery flow: invoice to payment to write-off.

Ageing reports state balances as of a date and collections
state dunning, promises, and write-offs alone. Neither states
the recovery cycle as it moved in a period: invoices issued,
payments received against their terms, escalation through
dunning, promises kept or broken, plans agreed, holds placed,
credits issued, and debt written off, each dated by its own
recorded date and joined to its invoice where one is recorded.

Invoice paid amounts stand as they are at report time; payment
lag joins each payment to its invoice issue and due dates.
No promise decision date, hold release date, or write-off
recovery amount is recorded: those figures are ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_recovery_cohort import cohort_cells
from creamline.domain_recovery_sections import (
    dunning_cells,
    hold_writeoff_cells,
    invoice_cells,
    payment_cells,
    plan_cells,
    promise_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period, ratio_bp_or_none
from creamline.units import period_bounds, previous_period

_RECOVERY_BASIS = {
    "invoices": "issued in the period; paid and outstanding as "
    "they stand, terms are due less issued",
    "payments": "recorded payments paid in the period, lag from "
    "invoice issue and due dates, late after due",
    "dunning": "notices sent in the period by level and channel, lag from invoice due date",
    "promises_plans": "promises dated and plans first due in the "
    "period; kept share over kept plus broken",
    "holds_writeoffs": "holds placed, write-offs proposed, and credit notes issued in the period",
    "cohort": "period-end outstanding by overdue bucket, "
    "concentration, notice and promise coverage",
    "previous": "the same issued, paid, and claimed derivations "
    "over the previous period; deltas current less previous",
}

_RECOVERY_GAPS = {
    "promise_decided_on": None,
    "hold_released_on": None,
    "write_off_recovered_cents": None,
    "payment_allocation_reference": None,
}


def _headline(
    invoices: list[Record],
    payments: list[Record],
    notices: list[Record],
    period: str,
) -> dict[str, int]:
    """Issued, paid, and dunned totals for one period."""
    issued = in_period(invoices, "issued_on", period)
    paid = [row for row in in_period(payments, "paid_on", period) if row["status"] == "recorded"]
    return {
        "invoices_issued": len(issued),
        "issued_cents": sum(int(row["amount_cents"] or 0) for row in issued),
        "payments": len(paid),
        "paid_cents": sum(int(row["amount_cents"] or 0) for row in paid),
        "notices_sent": len(in_period(notices, "sent_on", period)),
    }


def recovery_flow_report(store: Store, period: str) -> dict[str, object]:
    """Invoice, payment, escalation, and write-off flow for a period."""
    _recovery_flow_start, recovery_flow_end = period_bounds(period)
    invoices = store.all_records("invoice")
    payments = store.all_records("payment")
    notices = store.all_records("dunning_notice")
    promises = store.all_records("payment_promise")
    plans = store.all_records("payment_plan")
    holds = store.all_records("credit_hold")
    write_offs = store.all_records("bad_debt_write_off")
    credits = store.all_records("credit_note")
    invoices_by_code = {str(row["code"]): row for row in invoices}
    period_invoices = in_period(invoices, "issued_on", period)
    period_payments = [
        row for row in in_period(payments, "paid_on", period) if row["status"] == "recorded"
    ]
    invoice_section = invoice_cells(period_invoices, recovery_flow_end)
    payment_section = payment_cells(period_payments, invoices_by_code)
    headline = _headline(invoices, payments, notices, period)
    previous = _headline(invoices, payments, notices, previous_period(period))
    recovery_previous = previous_section(period, previous,
        issued_delta_cents=headline["issued_cents"] - previous["issued_cents"],
        paid_delta_cents=headline["paid_cents"] - previous["paid_cents"])  # fmt: skip
    recovery_sections: dict[str, object] = {
        "invoices": invoice_section,
        "payments": payment_section,
        "dunning": dunning_cells(in_period(notices, "sent_on", period), invoices_by_code),
        "promises": promise_cells(in_period(promises, "promised_on", period), recovery_flow_end),
        "plans": plan_cells(in_period(plans, "first_due_on", period), recovery_flow_end),
        "holds_writeoffs": hold_writeoff_cells(
            in_period(holds, "placed_on", period),
            in_period(write_offs, "proposed_on", period),
            in_period(credits, "issued_on", period),
        ),
        "cohort": cohort_cells(
            period_invoices,
            period_payments,
            in_period(notices, "sent_on", period),
            in_period(promises, "promised_on", period),
            recovery_flow_end,
        ),
        "cycle": {
            "issued_cents": invoice_section["amount_cents"],
            "paid_in_period_cents": payment_section["amount_cents"],
            "paid_share_of_issued_bp": ratio_bp_or_none(
                int(str(payment_section["amount_cents"])),
                int(str(invoice_section["amount_cents"])),
            ),
            "outstanding_on_issued_cents": invoice_section["outstanding_cents"],
            "notices_sent": headline["notices_sent"],
        },
        "previous": recovery_previous,
    }
    return analytics_report(period, _RECOVERY_BASIS, recovery_sections, gaps=dict(_RECOVERY_GAPS))
