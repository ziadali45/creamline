"""Shared summary and report shapes in one home.

Every area summary reports some entities by lifecycle status.
The shape — ``<key>_by_status`` mapping every declared state to
its count, zeros included — is defined once here so summaries
cannot drift in naming or in omitting empty states.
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
    """Copy named fields from a record row into a report dict.

    Report rows across areas name the same record fields the
    same way; spelling ``"code": row["code"]`` per entry per
    report is copied shape, not information. The field list is
    the information, so it is what the call site states.
    """
    return {field: row[field] for field in fields}


def sorted_by(
    rows: list[dict[str, object]], field: str, *, reverse: bool = False
) -> list[dict[str, object]]:
    """Report rows ordered by one field's text value.

    Dates and codes sort correctly as ISO text; stating the field
    is the information, the lambda is copied shape.
    """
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
    """Records whose date field falls due in the window from today.

    Expiry reports across areas share the window: due today counts,
    due on the horizon day counts, a missing date is not due.
    ``include_overdue`` keeps already-expired rows (lots and inputs
    still on hand past expiry are the point of those reports);
    without it only the coming window is named. Input order is
    preserved; callers sort when their report promises an order.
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


def cohort_head(dated: list[Record], kept: list[Record]) -> dict[str, object]:
    """Head of a period cohort: kept count, abandoned, by status.

    Period analytics that exclude abandoned runs state the same
    three figures; the exclusion stays visible instead of the
    abandoned silently vanishing from the denominator.
    """
    return {
        "count": len(kept),
        "abandoned": len(dated) - len(kept),
        "by_status": dict(sorted(count_by(kept, "status").items())),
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

    Registers join a scan to its parent rows by grouping in memory;
    the defaultdict loop is copied shape, the field (and any status
    filter) is the information. A callable key carries derived
    groupings (an invoice's channel through its customer) so the
    loop still lives in one home. Missing keys read as absent, so
    callers use ``.get(key, [])`` exactly as with the loop.
    """
    groups: dict[str, list[Record]] = {}
    for row in rows:
        if where is None or where(row):
            key = field(row) if callable(field) else str(row[field])
            groups.setdefault(key, []).append(row)
    return groups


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
    instead of silently matching nothing; ISO dates make the
    period a prefix. Statuses in ``exclude_statuses`` (void,
    cancelled) never reach the report; ``only_statuses`` keeps
    just the named lifecycle states (recorded, verified).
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
    """Every record of an entity keyed by code, for in-memory joins.

    Reports join by scanning each entity once and grouping in
    memory; the code index is the join shape, stated once here
    instead of as a dict comprehension per report.
    """
    return {str(row["code"]): row for row in store.all_records(entity)}


def median_of(values: Iterable[int]) -> int | None:
    """Median of integer values; an even count floors the middle pair.

    Integer-only arithmetic throughout: the even-count median is
    ``(lower + upper) // 2``, never a float, so every report that
    states a median means the same thing by it. Empty is ``None``,
    stated rather than silently zero.
    """
    ordered = sorted(values)
    if not ordered:
        return None
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


def distribution(values: Iterable[int]) -> dict[str, object]:
    """Count/total/mean/median/min/max of integer values, one shape.

    The mean is floor-divided (``total // count``) and the median
    follows :func:`median_of`; ``total`` rides along so the exact
    mean is recoverable. An empty distribution states count and
    total zero with the rest ``None`` instead of inventing a centre.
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
    """Basis points, or None when the denominator does not exist.

    Reports state an absent denominator as ``None`` rather than a
    silent zero that reads as total failure; the choice lives here
    so reports cannot drift on it.
    """
    return ratio_bp(part, whole) if whole else None
