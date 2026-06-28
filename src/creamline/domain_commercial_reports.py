"""Commercial reports: discounts, price moves, targets, exposure.

Reports read the same records the validators govern: active
agreements with expiry pressure, pending price moves sized
exactly, channel targets against invoices actually issued, and
open balances against each customer's credit limit.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

from creamline.declarations import Record
from creamline.domain_commercial_pricing import customer_channels
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    distinct_of,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import date_of, ratio_bp


def _discount_row(row: Record, today: date) -> dict[str, object]:
    starts, ends = date_of(row["starts_on"]), date_of(row["ends_on"])
    return {
        **pick(
            row,
            "code",
            "customer",
            "product_name",
            "discount_bp",
            "minimum_units",
            "starts_on",
            "ends_on",
        ),
        "live_today": bool(starts and ends and starts <= today <= ends),
        "days_left": (ends - today).days if ends else 0,
    }


def discount_register(store: Store, today: date) -> dict[str, object]:
    """Active discount agreements, with expiry pressure named."""
    active = store.all_records("discount_agreement", filters={"status": "active"})
    rows = [_discount_row(row, today) for row in active]
    rows.sort(key=lambda row: (str(row["ends_on"]), str(row["code"])))
    discount_register_figures: dict[str, object] = {
        "agreements": rows,
        "active_agreements": len(rows),
        "live_today": sum(1 for row in rows if row["live_today"]),
        "expiring_within_30d": sum(1 for row in rows if 0 <= int(str(row["days_left"])) <= 30),
        "expired_but_active": sum(1 for row in rows if int(str(row["days_left"])) < 0),
        "deepest_discount_bp": max((int(str(row["discount_bp"])) for row in rows), default=0),
        "customers_covered": distinct_of(rows, "customer"),
    }
    return as_of_report(today, **discount_register_figures)


def _price_change_row(row: Record, today: date) -> dict[str, object]:
    current = int(row["current_price_cents"] or 0)
    proposed = int(row["proposed_price_cents"] or 0)
    return {
        **pick(row, "code", "product_name", "channel", "status", "effective_from", "reason"),
        "current_price_cents": current,
        "proposed_price_cents": proposed,
        "change_cents": proposed - current,
        "change_bp": ratio_bp(proposed - current, current) if current else None,
        "overdue_to_apply": row["status"] == "approved"
        and str(row["effective_from"]) < today.isoformat(),
    }


def price_change_register(store: Store, today: date) -> dict[str, object]:
    """Price moves awaiting approval or application, sized exactly."""
    requests = store.all_records("price_change_request")
    pending = [
        _price_change_row(row, today)
        for row in requests
        if row["status"] in ("submitted", "approved")
    ]
    pending.sort(key=lambda row: (str(row["effective_from"]), str(row["code"])))
    tallied = count_by(requests, "status")
    commercial_counts = {
        status: tallied.get(status, 0)
        for status in ("submitted", "approved", "applied", "declined")
    }
    return {
        "as_of": today.isoformat(),
        "pending": pending,
        **commercial_counts,
        "overdue_to_apply": sum(1 for row in pending if row["overdue_to_apply"]),
        "increases_pending": sum(1 for row in pending if int(str(row["change_cents"])) > 0),
        "decreases_pending": sum(1 for row in pending if int(str(row["change_cents"])) < 0),
    }


def _target_row(
    row: Record, invoiced: dict[str, int], commercial_counts: dict[str, int]
) -> dict[str, object]:
    channel = str(row["channel"])
    goal = int(row["target_cents"] or 0)
    actual = invoiced.get(channel, 0)
    return {
        **pick(row, "code", "channel", "target_units"),
        "target_cents": goal,
        "invoiced_cents": actual,
        "invoices": commercial_counts.get(channel, 0),
        "attainment_bp": ratio_bp(actual, goal) if goal else 0,
        "remaining_cents": max(goal - actual, 0),
        "met": actual >= goal,
    }


def sales_target_attainment(store: Store, period: str) -> dict[str, object]:
    """Confirmed channel targets versus invoices issued in period."""
    channels = customer_channels(store)
    issued = period_rows(store, "invoice", "issued_on", period, exclude_statuses=("void",))

    def channel_of(invoice: Mapping[str, object]) -> str:
        return channels.get(str(invoice["customer"]), "unknown")

    invoiced = sum_by(issued, channel_of, "amount_cents")
    invoice_count = count_by(issued, channel_of)
    confirmed = store.all_records("sales_target", filters={"period": period, "status": "confirmed"})
    rows = [_target_row(target, invoiced, invoice_count) for target in confirmed]
    rows.sort(key=lambda row: str(row["channel"]))
    total_goal = sum(int(str(row["target_cents"])) for row in rows)
    total_actual = sum(int(str(row["invoiced_cents"])) for row in rows)
    sales_target_attainment_figures: dict[str, object] = {
        "channels": rows,
        "target_cents": total_goal,
        "invoiced_cents": total_actual,
        "attainment_bp": ratio_bp(total_actual, total_goal) if total_goal else 0,
        "channels_met": sum(1 for row in rows if row["met"]),
        "unconfirmed_targets": len(
            [
                row
                for row in store.all_records("sales_target", filters={"period": period})
                if row["status"] == "draft"
            ]
        ),
    }
    return period_report(period, **sales_target_attainment_figures)


def _credit_row(terms: Record, owed: dict[str, int], overdue: dict[str, int]) -> dict[str, object]:
    customer = str(terms["customer"])
    limit = int(terms["credit_limit_cents"] or 0)
    balance = owed.get(customer, 0)
    return {
        **pick(
            terms,
            "code",
            "customer",
            "payment_terms_days",
            "early_payment_discount_bp",
            "early_window_days",
        ),
        "credit_limit_cents": limit,
        "owed_cents": balance,
        "overdue_cents": overdue.get(customer, 0),
        "headroom_cents": limit - balance if limit else None,
        "utilisation_bp": ratio_bp(balance, limit) if limit else None,
        "over_limit": bool(limit) and balance > limit,
    }


def _balance(invoice: Mapping[str, object]) -> int:
    return int(str(invoice["amount_cents"] or 0)) - int(str(invoice["paid_cents"] or 0))


def credit_exposure(store: Store, today: date) -> dict[str, object]:
    """Open invoice balances against each customer's credit limit."""
    open_statuses = ("issued", "part_paid", "overdue")
    by_customer = grouped_by(
        store.all_records("invoice"),
        "customer",
        where=lambda invoice: invoice["status"] in open_statuses and _balance(invoice) > 0,
    )
    open_rows = [row for rows in by_customer.values() for row in rows]
    owed = sum_by(open_rows, "customer", _balance)
    overdue = sum_by(
        [row for row in open_rows if str(row["due_on"]) < today.isoformat()], "customer", _balance
    )
    active_terms = store.all_records("customer_terms", filters={"status": "active"})
    rows = [_credit_row(terms, owed, overdue) for terms in active_terms]
    rows.sort(key=lambda row: (-int(str(row["owed_cents"])), str(row["customer"])))
    governed = {str(row["customer"]) for row in rows}
    credit_exposure_figures: dict[str, object] = {
        "customers": rows,
        "active_terms": len(rows),
        "total_owed_cents": sum(int(str(row["owed_cents"])) for row in rows),
        "total_overdue_cents": sum(int(str(row["overdue_cents"])) for row in rows),
        "over_limit_customers": [str(row["customer"]) for row in rows if row["over_limit"]],
        "customers_without_terms": sorted(
            str(c["code"])
            for c in store.all_records("customer")
            if c["status"] == "active" and str(c["code"]) not in governed
        ),
        "owed_without_terms_cents": sum(
            balance for customer, balance in owed.items() if customer not in governed
        ),
    }
    return as_of_report(today, **credit_exposure_figures)
