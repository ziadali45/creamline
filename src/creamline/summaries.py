"""Shared summary and report shapes in one home, so area reports
cannot drift in naming, key order, or empty-state handling.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from typing import TypeVar

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.units import period_bounds, ratio_bp


def by_status(store: Store, **entities: str) -> dict[str, dict[str, int]]:
    """Status counts for named entities, keyed ``<key>_by_status``."""
    return {f"{key}_by_status": store.count_by_status(entity) for key, entity in entities.items()}


def merged_summary(store: Store, extra: dict[str, object], **entities: str) -> dict[str, object]:
    """Area summary: status counts merged with the area's figures."""
    return {**by_status(store, **entities), **extra}


_T = TypeVar("_T")


def pick(row: Mapping[str, _T], *fields: str) -> dict[str, _T]:
    """Copy named fields from a record row; the field list is the
    information, the per-entry spelling is copied shape.
    """
    return {field: row[field] for field in fields}


def sorted_by(
    rows: list[dict[str, object]], field: str, *, reverse: bool = False
) -> list[dict[str, object]]:
    """Report rows ordered by one field's text value (ISO sorts)."""
    return sorted(rows, key=lambda row: str(row[field]), reverse=reverse)


def ranked_by(rows: list[dict[str, object]], field: str) -> list[dict[str, object]]:
    """Report rows ranked by one integer field, largest first."""
    return sorted(rows, key=lambda row: -int(str(row[field])))


def due_within(
    rows: Iterable[Record],
    field: str,
    today: date,
    within_days: int,
    *,
    include_overdue: bool = False,
) -> list[Record]:
    """Records due in the window from today, horizon day included.

    A missing date is not due; ``include_overdue`` keeps expired
    rows (lots past expiry are the point of those reports). Input
    order is preserved; callers sort when they promise an order.
    """
    horizon = (today + timedelta(days=within_days)).isoformat()
    return [
        row
        for row in rows
        if row[field]
        and str(row[field]) <= horizon
        and (include_overdue or today.isoformat() <= str(row[field]))
    ]


def period_report(period: str, **figures: object) -> dict[str, object]:
    """A period report envelope: the period stated once, figures after.

    Every period report returns the same envelope shape; naming it
    here keeps ``"period": period`` from being restated per report
    and guarantees the key order consumers read.
    """
    return {"period": period, **figures}


def as_of_report(today: date, **figures: object) -> dict[str, object]:
    """A dated report envelope: as-of date first, figures after."""
    return {"as_of": today.isoformat(), **figures}


def count_by(
    rows: Iterable[Mapping[str, object]], field: str | Callable[[Mapping[str, object]], str]
) -> dict[str, int]:
    """Row counts keyed by a field's text value, or a derived key."""
    counts: dict[str, int] = {}
    for row in rows:
        key = field(row) if callable(field) else str(row[field])
        counts[key] = counts.get(key, 0) + 1
    return counts


def sorted_counts(
    rows: Iterable[Mapping[str, object]],
    field: str | Callable[[Mapping[str, object]], str],
    *,
    missing: str | None = None,
) -> dict[str, int]:
    """Counts keyed by field, in sorted key order, one home.

    Reports state count maps in sorted order so output cannot drift
    with scan order. ``missing`` names rows whose field is absent or
    empty -- an unstated owner is a bucket, not a crash or a silent
    drop; without it the field reads exactly as count_by reads it.
    """
    key_field: str | Callable[[Mapping[str, object]], str]
    if missing is not None and isinstance(field, str):
        name = field

        def key_field(row: Mapping[str, object]) -> str:
            return str(row.get(name) or missing)

    else:
        key_field = field
    return dict(sorted(count_by(rows, key_field).items()))


def cohort_head(dated: list[Record], kept: list[Record]) -> dict[str, object]:
    """Head of a period cohort: kept count, abandoned, by status.

    Period analytics that exclude abandoned runs state the same
    three figures; the exclusion stays visible instead of the
    abandoned silently vanishing from the denominator.
    """
    return {
        "count": len(kept),
        "abandoned": len(dated) - len(kept),
        "by_status": sorted_counts(kept, "status"),
    }


def codes_of(rows: Iterable[Record]) -> set[str]:
    """Codes of a record scan, for cohort membership joins."""
    return {str(row["code"]) for row in rows}


def codes_where(rows: Iterable[Record], keep: Callable[[Record], bool]) -> list[str]:
    """Sorted codes of rows a report names for a missing piece."""
    return sorted(str(row["code"]) for row in rows if keep(row))


def missing_codes(rows: Iterable[Record], present: Mapping[str, object]) -> list[str]:
    """Sorted codes of rows with no entry in a grouped join.

    Reports name the runs a join left behind -- never immersed,
    without cycles, without lots -- so absence is stated rather
    than read as a zero in the grouped figures.
    """
    return codes_where(rows, lambda row: str(row["code"]) not in present)


