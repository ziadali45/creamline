"""Cohort cells for receivables recovery: period-end exposure."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of


def _cents(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _outstanding(row: Record) -> int:
    return _cents(row, "amount_cents") - _cents(row, "paid_cents")


def _bucket(days: int) -> str:
    if days <= 0:
        return "not_due"
    if days <= 30:
        return "overdue_1_30"
    if days <= 60:
        return "overdue_31_60"
    if days <= 90:
        return "overdue_61_90"
    return "overdue_over_90"


def cohort_cells(
    invoices: list[Record],
    payments: list[Record],
    notices: list[Record],
    promises: list[Record],
    end: date,
) -> dict[str, object]:
    """Period-end exposure of invoices issued in the period."""
    open_rows = [row for row in invoices if _outstanding(row) > 0 and row["status"] != "void"]
    buckets: dict[str, dict[str, int]] = {}
    overdue_days: list[int] = []
    for row in open_rows:
        due = date_of(row.get("due_on"))
        days = (end - due).days if due else 0
        overdue_days.append(max(days, 0))
        cell = buckets.setdefault(_bucket(days), {"invoices": 0, "outstanding_cents": 0})
        cell["invoices"] += 1
        cell["outstanding_cents"] += _outstanding(row)
    by_customer = grouped_by(open_rows, "customer")
    customer_outstanding = {
        customer: sum(_outstanding(row) for row in group) for customer, group in by_customer.items()
    }
    total_outstanding = sum(customer_outstanding.values())
    top_customer = max(customer_outstanding.items(), key=lambda item: item[1], default=None)
    noticed = {str(row["invoice"]) for row in notices}
    promised = {str(row["invoice"]) for row in promises if row["status"] == "promised"}
    paid_codes = {str(row["invoice"]) for row in payments}
    issued_total = sum(_cents(row, "amount_cents") for row in invoices)
    paid_total = sum(_cents(row, "amount_cents") for row in payments)
    return {
        "open_invoices": len(open_rows),
        "open_codes": sorted(str(row["code"]) for row in open_rows),
        "outstanding_cents": total_outstanding,
        "buckets": dict(sorted(buckets.items())),
        "overdue_days": distribution(overdue_days),
        "customers_with_balance": len(customer_outstanding),
        "customer_outstanding_cents": dict(sorted(customer_outstanding.items())),
        "top_customer": (
            {
                "customer": top_customer[0],
                "outstanding_cents": top_customer[1],
                "share_bp": ratio_bp_or_none(top_customer[1], total_outstanding),
            }
            if top_customer is not None
            else None
        ),
        "noticed_open_codes": sorted(
            str(row["code"]) for row in open_rows if str(row["code"]) in noticed
        ),
        "promised_open_codes": sorted(
            str(row["code"]) for row in open_rows if str(row["code"]) in promised
        ),
        "paid_after_notice_codes": sorted(noticed & paid_codes),
        "collection_rate_bp": ratio_bp_or_none(paid_total, issued_total),
        "dso_proxy_days": (total_outstanding * 30 // issued_total if issued_total else None),
    }
