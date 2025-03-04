"""Receivables ageing rules: dunning ladder, promises, write-offs.

Chasing an invoice climbs one level at a time and never touches
a settled invoice. A promise is bounded by what is actually
outstanding. Write-offs are proposed against overdue debt and
approved by a second actor. A credit hold releases only when
the customer carries no overdue invoices. Ageing buckets are
struck from due dates at a stated date and sum exactly.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

OPEN_INVOICE_STATUSES = ("issued", "part_paid", "overdue")
BUCKET_FIELDS = (
    "current_cents",
    "days_1_30_cents",
    "days_31_60_cents",
    "days_61_90_cents",
    "over_90_cents",
)


def outstanding_cents(invoice: Record) -> int:
    """What an invoice still owes: amount less paid, floored at zero."""
    return max(0, int(str(invoice["amount_cents"] or 0)) - int(str(invoice["paid_cents"] or 0)))


def bucket_for(days_overdue: int) -> str:
    """Ageing bucket field for a days-past-due count."""
    if days_overdue <= 0:
        return "current_cents"
    if days_overdue <= 30:
        return "days_1_30_cents"
    if days_overdue <= 60:
        return "days_31_60_cents"
    if days_overdue <= 90:
        return "days_61_90_cents"
    return "over_90_cents"


def ageing_buckets(store: Store, as_of: date) -> tuple[dict[str, int], int, list[Record]]:
    """Bucket totals, open count, and open invoices at a date.

    One scan of invoices; invoices issued after the date are not
    receivables yet and stay out, so a backdated snapshot means
    what it says.
    """
    buckets = dict.fromkeys(BUCKET_FIELDS, 0)
    open_rows: list[Record] = []
    for invoice in store.all_records("invoice"):
        if invoice["status"] not in OPEN_INVOICE_STATUSES:
            continue
        issued = date_of(invoice["issued_on"])
        if issued is None or issued > as_of:
            continue
        owed = outstanding_cents(invoice)
        if owed == 0:
            continue
        due = date_of(invoice["due_on"]) or issued
        buckets[bucket_for((as_of - due).days)] += owed
        open_rows.append(invoice)
    return buckets, len(open_rows), open_rows


def build_ageing_snapshot(store: Store, as_of: date, actor: str) -> dict[str, object]:
    """Strike and record the ageing snapshot for a date."""
    buckets, open_count, _rows = ageing_buckets(store, as_of)
    base = f"ageing-{as_of.isoformat()}"
    code, suffix = base, 2
    while store.find("ageing_snapshot", code) is not None:
        code = f"{base}-{suffix}"
        suffix += 1
    record = store.create(
        "ageing_snapshot",
        code,
        {
            "as_of": as_of.isoformat(),
            **buckets,
            "total_cents": sum(buckets.values()),
            "open_invoices": open_count,
        },
        actor,
    )
    return {
        "snapshot": record["code"],
        "as_of": as_of.isoformat(),
        **buckets,
        "total_cents": sum(buckets.values()),
        "open_invoices": open_count,
    }


def _open_invoice(store: Store, values: Record, code: str) -> Record | None:
    invoice = store.find("invoice", str(values.get("invoice")))
    if invoice is not None and invoice["status"] not in OPEN_INVOICE_STATUSES:
        raise conflict(
            code,
            f"invoice {invoice['code']!r} is {invoice['status']}; "
            "only open invoices are chased, promised, or written off",
        )
    return invoice


def _dunning_validate(store: Store, values: Record, existing: Record | None) -> None:
    invoice = _open_invoice(store, values, "dunning_invoice_not_open")
    level = int(str(values.get("level") or 0))
    if level == 1 and int(str(values.get("fee_cents") or 0)):
        raise ValidationError(
            "dunning_fee_at_level_one",
            "the first notice is a reminder; fees ride on level two or later",
        )
    if existing is None:
        sent = [
            row
            for row in store.all_records(
                "dunning_notice", filters={"invoice": values.get("invoice")}
            )
            if row["status"] in ("sent", "acknowledged")
        ]
        expected = min(4, len(sent) + 1)
        if level != expected:
            raise conflict(
                "dunning_level_sequence",
                f"invoice {values.get('invoice')!r} has {len(sent)} live notice(s); "
                f"the next level is {expected}, not {level}",
            )
    if invoice is not None and level >= 2 and str(values.get("sent_on")) < str(invoice["due_on"]):
        raise ValidationError(
            "dunning_before_due",
            f"level {level} escalation on {values.get('sent_on')} predates "
            f"the due date {invoice['due_on']}",
        )


def _promise_validate(store: Store, values: Record, existing: Record | None) -> None:
    invoice = _open_invoice(store, values, "promise_invoice_not_open")
    if invoice is not None and int(str(values.get("amount_cents") or 0)) > outstanding_cents(
        invoice
    ):
        raise conflict(
            "promise_exceeds_outstanding",
            f"promised {values.get('amount_cents')}c exceeds outstanding "
            f"{outstanding_cents(invoice)}c on invoice {invoice['code']!r}",
        )
    if invoice is not None and str(values.get("promised_on")) < str(invoice["issued_on"]):
        raise ValidationError(
            "promise_before_issue",
            f"promise dated {values.get('promised_on')} predates invoice "
            f"issue {invoice['issued_on']}",
        )
    rival = first_rival(
        store,
        "payment_promise",
        {"invoice": values.get("invoice"), "status": "promised"},
        existing,
    )
    if rival is not None:
        raise conflict(
            "promise_already_live",
            f"invoice {values.get('invoice')!r} already carries live promise "
            f"{rival['code']!r} for {rival['promised_on']}",
        )


def _write_off_validate(store: Store, values: Record, existing: Record | None) -> None:
    invoice = _open_invoice(store, values, "write_off_invoice_not_open")
    if invoice is not None and invoice["status"] != "overdue":
        raise conflict(
            "write_off_not_overdue",
            f"invoice {invoice['code']!r} is {invoice['status']}; "
            "write-off is for debt that has actually gone overdue",
        )
    if invoice is not None and int(str(values.get("amount_cents") or 0)) > outstanding_cents(
        invoice
    ):
        raise conflict(
            "write_off_exceeds_outstanding",
            f"write-off {values.get('amount_cents')}c exceeds outstanding "
            f"{outstanding_cents(invoice)}c on invoice {invoice['code']!r}",
        )
    rival = first_rival(
        store,
        "bad_debt_write_off",
        {"invoice": values.get("invoice"), "status": "proposed"},
        existing,
    )
    if rival is not None:
        raise conflict(
            "write_off_already_proposed",
            f"invoice {values.get('invoice')!r} already has live proposal {rival['code']!r}",
        )


def _hold_validate(store: Store, values: Record, existing: Record | None) -> None:
    rival = first_rival(
        store,
        "credit_hold",
        {"customer": values.get("customer"), "status": "active"},
        existing,
    )
    if rival is not None:
        raise conflict(
            "credit_hold_already_active",
            f"customer {values.get('customer')!r} is already on hold {rival['code']!r} "
            f"since {rival['placed_on']}",
        )


def _hold_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "released":
        return
    overdue = [
        row
        for row in store.all_records("invoice", filters={"customer": record["customer"]})
        if row["status"] == "overdue" and outstanding_cents(row) > 0
    ]
    if overdue:
        owed = sum(outstanding_cents(row) for row in overdue)
        raise conflict(
            "credit_hold_release_overdue",
            f"customer {record['customer']!r} still carries {len(overdue)} "
            f"overdue invoice(s) totalling {owed}c; settle or write off "
            "before releasing the hold",
        )


def _snapshot_validate(store: Store, values: Record, existing: Record | None) -> None:
    bucket_total = sum(int(str(values.get(field) or 0)) for field in BUCKET_FIELDS)
    if bucket_total != int(str(values.get("total_cents") or 0)):
        raise ValidationError(
            "ageing_buckets_do_not_sum",
            f"buckets sum to {bucket_total}c, not the stated total {values.get('total_cents')}c",
        )
    rival = first_rival(
        store,
        "ageing_snapshot",
        {"as_of": values.get("as_of"), "status": "recorded"},
        existing,
    )
    if rival is not None:
        raise conflict(
            "ageing_snapshot_exists",
            f"ageing for {values.get('as_of')} already stands as {rival['code']!r}; "
            "void it before striking a replacement",
        )


register("dunning_notice", validate=_dunning_validate)
register("payment_promise", validate=_promise_validate)
register("bad_debt_write_off", validate=_write_off_validate)
register("credit_hold", validate=_hold_validate, before_transition=_hold_before_transition)
register("ageing_snapshot", validate=_snapshot_validate)
