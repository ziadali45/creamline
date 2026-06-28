"""Receivables aging and customer statements.

Split from sales at the reporting seam: sales keeps order
fulfilment, invoicing, and payment balance rules; this module
only reads invoices and payments to age what is owed and to
state one customer's position. Open invoice states are owned
by domain_sales, where the invoice lifecycle rules live.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_sales import OPEN_INVOICE_STATES
from creamline.store_api import Store
from creamline.summaries import as_of_report, code_list, merged_summary, pick
from creamline.units import date_of


def _ageing_bucket(overdue_days: int) -> str:
    if overdue_days <= 0:
        return "current"
    if overdue_days <= 30:
        return "1_30_days"
    return "31_60_days" if overdue_days <= 60 else "over_60_days"


def _receivable_row(invoice: Record, today: date) -> dict[str, object] | None:
    outstanding = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
    if outstanding <= 0:
        return None
    overdue_days = (today - (date_of(invoice["due_on"]) or today)).days
    return {
        "invoice": invoice["code"],
        **pick(invoice, "customer", "due_on"),
        "outstanding_cents": outstanding,
        "overdue_days": max(0, overdue_days),
        "bucket": _ageing_bucket(overdue_days),
    }


def receivables(store: Store, today: date) -> dict[str, object]:
    open_invoices = [i for i in store.all_records("invoice") if i["status"] in OPEN_INVOICE_STATES]
    owed = (_receivable_row(invoice, today) for invoice in open_invoices)
    rows = sorted((row for row in owed if row is not None), key=lambda row: str(row["due_on"]))
    receivables_buckets = {
        name: sum(int(str(r["outstanding_cents"])) for r in rows if r["bucket"] == name)
        for name in ("current", "1_30_days", "31_60_days", "over_60_days")
    }
    ageing_figures: dict[str, object] = {
        "buckets_cents": receivables_buckets,
        "total_outstanding_cents": sum(receivables_buckets.values()),
        "invoices": rows,
    }
    return as_of_report(today, **ageing_figures)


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
                **pick(row, "code", "issued_on", "due_on", "amount_cents", "paid_cents"),
                "outstanding_cents": int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0),
                "status": row["status"],
            }
            for row in sorted(invoices, key=lambda row: str(row["issued_on"]))
        ],
        "payments_cents": sum(int(row["amount_cents"] or 0) for row in payments),
        "credits_issued_cents": sum(int(row["amount_cents"] or 0) for row in credits),
        "outstanding_cents": outstanding,
        "overdue_invoices": code_list(overdue),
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
