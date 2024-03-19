"""Shared summary figures: one home for counts and totals.

Area summaries differ in which totals matter, not in how they are
computed. These helpers run set-based SQL aggregates through the
store so no summary loads a whole table into Python to add it up,
and every area reports counts and totals in the same shape.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from creamline.declarations import Value
from creamline.units import ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store


def entity_figures(
    store: Store,
    entity_name: str,
    sum_fields: tuple[str, ...] = (),
    filters: dict[str, Value] | None = None,
) -> dict[str, object]:
    counts = store.count_by_status(entity_name)
    figures: dict[str, object] = {
        "entity": entity_name,
        "total": sum(counts.values()),
        "by_status": counts,
    }
    for field_name in sum_fields:
        figures[f"sum_{field_name}"] = store.sum_column(entity_name, field_name, filters)
    return figures


def group_figures(
    store: Store,
    group: str,
    sum_fields: dict[str, tuple[str, ...]] | None = None,
) -> dict[str, object]:
    """Figures for every entity in a group, keyed by entity name."""
    sum_fields = sum_fields or {}
    entities = store.registry.in_group(group)
    return {
        "group": group,
        "entities": {
            entity.name: entity_figures(store, entity.name, sum_fields.get(entity.name, ()))
            for entity in entities
        },
    }


def share_bp(part: int, whole: int) -> int:
    """Share in basis points; an empty whole is a stated zero here.

    Unlike ``units.ratio_bp`` this is for report shares where the
    denominator is a count that may legitimately be empty before
    any records exist; the report shows 0.00% rather than refusing.
    """
    if whole == 0:
        return 0
    return ratio_bp(part, whole)


def flagged_codes(
    rows: list[dict[str, Value]],
    predicate_name: str,
    key: str = "code",
) -> dict[str, object]:
    """Codes of rows a caller already selected, with their count.

    The key is explicit because hand-built summary rows may key the
    record by its role (``grant``, ``wheel``) rather than ``code``;
    guessing here caused live KeyErrors in a sibling codebase.
    """
    codes = [str(row[key]) for row in rows]
    return {predicate_name: codes, f"{predicate_name}_count": len(codes)}


def due_rows(
    rows: list[dict[str, Value]],
    date_field: str,
    today: str,
    *,
    key: str = "code",
) -> list[dict[str, Value]]:
    """Rows whose date field is set and on or before ``today``."""
    due = [row for row in rows if row.get(date_field) and str(row[date_field]) <= today]
    return sorted(due, key=lambda row: (str(row[date_field]), str(row[key])))


def overdue_rows(
    rows: list[dict[str, Value]],
    date_field: str,
    today: str,
    *,
    key: str = "code",
) -> list[dict[str, Value]]:
    """Rows strictly past their date; missing dates are not overdue.

    A missing due date means no deadline was set. Callers where a
    missing date means infinitely old (service records) must say so
    in their own rule instead of inheriting it from here.
    """
    overdue = [row for row in rows if row.get(date_field) and str(row[date_field]) < today]
    return sorted(overdue, key=lambda row: (str(row[date_field]), str(row[key])))
