"""Collection analytics: ageing migration and dunning effectiveness.

No per-invoice history is stored and ``ageing_snapshot`` keeps
only aggregate bucket cents, so both reports derive allocation
from dated rows. Outstanding as of a date is the gross amount
(current ``amount_cents`` plus currently issued credit notes,
since issuing reduced the invoice) less issued notes dated on
or before the date and recorded payments paid on or before it;
the ``paid_cents`` cache is current-only and unused here. Void
invoices, payments, and notes are excluded entirely: no void
date exists, so a voided row's live window is unknowable.
Settlement is the first date cumulative recorded payments plus
issued credits reach the gross amount. Promise lateness proxies
fulfilment by invoice settlement (``payment_promise`` stores no
kept date); kept promises on unsettled invoices count apart.
Instalment fulfilment allocates recorded invoice payments in
date order, skipping the pre-plan balance (current amount less
plan total) and filling instalments in sequence, because
``plan_instalment`` stores no paid date; waived instalments
need no allocation. Write-off recovery counts recorded payments
after ``proposed_on`` (no approval date is stored), capped at
the write-off amount; credit holds store no released date, so
releases are stated for holds placed in the period.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_finance_ageing import BUCKET_FIELDS, bucket_for
from creamline.store_api import Store
from creamline.summaries import grouped_by, period_report, ratio_bp_or_none
from creamline.units import date_of, period_bounds

BUCKETS = tuple(field.removesuffix("_cents") for field in BUCKET_FIELDS)
_Ledger = tuple[list[Record], dict[str, list[Record]], dict[str, list[Record]]]


def _cents(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))


def tally_buckets(pairs: Iterable[tuple[str, int]]) -> dict[str, int]:
    """Zero-filled ageing bucket totals from (bucket field, cents) pairs."""
    totals = dict.fromkeys(BUCKET_FIELDS, 0)
    for field, cents in pairs:
        totals[field] += cents
    return totals


def _ledger(store: Store) -> _Ledger:
    """Invoices plus recorded payments and issued credits by invoice."""
    payments = grouped_by(
        store.all_records("payment"), "invoice", where=lambda row: row["status"] == "recorded"
    )
    credits = grouped_by(
        store.all_records("credit_note"), "invoice", where=lambda row: row["status"] == "issued"
    )
    for rows in payments.values():
        rows.sort(key=lambda row: str(row["paid_on"]))
    for rows in credits.values():
        rows.sort(key=lambda row: str(row["issued_on"]))
    return store.all_records("invoice"), payments, credits


def _gross(invoice: Record, credits: list[Record]) -> int:
    return _cents(invoice, "amount_cents") + sum(_cents(row, "amount_cents") for row in credits)


def _settled_on(invoice: Record, payments: list[Record], credits: list[Record]) -> date | None:
    events = sorted(
        [(_day(row, "paid_on"), _cents(row, "amount_cents")) for row in payments]
        + [(_day(row, "issued_on"), _cents(row, "amount_cents")) for row in credits],
        key=lambda event: event[0] or date.min,
    )
    covered = 0
    for when, cents in events:
        covered += cents
        if when is not None and covered >= _gross(invoice, credits):
            return when
    return None


def _state_as_of(
    invoice: Record, payments: list[Record], credits: list[Record], as_of: date
) -> tuple[str, int] | None:
    """(bucket label or settled, outstanding cents) at a date, if live."""
    issued = _day(invoice, "issued_on")
    if invoice["status"] == "void" or issued is None or issued > as_of:
        return None
    owed = _gross(invoice, credits)
    owed -= sum(
        _cents(row, "amount_cents")
        for row in credits
        if (_day(row, "issued_on") or date.max) <= as_of
    )
    owed -= sum(
        _cents(row, "amount_cents")
        for row in payments
        if (_day(row, "paid_on") or date.max) <= as_of
    )
    if owed <= 0:
        return "settled", 0
    due = _day(invoice, "due_on") or issued
    return bucket_for((as_of - due).days).removesuffix("_cents"), owed


def _window_cents(rows: list[Record], field: str, start: date, end: date) -> tuple[int, int]:
    inside = [row for row in rows if start <= (_day(row, field) or date.min) <= end]
    return len(inside), sum(_cents(row, "amount_cents") for row in inside)


def ageing_migration_report(store: Store, period: str) -> dict[str, object]:
    """Bucket migration from the day before the period to its end.

    Matrix cells carry invoice counts with from-date and to-date
    cents; roll and cure rates are from-cents weighted per
    opening bucket (worse bucket versus better bucket or
    settled), stated in basis points.
    """
    start, end = period_bounds(period)
    opening = start - timedelta(days=1)
    invoices, payments, credits = _ledger(store)
    labels = (*BUCKETS, "new", "settled")
    matrix: dict[str, dict[str, dict[str, int]]] = {label: {} for label in labels}
    opening_totals = dict.fromkeys(BUCKETS, 0)
    closing_totals = dict.fromkeys(BUCKETS, 0)
    new_overdue = [0, 0]
    for invoice in invoices:
        code = str(invoice["code"])
        before = _state_as_of(invoice, payments.get(code, []), credits.get(code, []), opening)
        after = _state_as_of(invoice, payments.get(code, []), credits.get(code, []), end)
        if after is None:
            continue
        from_label, from_cents = before if before is not None else ("new", 0)
        to_label, to_cents = after
        cell = matrix[from_label].setdefault(
            to_label, {"invoices": 0, "from_cents": 0, "to_cents": 0}
        )
        cell["invoices"] += 1
        cell["from_cents"] += from_cents
        cell["to_cents"] += to_cents
        if from_label in opening_totals:
            opening_totals[from_label] += from_cents
        if to_label in closing_totals:
            closing_totals[to_label] += to_cents
        if to_label in BUCKETS[1:] and from_label in ("new", "current", "settled"):
            new_overdue[0] += 1
            new_overdue[1] += to_cents
    roll_rates = []
    for index, label in enumerate(BUCKETS):
        cells = matrix[label]
        worse = sum(cell["from_cents"] for to, cell in cells.items() if to in BUCKETS[index + 1 :])
        cured = sum(
            cell["from_cents"]
            for to, cell in cells.items()
            if to == "settled" or to in BUCKETS[:index]
        )
        stayed = cells.get(label, {}).get("from_cents", 0)
        whole = opening_totals[label]
        roll_rates.append(
            {
                "bucket": label,
                "opening_cents": whole,
                "roll_bp": ratio_bp_or_none(worse, whole),
                "cure_bp": ratio_bp_or_none(cured, whole),
                "stayed_bp": ratio_bp_or_none(stayed, whole),
            }
        )
    paid_count, collected = _window_cents(
        [row for rows in payments.values() for row in rows], "paid_on", start, end
    )
    credit_count, credited = _window_cents(
        [row for rows in credits.values() for row in rows], "issued_on", start, end
    )
    return period_report(
        period,
        from_date=opening.isoformat(),
        to_date=end.isoformat(),
        basis="derived allocation; snapshot entities hold aggregates only",
        opening_buckets_cents=opening_totals,
        closing_buckets_cents=closing_totals,
        opening_total_cents=sum(opening_totals.values()),
        closing_total_cents=sum(closing_totals.values()),
        matrix=matrix,
        roll_rates=roll_rates,
        new_overdue_invoices=new_overdue[0],
        new_overdue_cents=new_overdue[1],
        collected_payments=paid_count,
        collected_cents=collected,
        credits_issued=credit_count,
        credits_issued_cents=credited,
    )
