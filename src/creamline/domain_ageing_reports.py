"""Ageing reports: buckets by customer, collections activity, holds.

Ageing is computed from due dates at the stated date — the same
arithmetic the snapshot builder records — grouped by customer
from one invoice scan. Collections reporting counts the dunning
ladder, promise outcomes, and write-off pipeline for a period.
The holds register names why each customer is stopped and what
they still owe overdue.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from creamline.declarations import Record
from creamline.domain_finance_ageing import (
    BUCKET_FIELDS,
    ageing_buckets,
    bucket_for,
    outstanding_cents,
)
from creamline.store_api import Store
from creamline.summaries import as_of_report, count_by, period_report, period_rows, records_by_code
from creamline.units import date_of, ratio_bp


def ageing_report(store: Store, today: date) -> dict[str, object]:
    """Receivables buckets overall and per customer at a date."""
    buckets, open_count, open_rows = ageing_buckets(store, today)
    customers = records_by_code(store, "customer")
    per_customer: dict[str, dict[str, int]] = {}
    for invoice in open_rows:
        code = str(invoice["customer"])
        row = per_customer.setdefault(code, dict.fromkeys(BUCKET_FIELDS, 0))
        due = date_of(invoice["due_on"]) or today
        row[bucket_for((today - due).days)] += outstanding_cents(invoice)
    customer_rows = [
        {
            "customer": code,
            "name": customers.get(code, {}).get("name"),
            **totals,
            "total_cents": sum(totals.values()),
            "overdue_cents": sum(totals.values()) - totals["current_cents"],
        }
        for code, totals in per_customer.items()
    ]
    customer_rows.sort(key=lambda row: -int(str(row["overdue_cents"])))
    total = sum(buckets.values())
    overdue = total - buckets["current_cents"]
    return as_of_report(
        today,
        **buckets,
        total_cents=total,
        overdue_cents=overdue,
        overdue_bp=ratio_bp(overdue, total) if total else 0,
        open_invoices=open_count,
        customers_with_balance=len(customer_rows),
        by_customer=customer_rows,
    )


def collections_report(store: Store, period: str) -> dict[str, object]:
    """Dunning, promises, and write-offs moved in a period."""
    notices = period_rows(store, "dunning_notice", "sent_on", period)
    promises = period_rows(store, "payment_promise", "promised_on", period)
    write_offs = period_rows(store, "bad_debt_write_off", "proposed_on", period)
    live_promises = [
        row for row in store.all_records("payment_promise") if row["status"] == "promised"
    ]
    kept = [row for row in promises if row["status"] == "kept"]
    broken = [row for row in promises if row["status"] == "broken"]
    decided = len(kept) + len(broken)
    return period_report(
        period,
        notices_sent=len(notices),
        notices_by_level=count_by(notices, "level"),
        notices_by_channel=count_by(notices, "channel"),
        fees_charged_cents=sum(int(str(row["fee_cents"] or 0)) for row in notices),
        promises_made=len(promises),
        promises_kept=len(kept),
        promises_broken=len(broken),
        promise_kept_bp=ratio_bp(len(kept), decided) if decided else 0,
        live_promises=len(live_promises),
        live_promised_cents=sum(int(str(row["amount_cents"] or 0)) for row in live_promises),
        write_offs_proposed=len(write_offs),
        write_offs_by_status=count_by(write_offs, "status"),
        write_offs_by_reason=count_by(write_offs, "reason"),
        proposed_write_off_cents=sum(int(str(row["amount_cents"] or 0)) for row in write_offs),
        approved_write_off_cents=sum(
            int(str(row["amount_cents"] or 0))
            for row in write_offs
            if row["status"] in ("approved", "recovered")
        ),
    )


def credit_holds_report(store: Store, today: date) -> dict[str, object]:
    """Active holds with the overdue balance blocking release."""
    holds = [row for row in store.all_records("credit_hold") if row["status"] == "active"]
    overdue_by_customer: dict[str, list[Record]] = defaultdict(list)
    for invoice in store.all_records("invoice"):
        if invoice["status"] == "overdue" and outstanding_cents(invoice) > 0:
            overdue_by_customer[str(invoice["customer"])].append(invoice)
    rows: list[dict[str, object]] = []
    for hold in sorted(holds, key=lambda row: str(row["placed_on"])):
        overdue = overdue_by_customer.get(str(hold["customer"]), [])
        placed = date_of(hold["placed_on"]) or today
        rows.append(
            {
                "hold": hold["code"],
                "customer": hold["customer"],
                "reason": hold["reason"],
                "placed_on": hold["placed_on"],
                "days_on_hold": (today - placed).days,
                "overdue_invoices": len(overdue),
                "overdue_cents": sum(outstanding_cents(row) for row in overdue),
                "releasable": not overdue,
            }
        )
    return as_of_report(
        today,
        active_holds=len(rows),
        releasable_holds=sum(1 for row in rows if row["releasable"]),
        holds=rows,
    )


def snapshot_history(store: Store, period: str) -> dict[str, object]:
    """Ageing snapshots struck in a period, oldest first."""
    rows = period_rows(store, "ageing_snapshot", "as_of", period, only_statuses=("recorded",))
    snapshots = [
        {
            "snapshot": row["code"],
            "as_of": row["as_of"],
            **{field: int(str(row[field] or 0)) for field in BUCKET_FIELDS},
            "total_cents": int(str(row["total_cents"] or 0)),
            "open_invoices": int(str(row["open_invoices"] or 0)),
            "overdue_bp": ratio_bp(
                int(str(row["total_cents"] or 0)) - int(str(row["current_cents"] or 0)),
                int(str(row["total_cents"] or 0)),
            )
            if int(str(row["total_cents"] or 0))
            else 0,
        }
        for row in sorted(rows, key=lambda row: str(row["as_of"]))
    ]
    movement = (
        int(str(snapshots[-1]["total_cents"])) - int(str(snapshots[0]["total_cents"]))
        if len(snapshots) >= 2
        else 0
    )
    return period_report(
        period, snapshots=snapshots, snapshot_count=len(snapshots), total_movement_cents=movement
    )
