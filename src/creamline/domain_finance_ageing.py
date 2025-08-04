"""Receivables ageing rules: dunning ladder, promises, write-offs.

Chasing an invoice climbs one level at a time and never touches
a settled invoice. A promise is bounded by what is actually
outstanding. Write-offs are proposed against overdue debt and
approved by a second actor. A credit hold releases only when
the customer carries no overdue invoices. Ageing buckets are
struck from due dates at a stated date and sum exactly.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import grouped_by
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
    limits = zip((0, 30, 60, 90), BUCKET_FIELDS[:4], strict=True)
    return next((field for limit, field in limits if days_overdue <= limit), BUCKET_FIELDS[-1])


def tally_buckets(pairs: Iterable[tuple[str, int]]) -> dict[str, int]:
    """Zero-filled bucket totals from (bucket field, cents) pairs."""
    totals = dict.fromkeys(BUCKET_FIELDS, 0)
    for field, cents in pairs:
        totals[field] += cents
    return totals


def _ageing_entry(invoice: Record, as_of: date) -> tuple[str, int] | None:
    """(bucket field, owed cents) for an open invoice at a date, else None."""
    if invoice["status"] not in OPEN_INVOICE_STATUSES:
        return None
    issued = date_of(invoice["issued_on"])
    owed = outstanding_cents(invoice)
    if issued is None or issued > as_of or owed == 0:
        return None
    due = date_of(invoice["due_on"]) or issued
    return bucket_for((as_of - due).days), owed


def ageing_buckets(store: Store, as_of: date) -> tuple[dict[str, int], int, list[Record]]:
    """Bucket totals, open count, and open invoices at a date.

    One scan of invoices; invoices issued after the date are not
    receivables yet and stay out, so a backdated snapshot means
    what it says.
    """
    entries = [
        (invoice, entry)
        for invoice in store.all_records("invoice")
        if (entry := _ageing_entry(invoice, as_of)) is not None
    ]
    open_rows = [invoice for invoice, _ in entries]
    return tally_buckets(entry for _, entry in entries), len(open_rows), open_rows


def _amount(row: Record) -> int:
    return int(str(row["amount_cents"] or 0))


def _live_by_invoice(store: Store, entity: str, status: str) -> dict[str, list[Record]]:
    return grouped_by(store.all_records(entity), "invoice", where=lambda r: r["status"] == status)


def invoice_allocations(
    store: Store,
) -> tuple[list[Record], dict[str, list[Record]], dict[str, list[Record]]]:
    """Invoices with recorded payments and issued credits by invoice.

    The historical allocation source: snapshots keep only
    aggregate bucket cents, so as-of balances derive from these
    dated rows. Void payments and notes stay out; no void date
    exists to bound their live window.
    """
    payments = _live_by_invoice(store, "payment", "recorded")
    credits = _live_by_invoice(store, "credit_note", "issued")
    for rows in payments.values():
        rows.sort(key=lambda row: str(row["paid_on"]))
    for rows in credits.values():
        rows.sort(key=lambda row: str(row["issued_on"]))
    return store.all_records("invoice"), payments, credits


def gross_cents(invoice: Record, credits: list[Record]) -> int:
    """Invoice amount before issued credits reduced it."""
    return _amount(invoice) + sum(_amount(row) for row in credits)


def _sum_until(rows: list[Record], field: str, as_of: date) -> int:
    return sum(_amount(row) for row in rows if (date_of(row[field]) or date.max) <= as_of)


def outstanding_as_of(
    invoice: Record, payments: list[Record], credits: list[Record], as_of: date
) -> tuple[str, int] | None:
    """(bucket label or settled, derived outstanding) at a date.

    Gross less issued credits and recorded payments dated on or
    before the date; the current ``paid_cents`` cache is not a
    history and stays unused. ``None`` when not yet issued or
    void (void dates are not stored).
    """
    issued = date_of(invoice["issued_on"])
    if invoice["status"] == "void" or issued is None or issued > as_of:
        return None
    owed = gross_cents(invoice, credits)
    owed -= _sum_until(credits, "issued_on", as_of) + _sum_until(payments, "paid_on", as_of)
    if owed <= 0:
        return "settled", 0
    due = date_of(invoice["due_on"]) or issued
    return bucket_for((as_of - due).days).removesuffix("_cents"), owed


def settlement_date(invoice: Record, payments: list[Record], credits: list[Record]) -> date | None:
    """First date payments plus issued credits cover the gross amount."""
    events = sorted(
        [(date_of(row["paid_on"]), _amount(row)) for row in payments]
        + [(date_of(row["issued_on"]), _amount(row)) for row in credits],
        key=lambda event: event[0] or date.min,
    )
    covered = 0
    for when, cents in events:
        covered += cents
        if when is not None and covered >= gross_cents(invoice, credits):
            return when
    return None


def settlement_dates(
    invoices: list[Record], payments: dict[str, list[Record]], credits: dict[str, list[Record]]
) -> dict[str, date | None]:
    """Settlement date per invoice code, from grouped allocation rows."""
    return {
        str(row["code"]): settlement_date(
            row, payments.get(str(row["code"]), []), credits.get(str(row["code"]), [])
        )
        for row in invoices
    }


def build_ageing_snapshot(store: Store, as_of: date, actor: str) -> dict[str, object]:
    """Strike and record the ageing snapshot for a date."""
    buckets, open_count, _rows = ageing_buckets(store, as_of)
    base = f"ageing-{as_of.isoformat()}"
    code, suffix = base, 2
    while store.find("ageing_snapshot", code) is not None:
        code = f"{base}-{suffix}"
        suffix += 1
    total = sum(buckets.values())
    values: dict[str, str | int] = {"as_of": as_of.isoformat(), **buckets, "total_cents": total}
    record = store.create("ageing_snapshot", code, {**values, "open_invoices": open_count}, actor)
    return {"snapshot": record["code"], **values, "open_invoices": open_count}


def _open_invoice(store: Store, values: Record, code: str) -> Record | None:
    invoice = store.find("invoice", str(values.get("invoice")))
    if invoice is not None and invoice["status"] not in OPEN_INVOICE_STATUSES:
        raise conflict(code, f"invoice {invoice['code']!r} is {invoice['status']}; not open")
    return invoice


def _dunning_validate(store: Store, values: Record, existing: Record | None) -> None:
    invoice = _open_invoice(store, values, "dunning_invoice_not_open")
    level = int(str(values.get("level") or 0))
    if level == 1 and int(str(values.get("fee_cents") or 0)):
        raise ValidationError("dunning_fee_at_level_one", "fees ride on level two or later")
    if existing is None:
        notices = store.all_records("dunning_notice", filters={"invoice": values.get("invoice")})
        sent = [row for row in notices if row["status"] in ("sent", "acknowledged")]
        expected = min(4, len(sent) + 1)
        if level != expected:
            message = f"{len(sent)} live notice(s); next level is {expected}, not {level}"
            raise conflict("dunning_level_sequence", message)
    if invoice is not None and level >= 2 and str(values.get("sent_on")) < str(invoice["due_on"]):
        message = f"level {level} on {values.get('sent_on')} predates due {invoice['due_on']}"
        raise ValidationError("dunning_before_due", message)


def _promise_validate(store: Store, values: Record, existing: Record | None) -> None:
    invoice = _open_invoice(store, values, "promise_invoice_not_open")
    promised = int(str(values.get("amount_cents") or 0))
    if invoice is not None and promised > outstanding_cents(invoice):
        message = f"promised {promised}c exceeds outstanding {outstanding_cents(invoice)}c"
        raise conflict("promise_exceeds_outstanding", message)
    if invoice is not None and str(values.get("promised_on")) < str(invoice["issued_on"]):
        message = f"promise {values.get('promised_on')} predates issue {invoice['issued_on']}"
        raise ValidationError("promise_before_issue", message)
    require_unique(
        store,
        "payment_promise",
        {"invoice": values.get("invoice"), "status": "promised"},
        existing,
        "promise_already_live",
        f"a live promise for invoice {values.get('invoice')!r}",
    )


def _write_off_validate(store: Store, values: Record, existing: Record | None) -> None:
    invoice = _open_invoice(store, values, "write_off_invoice_not_open")
    if invoice is not None and invoice["status"] != "overdue":
        raise conflict("write_off_not_overdue", f"invoice is {invoice['status']}; not overdue")
    amount = int(str(values.get("amount_cents") or 0))
    if invoice is not None and amount > outstanding_cents(invoice):
        message = f"write-off {amount}c exceeds outstanding {outstanding_cents(invoice)}c"
        raise conflict("write_off_exceeds_outstanding", message)
    require_unique(
        store,
        "bad_debt_write_off",
        {"invoice": values.get("invoice"), "status": "proposed"},
        existing,
        "write_off_already_proposed",
        f"a live write-off proposal for invoice {values.get('invoice')!r}",
    )


def _hold_validate(store: Store, values: Record, existing: Record | None) -> None:
    require_unique(
        store,
        "credit_hold",
        {"customer": values.get("customer"), "status": "active"},
        existing,
        "credit_hold_already_active",
        f"an active credit hold for customer {values.get('customer')!r}",
    )


def _hold_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "released":
        return
    invoices = store.all_records("invoice", filters={"customer": record["customer"]})
    overdue = [row for row in invoices if row["status"] == "overdue" and outstanding_cents(row)]
    if overdue:
        owed = sum(outstanding_cents(row) for row in overdue)
        message = f"{len(overdue)} overdue invoice(s) totalling {owed}c block release"
        raise conflict("credit_hold_release_overdue", message)


def _snapshot_validate(store: Store, values: Record, existing: Record | None) -> None:
    bucket_total = sum(int(str(values.get(field) or 0)) for field in BUCKET_FIELDS)
    if bucket_total != int(str(values.get("total_cents") or 0)):
        message = f"buckets sum to {bucket_total}c, not total {values.get('total_cents')}c"
        raise ValidationError("ageing_buckets_do_not_sum", message)
    require_unique(
        store,
        "ageing_snapshot",
        {"as_of": values.get("as_of"), "status": "recorded"},
        existing,
        "ageing_snapshot_exists",
        f"ageing for {values.get('as_of')} (void it before striking a replacement)",
    )


register("dunning_notice", validate=_dunning_validate)
register("payment_promise", validate=_promise_validate)
register("bad_debt_write_off", validate=_write_off_validate)
register("credit_hold", validate=_hold_validate, before_transition=_hold_before_transition)
register("ageing_snapshot", validate=_snapshot_validate)
