"""Receivables aging and customer statements.

Split from sales at the reporting seam: sales keeps order
fulfilment, invoicing, and payment balance rules; this module
only reads invoices and payments to age what is owed and to
state one customer's position. Open invoice states are owned
by domain_sales, where the invoice lifecycle rules live.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.domain_sales import OPEN_INVOICE_STATES
from creamline.summaries import merged_summary
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store


def receivables(store: Store, today: date) -> dict[str, object]:
    buckets = {"current": 0, "1_30_days": 0, "31_60_days": 0, "over_60_days": 0}
    rows: list[dict[str, object]] = []
    for invoice in store.all_records("invoice"):
        if invoice["status"] not in OPEN_INVOICE_STATES:
            continue
        outstanding = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
        if outstanding <= 0:
            continue
        due = date_of(invoice["due_on"]) or today
        overdue_days = (today - due).days
        bucket = (
            "current"
            if overdue_days <= 0
            else "1_30_days"
            if overdue_days <= 30
            else "31_60_days"
            if overdue_days <= 60
            else "over_60_days"
        )
        buckets[bucket] += outstanding
        rows.append(
            {
                "invoice": invoice["code"],
                "customer": invoice["customer"],
                "due_on": invoice["due_on"],
                "outstanding_cents": outstanding,
                "overdue_days": max(0, overdue_days),
                "bucket": bucket,
            }
        )
    rows.sort(key=lambda row: str(row["due_on"]))
    return {
        "as_of": today.isoformat(),
        "buckets_cents": buckets,
        "total_outstanding_cents": sum(buckets.values()),
        "invoices": rows,
    }


def customer_statement(store: Store, customer_code: str, today: date) -> dict[str, object]:
    """One customer's invoices, payments, credits, and balance.

    Invoice amounts already reflect issued credit notes, so the
    outstanding balance is amount minus paid over open invoices;
    credits are listed for the paper trail, not double-counted.
    """
    customer = store.get("customer", customer_code)
    invoices = [
        row
        for row in store.all_records("invoice", filters={"customer": customer_code})
        if row["status"] != "void"
    ]
    invoice_codes = {str(row["code"]) for row in invoices}
    payments = [
        row
        for row in store.all_records("payment", filters={"status": "recorded"})
        if str(row["invoice"]) in invoice_codes
    ]
    credits = [
        row
        for row in store.all_records("credit_note", filters={"status": "issued"})
        if str(row["invoice"]) in invoice_codes
    ]
    open_rows = [row for row in invoices if row["status"] in OPEN_INVOICE_STATES]
    outstanding = sum(
        int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0) for row in open_rows
    )
    overdue = [
        row
        for row in open_rows
        if (date_of(row["due_on"]) or today) < today
        and int(row["amount_cents"] or 0) > int(row["paid_cents"] or 0)
    ]
    return {
        "customer": customer["code"],
        "as_of": today.isoformat(),
        "invoices": [
            {
                "code": row["code"],
                "issued_on": row["issued_on"],
                "due_on": row["due_on"],
                "amount_cents": row["amount_cents"],
                "paid_cents": row["paid_cents"],
                "outstanding_cents": int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0),
                "status": row["status"],
            }
            for row in sorted(invoices, key=lambda row: str(row["issued_on"]))
        ],
        "payments_cents": sum(int(row["amount_cents"] or 0) for row in payments),
        "credits_issued_cents": sum(int(row["amount_cents"] or 0) for row in credits),
        "outstanding_cents": outstanding,
        "overdue_invoices": [str(row["code"]) for row in overdue],
        "overdue_cents": sum(
            int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0) for row in overdue
        ),
    }


def sales_summary(store: Store, today: date) -> dict[str, object]:
    report = receivables(store, today)
    expenses = store.all_records("expense", filters={"status": "approved"})
    return merged_summary(
        store,
        {
            "outstanding_cents": report["total_outstanding_cents"],
            "approved_expenses_cents": sum(int(row["amount_cents"] or 0) for row in expenses),
        },
        customers="customer",
        orders="sales_order",
        invoices="invoice",
    )