def sum_by(
    rows: Iterable[Mapping[str, object]],
    key_field: str | Callable[[Mapping[str, object]], str],
    value: str | Callable[[Mapping[str, object]], int],
) -> dict[str, int]:
    """Integer totals by field or derived key, summing a field/derivation.

    A missing value counts as zero; callable key/value carry the
    grouping (invoice channel via customer) and amount derivations.
    """
    totals: dict[str, int] = {}
    for row in rows:
        key = key_field(row) if callable(key_field) else str(row[key_field])
        amount = value(row) if callable(value) else int(str(row[value] or 0))
        totals[key] = totals.get(key, 0) + amount
    return totals


def line_value_cents(row: Mapping[str, object]) -> int:
    """Exact value of one priced line: units times unit price."""
    return int(str(row["units"] or 0)) * int(str(row["unit_price_cents"] or 0))


def line_totals(rows: Iterable[Record], parent_field: str) -> dict[str, int]:
    """Priced-line totals by parent code; replaces one query per parent."""
    return sum_by(rows, parent_field, line_value_cents)


def latest_by(rows: Iterable[Record], key_field: str, *stamp_fields: str) -> dict[str, Record]:
    """Latest record per key value, ordered by the stamp fields.

    Registers repeatedly reduce a scan to the newest record per
    logger, limit, or recipe; ISO date/time text sorts correctly,
    so the stamp is the field list and the reduction lives here.
    """
    latest: dict[str, Record] = {}
    for row in rows:
        key = str(row[key_field])
        stamp = tuple(str(row[field]) for field in stamp_fields)
        current = latest.get(key)
        if current is None or stamp > tuple(str(current[field]) for field in stamp_fields):
            latest[key] = row
    return latest


def grouped_by(
    rows: Iterable[Record],
    field: str | Callable[[Record], str],
    *,
    where: Callable[[Record], bool] | None = None,
) -> dict[str, list[Record]]:
    """Records grouped by one field's text value, order preserved.

    The defaultdict loop is copied shape; the field (or callable
    derived key, e.g. an invoice's channel) and any status filter
    are the information. Missing keys read as absent via ``.get``.
    """
    groups: dict[str, list[Record]] = {}
    for row in rows:
        if where is None or where(row):
            key = field(row) if callable(field) else str(row[field])
            groups.setdefault(key, []).append(row)
    return groups


def in_period(rows: Iterable[Record], field: str, period: str) -> list[Record]:
    """Rows from a held scan whose date field falls in the period.

    ISO dates make the YYYY-MM period a prefix; an absent or empty
    date is in no period. Order is preserved. This is the in-memory
    form; period_rows scans the store and validates the shape.
    """
    return [row for row in rows if str(row.get(field) or "").startswith(period)]


def period_rows(
    store: Store,
    entity: str,
    date_field: str,
    period: str,
    *,
    exclude_statuses: tuple[str, ...] = (),
    only_statuses: tuple[str, ...] = (),
) -> list[Record]:
    """Records of one entity dated inside a YYYY-MM period.

    Validates the period shape first, so a malformed period refuses
    instead of silently matching nothing. ``exclude_statuses``
    (void, cancelled) never reach the report; ``only_statuses``
    keeps just the named lifecycle states.
    """
    period_bounds(period)
    return [
        row
        for row in store.all_records(entity)
        if str(row[date_field]).startswith(period)
        and str(row["status"]) not in exclude_statuses
        and (not only_statuses or str(row["status"]) in only_statuses)
    ]


def records_by_code(store: Store, entity: str) -> dict[str, Record]:
    """Every record of an entity keyed by code, for in-memory joins."""
    return {str(row["code"]): row for row in store.all_records(entity)}


def median_of(values: Iterable[int]) -> int | None:
    """Median of integers; an even count floors the middle pair
    (``(lower + upper) // 2``, never a float). Empty is ``None``.
    """
    ordered = sorted(values)
    if not ordered:
        return None
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


def distribution(values: Iterable[int]) -> dict[str, object]:
    """Count/total/mean/median/min/max of integers, one shape.

    Mean is floor-divided, ``total`` rides along so the exact mean
    is recoverable, and empty states zeros with ``None`` centre.
    """
    ordered = sorted(values)
    total = sum(ordered)
    if not ordered:
        return {"count": 0, "total": 0, "mean": None, "median": None, "min": None, "max": None}
    return {
        "count": len(ordered),
        "total": total,
        "mean": total // len(ordered),
        "median": median_of(ordered),
        "min": ordered[0],
        "max": ordered[-1],
    }


def ratio_bp_or_none(part: int, whole: int) -> int | None:
    """Basis points, or None when the denominator does not exist:
    an absent denominator is stated, not read as total failure.
    """
    return ratio_bp(part, whole) if whole else None
