"""Commercial reports: discounts, price moves, targets, exposure.

Reports read the same records the validators govern: active
agreements with expiry pressure, pending price moves sized
exactly, channel targets against invoices actually issued, and
open balances against each customer's credit limit.
"""

from __future__ import annotations

from datetime import date

from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp


def discount_register(store: Store, today: date) -> dict[str, object]:
    """Active discount agreements, with expiry pressure named."""
    rows = []
    for row in store.all_records("discount_agreement", filters={"status": "active"}):
        starts, ends = date_of(row["starts_on"]), date_of(row["ends_on"])
        rows.append(
            {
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
        )
    rows.sort(key=lambda row: (str(row["ends_on"]), str(row["code"])))
    return {
        "as_of": today.isoformat(),
        "agreements": rows,
        "active_agreements": len(rows),
        "live_today": sum(1 for row in rows if row["live_today"]),
        "expiring_within_30d": sum(1 for row in rows if 0 <= int(str(row["days_left"])) <= 30),
        "expired_but_active": sum(1 for row in rows if int(str(row["days_left"])) < 0),
        "deepest_discount_bp": max((int(str(row["discount_bp"])) for row in rows), default=0),
        "customers_covered": len({str(row["customer"]) for row in rows}),
    }


def price_change_register(store: Store, today: date) -> dict[str, object]:
    """Price moves awaiting approval or application, sized exactly."""
    requests = store.all_records("price_change_request")
    pending = []
    for row in requests:
        if row["status"] not in ("submitted", "approved"):
            continue
        current = int(row["current_price_cents"] or 0)
        proposed = int(row["proposed_price_cents"] or 0)
        pending.append(
            {
                **pick(
                    row, "code", "product_name", "channel", "status", "effective_from", "reason"
                ),
                "current_price_cents": current,
                "proposed_price_cents": proposed,
                "change_cents": proposed - current,
                "change_bp": ratio_bp(proposed - current, current) if current else None,
                "overdue_to_apply": row["status"] == "approved"
                and str(row["effective_from"]) < today.isoformat(),
            }
        )
    pending.sort(key=lambda row: (str(row["effective_from"]), str(row["code"])))
    counts = {
        status: sum(1 for row in requests if row["status"] == status)
        for status in ("submitted", "approved", "applied", "declined")
    }
    return {
        "as_of": today.isoformat(),
        "pending": pending,
        **counts,
        "overdue_to_apply": sum(1 for row in pending if row["overdue_to_apply"]),
        "increases_pending": sum(1 for row in pending if int(str(row["change_cents"])) > 0),
        "decreases_pending": sum(1 for row in pending if int(str(row["change_cents"])) < 0),
    }


def sales_target_attainment(store: Store, period: str) -> dict[str, object]:
    """Confirmed channel targets versus invoices issued in period."""
    start, end = period_bounds(period)
    channels = {str(c["code"]): str(c["channel"]) for c in store.all_records("customer")}
    invoiced: dict[str, int] = {}
    invoice_count: dict[str, int] = {}
    for invoice in store.all_records("invoice"):
        if invoice["status"] == "void":
            continue
        if not start.isoformat() <= str(invoice["issued_on"]) <= end.isoformat():
            continue
        channel = channels.get(str(invoice["customer"]), "unknown")
        invoiced[channel] = invoiced.get(channel, 0) + int(invoice["amount_cents"] or 0)
        invoice_count[channel] = invoice_count.get(channel, 0) + 1
    rows = []
    for target in store.all_records(
        "sales_target", filters={"period": period, "status": "confirmed"}
    ):
        channel = str(target["channel"])
        goal = int(target["target_cents"] or 0)
        actual = invoiced.get(channel, 0)
        rows.append(
            {
                **pick(target, "code", "channel", "target_units"),
                "target_cents": goal,
                "invoiced_cents": actual,
                "invoices": invoice_count.get(channel, 0),
                "attainment_bp": ratio_bp(actual, goal) if goal else 0,
                "remaining_cents": max(goal - actual, 0),
                "met": actual >= goal,
            }
        )
    rows.sort(key=lambda row: str(row["channel"]))
    total_goal = sum(int(str(row["target_cents"])) for row in rows)
    total_actual = sum(int(str(row["invoiced_cents"])) for row in rows)
    return {
        "period": period,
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


def credit_exposure(store: Store, today: date) -> dict[str, object]:
    """Open invoice balances against each customer's credit limit."""
    open_statuses = ("issued", "part_paid", "overdue")
    owed: dict[str, int] = {}
    overdue: dict[str, int] = {}
    for invoice in store.all_records("invoice"):
        if invoice["status"] not in open_statuses:
            continue
        balance = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
        if balance <= 0:
            continue
        customer = str(invoice["customer"])
        owed[customer] = owed.get(customer, 0) + balance
        if str(invoice["due_on"]) < today.isoformat():
            overdue[customer] = overdue.get(customer, 0) + balance
    rows = []
    for terms in store.all_records("customer_terms", filters={"status": "active"}):
        customer = str(terms["customer"])
        limit = int(terms["credit_limit_cents"] or 0)
        balance = owed.get(customer, 0)
        rows.append(
            {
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
        )
    rows.sort(key=lambda row: (-int(str(row["owed_cents"])), str(row["customer"])))
    governed = {str(row["customer"]) for row in rows}
    return {
        "as_of": today.isoformat(),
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
