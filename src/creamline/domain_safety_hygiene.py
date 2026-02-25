"""Hygiene verification rules: allergen changeovers, pest visits.

An allergen changeover is verified by a second actor, never the
person who cleaned and recorded it. Pest visits account for every
bait station installed and always schedule the next visit, so an
area cannot quietly drop off the contractor round.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import as_of_report, pick
from creamline.units import date_of, ratio_bp


def _changeover_validate(store: Store, values: Record) -> None:
    if (
        str(values.get("from_product")).strip().lower()
        == str(values.get("to_product")).strip().lower()
    ):
        raise conflict(
            "changeover_same_product",
            "an allergen changeover needs two different products; "
            f"both sides say {values.get('from_product')!r}",
        )


def _changeover_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "verified":
        return
    if actor == str(record["created_by"]):
        raise conflict(
            "changeover_self_verify",
            f"allergen changeover {record['code']!r} was recorded by "
            f"{record['created_by']!r}; verification needs a second actor",
        )
    store.adjust(
        "allergen_changeover",
        str(record["code"]),
        {"verified_by": actor},
        actor,
        "changeover_verified",
        f"{record['from_product']} to {record['to_product']}",
    )


def changeover_report(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Changeovers in a recent window still awaiting verification."""
    since = (today - timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = [
        {
            **pick(
                row,
                "code",
                "equipment",
                "from_product",
                "to_product",
                "allergen",
                "cleaned_on",
                "method",
            ),
            "recorded_by": row["created_by"],
        }
        for row in store.all_records("allergen_changeover", filters={"status": "recorded"})
        if str(row["cleaned_on"]) >= since
    ]
    rows.sort(key=lambda row: (str(row["cleaned_on"]), str(row["code"])))
    return rows


def _pest_validate(store: Store, values: Record, existing: Record | None) -> None:
    checked = int(values.get("bait_stations_checked") or 0)
    total = int(values.get("bait_stations_total") or 0)
    if checked > total:
        raise conflict(
            "pest_checked_exceeds_total",
            f"visit checked {checked} bait stations from {total} installed",
        )
    visited = date_of(values.get("visited_on"))
    next_due = date_of(values.get("next_due_on"))
    if visited is not None and next_due is not None and next_due <= visited:
        raise conflict(
            "pest_next_due_not_after_visit",
            f"next pest visit due {next_due} is not after this visit {visited}",
        )


def _pest_row(area: str, visit: Record, today: date) -> dict[str, object]:
    total = int(visit["bait_stations_total"] or 0)
    checked = int(visit["bait_stations_checked"] or 0)
    return {
        "area": area,
        **pick(visit, "code", "visited_on", "next_due_on", "findings"),
        "coverage_bp": ratio_bp(checked, total) if total else None,
        "overdue": str(visit["next_due_on"]) < today.isoformat(),
    }


def pest_report(store: Store, today: date) -> dict[str, object]:
    """Latest pest visit per area with coverage and overdue flag."""
    latest: dict[str, Record] = {}
    for visit in store.all_records("pest_control_visit", filters={"status": "recorded"}):
        area = str(visit["area"])
        if area not in latest or str(visit["visited_on"]) > str(latest[area]["visited_on"]):
            latest[area] = visit
    rows = [_pest_row(area, latest[area], today) for area in sorted(latest)]
    pest_report_figures: dict[str, object] = {
        "areas": rows,
        "area_count": len(rows),
        "overdue_areas": [row["area"] for row in rows if row["overdue"]],
        "total_findings": sum(int(str(row["findings"] or 0)) for row in rows),
    }
    return as_of_report(today, **pest_report_figures)


register(
    "allergen_changeover",
    validate_create=_changeover_validate,
    before_transition=_changeover_before_transition,
)
register("pest_control_visit", validate=_pest_validate)
