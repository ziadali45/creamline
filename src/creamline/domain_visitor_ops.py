"""Visitor operations rules and reports.

A guide leads one party at a time inside a ninety-minute window,
in a language they declare, up to their group ceiling. Major and
critical incidents pass through investigation before resolving.
Season-pass visits consume the allowance atomically through the
store's capped increment, so concurrent tills cannot oversell it.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    period_report,
    period_rows,
    records_by_code,
)
from creamline.units import date_of, minutes_of_day, ratio_bp

TOUR_MINUTES = 90


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _guide_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("status") not in (None, "active"):
        return
    require_unique(
        store,
        "tour_guide",
        {"name": values.get("name"), "status": "active"},
        existing,
        "tour_guide_already_active",
        f"an active tour guide named {values.get('name')!r}",
    )


def _assignment_validate(store: Store, values: Record) -> None:
    guide = store.find("tour_guide", str(values.get("guide")))
    if guide is None:
        return
    if guide["status"] != "active":
        raise conflict(
            "guide_assignment_retired_guide",
            f"guide {guide['code']!r} is {guide['status']} and leads no tours",
        )
    if _int(values, "party_size") > _int(guide, "max_group_size"):
        raise conflict(
            "guide_assignment_party_too_large",
            f"party of {_int(values, 'party_size')} exceeds guide "
            f"{guide['code']!r} ceiling {_int(guide, 'max_group_size')}",
        )
    languages = {
        part.strip().lower()
        for part in str(guide["languages"]).replace(";", ",").split(",")
        if part.strip()
    }
    if str(values.get("language") or "").strip().lower() not in languages:
        raise conflict(
            "guide_assignment_language",
            f"guide {guide['code']!r} leads in {guide['languages']!r}, "
            f"not {values.get('language')!r}",
        )
    start = minutes_of_day(values.get("starts_at"), "starts_at")
    for other in store.all_records(
        "guide_assignment", filters={"guide": guide["code"], "tour_on": values.get("tour_on")}
    ):
        if other["status"] == "cancelled":
            continue
        other_start = minutes_of_day(other["starts_at"], "starts_at")
        if start < other_start + TOUR_MINUTES and other_start < start + TOUR_MINUTES:
            raise conflict(
                "guide_assignment_overlap",
                f"guide {guide['code']!r} already leads {other['code']!r} "
                f"at {other['starts_at']} on {values.get('tour_on')}",
            )


def _incident_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if (
        target == "resolved"
        and record["status"] == "reported"
        and record["severity"] in ("major", "critical")
    ):
        raise conflict(
            "visitor_incident_needs_investigation",
            f"{record['severity']} incident {record['code']!r} is investigated before it resolves",
        )


def _pass_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("valid_to")) < str(values.get("valid_from")):
        raise ValidationError(
            "season_pass_window",
            f"pass valid to {values.get('valid_to')} before from {values.get('valid_from')}",
        )
    if values.get("status") not in (None, "active"):
        return
    require_unique(
        store,
        "season_pass",
        {"holder_name": values.get("holder_name"), "status": "active"},
        existing,
        "season_pass_already_active",
        f"an active season pass for {values.get('holder_name')!r}",
    )


def _visit_validate(store: Store, values: Record) -> None:
    season_pass = store.find("season_pass", str(values.get("season_pass")))
    if season_pass is None:
        return
    if season_pass["status"] != "active":
        raise conflict(
            "pass_visit_inactive_pass",
            f"season pass {season_pass['code']!r} is {season_pass['status']}",
        )
    visited = str(values.get("visited_on"))
    if not str(season_pass["valid_from"]) <= visited <= str(season_pass["valid_to"]):
        raise conflict(
            "pass_visit_outside_validity",
            f"visit {visited} outside pass {season_pass['code']!r} validity "
            f"{season_pass['valid_from']} to {season_pass['valid_to']}",
        )
    if _int(season_pass, "visits_used") >= _int(season_pass, "visits_allowed"):
        raise conflict(
            "pass_visit_allowance_exhausted",
            f"season pass {season_pass['code']!r} has used all "
            f"{_int(season_pass, 'visits_allowed')} visits",
        )


def _visit_after_create(store: Store, record: Record, actor: str) -> None:
    claimed = store.increment_capped(
        "season_pass",
        str(record["season_pass"]),
        "visits_used",
        "visits_allowed",
        {},
        actor,
        action="pass_visit",
    )
    if not claimed:
        raise conflict(
            "pass_visit_allowance_exhausted",
            f"season pass {record['season_pass']!r} allowance was claimed by another till first",
        )


def _visit_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "void":
        return
    store.adjust(
        "season_pass",
        str(record["season_pass"]),
        {},
        actor,
        "pass_visit_void",
        f"visit {record['code']} voided",
        increments={"visits_used": -1},
    )


def guide_roster_report(store: Store, period: str) -> dict[str, object]:
    """Guide assignments in a period: tours, visitors, cost."""
    assignments = period_rows(store, "guide_assignment", "tour_on", period)
    guides = records_by_code(store, "tour_guide")
    by_guide: dict[str, list[Record]] = defaultdict(list)
    for row in assignments:
        if row["status"] != "cancelled":
            by_guide[str(row["guide"])].append(row)
    rows: list[dict[str, object]] = []
    for guide_code, guide_rows in sorted(by_guide.items()):
        guide = guides.get(guide_code)
        minutes = len(guide_rows) * TOUR_MINUTES
        rows.append(
            {
                "guide": guide_code,
                "name": guide["name"] if guide else guide_code,
                "tours": len(guide_rows),
                "completed": sum(1 for row in guide_rows if row["status"] == "completed"),
                "visitors": sum(_int(row, "party_size") for row in guide_rows),
                "tour_minutes": minutes,
                "guide_cost_cents": (
                    minutes * _int(guide, "hourly_rate_cents") // 60 if guide else 0
                ),
                "languages": sorted({str(row["language"]) for row in guide_rows}),
            }
        )
    return period_report(
        period,
        assignments=len(assignments),
        visitors=sum(int(str(row["visitors"])) for row in rows),
        guide_cost_cents=sum(int(str(row["guide_cost_cents"])) for row in rows),
        guides=rows,
    )


def incident_register(store: Store, period: str) -> dict[str, object]:
    """Visitor incidents by kind and severity, open ones named."""
    incidents = period_rows(store, "visitor_incident", "occurred_on", period)
    open_rows = [
        {
            "incident": row["code"],
            "occurred_on": row["occurred_on"],
            "location": row["location"],
            "kind": row["kind"],
            "severity": row["severity"],
            "status": row["status"],
        }
        for row in sorted(incidents, key=lambda item: str(item["occurred_on"]))
        if row["status"] != "resolved"
    ]
    return period_report(
        period,
        incidents=len(incidents),
        by_kind=count_by(incidents, "kind"),
        by_severity=count_by(incidents, "severity"),
        resolved=sum(1 for row in incidents if row["status"] == "resolved"),
        open_incidents=open_rows,
    )


def season_pass_report(store: Store, today: date) -> dict[str, object]:
    """Active season passes: allowance left, expiry, revenue."""
    passes = [row for row in store.all_records("season_pass") if row["status"] == "active"]
    rows = [
        {
            "season_pass": row["code"],
            "holder_name": row["holder_name"],
            "valid_to": row["valid_to"],
            "days_left": ((date_of(row["valid_to"]) or today) - today).days,
            "visits_allowed": _int(row, "visits_allowed"),
            "visits_used": _int(row, "visits_used"),
            "visits_remaining": _int(row, "visits_allowed") - _int(row, "visits_used"),
            "used_bp": ratio_bp(_int(row, "visits_used"), _int(row, "visits_allowed")),
        }
        for row in sorted(passes, key=lambda item: str(item["valid_to"]))
    ]
    return as_of_report(
        today,
        active_passes=len(rows),
        revenue_cents=sum(_int(row, "price_cents") for row in passes),
        visits_remaining=sum(int(str(row["visits_remaining"])) for row in rows),
        exhausted=sum(1 for row in rows if int(str(row["visits_remaining"])) == 0),
        expiring_within_30_days=sum(1 for row in rows if 0 <= int(str(row["days_left"])) <= 30),
        register=rows,
    )


register("tour_guide", validate=_guide_validate)
register("guide_assignment", validate_create=_assignment_validate)
register("visitor_incident", before_transition=_incident_before_transition)
register("season_pass", validate=_pass_validate)
register(
    "pass_visit",
    validate_create=_visit_validate,
    after_create=_visit_after_create,
    after_transition=_visit_after_transition,
)
