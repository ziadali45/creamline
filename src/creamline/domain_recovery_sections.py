"""Cell builders for receivables recovery reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import WEEKDAYS, date_of


def _int(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _lag(first: Record, first_field: str, second: Record, second_field: str) -> int | None:
    opens = date_of(first.get(first_field))
    closes = date_of(second.get(second_field))
    return (closes - opens).days if opens and closes else None


def invoice_cells(rows: list[Record], end: date) -> dict[str, object]:
    """Invoices issued in the period and their standing outcome."""
    amounts = [_int(row, "amount_cents") for row in rows]
    paid = [_int(row, "paid_cents") for row in rows]
    terms = [lag for row in rows if (lag := _lag(row, "issued_on", row, "due_on")) is not None]
    by_customer = {
        customer: {
            "invoices": len(group),
            "amount_cents": sum(_int(row, "amount_cents") for row in group),
            "paid_cents": sum(_int(row, "paid_cents") for row in group),
            "outstanding_cents": sum(
                _int(row, "amount_cents") - _int(row, "paid_cents") for row in group
            ),
        }
        for customer, group in sorted(grouped_by(rows, "customer").items())
    }
    largest = max(rows, key=lambda row: (_int(row, "amount_cents"), str(row["code"])), default=None)
    return {
        "invoices": len(rows),
        "by_status": count_by(rows, "status"),
        "by_customer": by_customer,
        "amount_cents": sum(amounts),
        "paid_cents": sum(paid),
        "outstanding_cents": sum(amounts) - sum(paid),
        "paid_share_bp": ratio_bp_or_none(sum(paid), sum(amounts)),
        "amount_distribution_cents": distribution(amounts),
        "terms_days": distribution(terms),
        "due_in_period": sum(
            1 for row in rows if (due := date_of(row.get("due_on"))) is not None and due <= end
        ),
        "overdue_codes": sorted(str(row["code"]) for row in rows if row["status"] == "overdue"),
        "largest_invoice": (
            {
                "invoice": largest["code"],
                "customer": largest["customer"],
                "amount_cents": _int(largest, "amount_cents"),
                "share_bp": ratio_bp_or_none(_int(largest, "amount_cents"), sum(amounts)),
            }
            if largest is not None
            else None
        ),
        "issued_by_weekday": count_by(
            rows,
            lambda row: WEEKDAYS[(date_of(row.get("issued_on")) or end).weekday()],
        ),
    }


def payment_cells(payments: list[Record], invoices: dict[str, Record]) -> dict[str, object]:
    """Payments recorded in the period, joined to invoice terms."""
    amounts = [_int(row, "amount_cents") for row in payments]
    issue_lags = [
        lag
        for row in payments
        if (invoice := invoices.get(str(row["invoice"]))) is not None
        and (lag := _lag(invoice, "issued_on", row, "paid_on")) is not None
    ]
    due_lags = [
        lag
        for row in payments
        if (invoice := invoices.get(str(row["invoice"]))) is not None
        and (lag := _lag(invoice, "due_on", row, "paid_on")) is not None
    ]
    by_method = {
        method: {
            "payments": len(group),
            "amount_cents": sum(_int(row, "amount_cents") for row in group),
            "share_bp": ratio_bp_or_none(
                sum(_int(row, "amount_cents") for row in group), sum(amounts)
            ),
        }
        for method, group in sorted(grouped_by(payments, "method").items())
    }
    by_customer: dict[str, dict[str, int]] = {}
    for row in payments:
        invoice = invoices.get(str(row["invoice"]))
        customer = str(invoice["customer"]) if invoice else "(unknown)"
        cell = by_customer.setdefault(customer, {"payments": 0, "amount_cents": 0})
        cell["payments"] += 1
        cell["amount_cents"] += _int(row, "amount_cents")
    return {
        "payments": len(payments),
        "amount_cents": sum(amounts),
        "amount_distribution_cents": distribution(amounts),
        "by_method": by_method,
        "by_customer": dict(sorted(by_customer.items())),
        "invoices_paid": len({str(row["invoice"]) for row in payments}),
        "issue_to_payment_days": distribution(issue_lags),
        "due_to_payment_days": distribution(due_lags),
        "late_payments": sum(1 for lag in due_lags if lag > 0),
        "early_or_on_time_payments": sum(1 for lag in due_lags if lag <= 0),
        "paid_by_weekday": count_by(
            payments,
            lambda row: WEEKDAYS[(date_of(row.get("paid_on")) or date(2000, 1, 3)).weekday()],
        ),
    }


def dunning_cells(notices: list[Record], invoices: dict[str, Record]) -> dict[str, object]:
    """Dunning notices sent in the period and their escalation."""
    lags = [
        lag
        for row in notices
        if (invoice := invoices.get(str(row["invoice"]))) is not None
        and (lag := _lag(invoice, "due_on", row, "sent_on")) is not None
    ]
    by_level = {
        level: {
            "notices": len(group),
            "fees_cents": sum(_int(row, "fee_cents") for row in group),
            "invoices": len({str(row["invoice"]) for row in group}),
        }
        for level, group in sorted(grouped_by(notices, "level").items())
    }
    return {
        "notices": len(notices),
        "by_status": count_by(notices, "status"),
        "by_level": by_level,
        "by_channel": count_by(notices, "channel"),
        "fees_cents": sum(_int(row, "fee_cents") for row in notices),
        "invoices_dunned": len({str(row["invoice"]) for row in notices}),
        "repeat_invoices": sorted(
            invoice for invoice, group in grouped_by(notices, "invoice").items() if len(group) >= 2
        ),
        "due_to_notice_days": distribution(lags),
        "highest_level": max((_int(row, "level") for row in notices), default=0),
    }


def promise_cells(promises: list[Record], end: date) -> dict[str, object]:
    """Payment promises dated in the period and their outcome."""
    kept = [row for row in promises if row["status"] == "kept"]
    broken = [row for row in promises if row["status"] == "broken"]
    live = [row for row in promises if row["status"] == "promised"]
    return {
        "promises": len(promises),
        "by_status": count_by(promises, "status"),
        "promised_cents": sum(_int(row, "amount_cents") for row in promises),
        "kept_cents": sum(_int(row, "amount_cents") for row in kept),
        "broken_cents": sum(_int(row, "amount_cents") for row in broken),
        "live_cents": sum(_int(row, "amount_cents") for row in live),
        "kept_bp": ratio_bp_or_none(len(kept), len(kept) + len(broken)),
        "kept_value_bp": ratio_bp_or_none(
            sum(_int(row, "amount_cents") for row in kept),
            sum(_int(row, "amount_cents") for row in kept + broken),
        ),
        "overdue_live_codes": sorted(
            str(row["code"])
            for row in live
            if (promised := date_of(row.get("promised_on"))) is not None and promised < end
        ),
        "by_contact": count_by(promises, "contact"),
        "amount_distribution_cents": distribution(_int(row, "amount_cents") for row in promises),
    }


def plan_cells(plans: list[Record], end: date) -> dict[str, object]:
    """Payment plans whose first instalment fell in the period."""
    totals = [_int(row, "total_cents") for row in plans]
    return {
        "plans": len(plans),
        "by_status": count_by(plans, "status"),
        "total_cents": sum(totals),
        "instalments": sum(_int(row, "instalments") for row in plans),
        "instalment_distribution": distribution(_int(row, "instalments") for row in plans),
        "interval_days": distribution(_int(row, "interval_days") for row in plans),
        "mean_instalment_cents": (
            sum(totals) // sum(_int(row, "instalments") for row in plans)
            if plans and sum(_int(row, "instalments") for row in plans)
            else None
        ),
        "active_codes": sorted(str(row["code"]) for row in plans if row["status"] == "active"),
        "defaulted_codes": sorted(
            str(row["code"]) for row in plans if row["status"] == "defaulted"
        ),
        "first_due_before_period_end": sum(
            1
            for row in plans
            if (due := date_of(row.get("first_due_on"))) is not None and due <= end
        ),
    }


def hold_writeoff_cells(
    holds: list[Record],
    write_offs: list[Record],
    credits: list[Record],
) -> dict[str, object]:
    """Credit holds placed, write-offs proposed, credits issued."""
    return {
        "holds_placed": len(holds),
        "holds_by_status": count_by(holds, "status"),
        "holds_by_reason": count_by(holds, "reason"),
        "hold_customers": sorted({str(row["customer"]) for row in holds}),
        "overdue_at_placement_cents": sum(_int(row, "overdue_cents_at_placement") for row in holds),
        "write_offs": len(write_offs),
        "write_offs_by_status": count_by(write_offs, "status"),
        "write_offs_by_reason": count_by(write_offs, "reason"),
        "proposed_write_off_cents": sum(_int(row, "amount_cents") for row in write_offs),
        "approved_write_off_cents": sum(
            _int(row, "amount_cents")
            for row in write_offs
            if row["status"] in ("approved", "recovered")
        ),
        "credit_notes": len(credits),
        "credit_notes_by_status": count_by(credits, "status"),
        "credit_notes_by_reason": count_by(credits, "reason"),
        "issued_credit_cents": sum(
            _int(row, "amount_cents") for row in credits if row["status"] == "issued"
        ),
    }
