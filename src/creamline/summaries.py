"""Shared summary and report shapes, one home so reports cannot drift."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sized
from datetime import date, timedelta
from typing import TypeVar

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.units import date_of, period_bounds, ratio_bp, required_int_field


def by_status(store: Store, **entities: str) -> dict[str, dict[str, int]]:
    """Status counts for named entities, keyed ``<key>_by_status``."""
    return {f"{key}_by_status": store.count_by_status(entity) for key, entity in entities.items()}


def merged_summary(store: Store, extra: dict[str, object], **entities: str) -> dict[str, object]:
    """Area summary: status counts merged with the area's figures."""
    return {**by_status(store, **entities), **extra}


_T = TypeVar("_T")
_Row = TypeVar("_Row", bound=Mapping[str, object])


def pick(row: Mapping[str, _T], *fields: str) -> dict[str, _T]:
    """Copy named fields from a record row; the list is the information."""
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
    """Records due from today, horizon included; missing is not due."""
    horizon = (today + timedelta(days=within_days)).isoformat()
    dated = [row for row in rows if row[field] and str(row[field]) <= horizon]
    return [r for r in dated if include_overdue or today.isoformat() <= str(r[field])]


def aged_codes(
    rows: Iterable[Record], field: str, end: date, label: str = "age_days"
) -> list[dict[str, object]]:
    """Codes aged whole days at ``end``, oldest first; undated apart."""
    aged = [
        {"code": str(row["code"]), label: (end - day).days}
        for row in rows
        if (day := date_of(str(row.get(field))[:10]) if row.get(field) else None)
    ]
    return ranked_by(aged, label)


def period_report(period: str, **figures: object) -> dict[str, object]:
    """Period report envelope: period first, figures after, one shape."""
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
    """Counts in sorted key order; ``missing`` buckets absent values."""
    if missing is not None and isinstance(field, str):
        name = field

        def key_field(row: Mapping[str, object]) -> str:
            return str(row.get(name) or missing)

        field = key_field
    return dict(sorted(count_by(rows, field).items()))


def cohort_head(dated: list[Record], kept: list[Record]) -> dict[str, object]:
    """Cohort head: kept, abandoned beside (never silently dropped), status."""
    head = {"count": len(kept), "abandoned": len(dated) - len(kept)}
    return {**head, "by_status": sorted_counts(kept, "status")}


def codes_of(rows: Iterable[Record]) -> set[str]:
    """Codes of a record scan, for cohort membership joins."""
    return {str(row["code"]) for row in rows}


def sorted_codes(rows: Iterable[_Row], keep: Callable[[_Row], bool] | None = None) -> list[str]:
    """Sorted codes of rows, optionally only those a predicate keeps."""
    return sorted(str(row["code"]) for row in rows if keep is None or keep(row))


def codes_where(rows: Iterable[Record], keep: Callable[[Record], bool]) -> list[str]:
    """Sorted codes of rows a report names for a missing piece."""
    return sorted_codes(rows, keep)


def missing_codes(rows: Iterable[Record], present: Mapping[str, object]) -> list[str]:
    """Sorted codes of rows a grouped join left behind, named not zeroed."""
    return codes_where(rows, lambda row: str(row["code"]) not in present)


def sum_by(
    rows: Iterable[Mapping[str, object]],
    key_field: str | Callable[[Mapping[str, object]], str],
    value: str | Callable[[Mapping[str, object]], int],
) -> dict[str, int]:
    """Integer totals by field or derived key; missing value is zero."""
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
    """Latest record per key value, ordered by the stamp fields."""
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
    """Records grouped by field text value, order preserved."""
    groups: dict[str, list[Record]] = {}
    for row in rows:
        if where is None or where(row):
            key = field(row) if callable(field) else str(row[field])
            groups.setdefault(key, []).append(row)
    return groups


def in_period(rows: Iterable[Record], field: str, period: str) -> list[Record]:
    """Rows from a held scan dated in the period (ISO prefix match)."""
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
    """Records dated inside a YYYY-MM period; malformed period refuses."""
    period_bounds(period)
    dated = [r for r in store.all_records(entity) if str(r[date_field]).startswith(period)]
    return [
        r
        for r in dated
        if str(r["status"]) not in exclude_statuses
        and (not only_statuses or str(r["status"]) in only_statuses)
    ]


def records_by_code(store: Store, entity: str) -> dict[str, Record]:
    """Every record of an entity keyed by code, for in-memory joins."""
    return {str(row["code"]): row for row in store.all_records(entity)}


def median_of(values: Iterable[int]) -> int | None:
    """Median of integers, even count floored; empty is ``None``."""
    ordered = sorted(values)
    if not ordered:
        return None
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) // 2


def distribution(values: Iterable[int]) -> dict[str, object]:
    """Count/total/mean/median/min/max of integers; mean floored."""
    ordered = sorted(values)
    total = sum(ordered)
    if not ordered:
        return {"count": 0, "total": 0, "mean": None, "median": None, "min": None, "max": None}
    centre = {"mean": total // len(ordered), "median": median_of(ordered)}
    return {"count": len(ordered), "total": total, **centre, "min": ordered[0], "max": ordered[-1]}


def ratio_bp_or_none(part: int, whole: int) -> int | None:
    """Basis points, or None when the denominator does not exist."""
    return ratio_bp(part, whole) if whole else None


def total_of(rows: Iterable[Mapping[str, object]], field: str) -> int:
    """Sum of one integer field; key present, ``None`` zero, text parsed."""
    return sum(required_int_field(row, field) for row in rows)


def cells_of(
    groups: dict[str, list[Record]], cell: Callable[[list[Record]], dict[str, object]]
) -> dict[str, dict[str, object]]:
    """Per-group report cells in sorted group order, one home."""
    return {name: cell(groups[name]) for name in sorted(groups)}


def top_of(counts: dict[str, int], whole: int, unit: str) -> dict[str, object] | None:
    """Largest entry of a totals map with its share; ties break on name."""
    if not counts:
        return None
    name, value = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0]
    return {"name": name, unit: value, "share_bp": ratio_bp_or_none(value, whole)}


def count_where(rows: Iterable[Mapping[str, object]], field: str, value: object) -> int:
    """Rows whose field equals ``value`` (or is in it, for a tuple)."""
    if isinstance(value, tuple):
        return sum(1 for row in rows if row[field] in value)
    return sum(1 for row in rows if row[field] == value)


def distinct_of(rows: Iterable[Mapping[str, object]], field: str) -> int:
    """Distinct text values of one field across rows."""
    return len({str(row[field]) for row in rows})


def ordered_by(rows: Iterable[_Row], field: str) -> list[_Row]:
    """Rows ordered by one field's text value, code breaking ties."""
    return sorted(rows, key=lambda row: (str(row[field]), str(row["code"])))


def share_of(part: Sized, whole: Sized) -> int | None:
    """Share of one sized cohort in another, bp; empty whole is None."""
    return ratio_bp_or_none(len(part), len(whole))


def code_list(rows: Iterable[Mapping[str, object]]) -> list[str]:
    """Codes of rows in scan order, for named lists reports state."""
    return [str(row["code"]) for row in rows]


def repeat_names(counts: Mapping[str, int], minimum: int = 2) -> list[str]:
    """Names counted at least ``minimum`` times, sorted."""
    return sorted(name for name, count in counts.items() if count >= minimum)
