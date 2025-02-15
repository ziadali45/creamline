"""Shared summary and report shapes in one home.

Every area summary reports some entities by lifecycle status.
The shape — ``<key>_by_status`` mapping every declared state to
its count, zeros included — is defined once here so summaries
cannot drift in naming or in omitting empty states.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import TypeVar

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.units import period_bounds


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


def count_by(rows: Iterable[Mapping[str, object]], field: str) -> dict[str, int]:
    """Row counts keyed by one field's text value.

    Reports repeatedly tally rows by status, channel, type, or
    severity; the tally loop is copied shape, the field is the
    information.
    """
    counts: dict[str, int] = {}
    for row in rows:
        key = str(row[field])
        counts[key] = counts.get(key, 0) + 1
    return counts


def sum_by(rows: list[Mapping[str, object]], key_field: str, value_field: str) -> dict[str, int]:
    """Integer totals keyed by one field, summing another.

    Money and quantity fields are integers throughout, so totals
    stay exact; a missing value counts as zero, matching the
    ``or 0`` every report loop spelled out.
    """
    totals: dict[str, int] = {}
    for row in rows:
        key = str(row[key_field])
        totals[key] = totals.get(key, 0) + int(str(row[value_field] or 0))
    return totals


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
