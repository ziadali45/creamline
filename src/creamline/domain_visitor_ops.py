"""Visitor operations rules and reports.

A guide leads one party at a time inside a ninety-minute window,
in a language they declare, up to their group ceiling. Major and
critical incidents pass through investigation before resolving.
Season-pass visits consume the allowance atomically through the
store's capped increment, so concurrent tills cannot oversell it.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_visitors import TOUR_MINUTES
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
)
from creamline.units import date_of, int_field, minutes_of_day, ratio_bp


def _guide_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("status") not in (None, "active"):
        return
    store.require_unique(
        "tour_guide",
        {"name": values.get("name"), "status": "active"},
        "tour_guide_already_active",
        f"an active tour guide named {values.get('name')!r}",
        existing=existing,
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
    if int_field(values, "party_size") > int_field(guide, "max_group_size"):
        raise conflict(
            "guide_assignment_party_too_large",
            f"party of {int_field(values, 'party_size')} exceeds guide "
            f"{guide['code']!r} ceiling {int_field(guide, 'max_group_size')}",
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
    store.require_unique(
        "season_pass",
        {"holder_name": values.get("holder_name"), "status": "active"},
        "season_pass_already_active",
        f"an active season pass for {values.get('holder_name')!r}",
        existing=existing,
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
    if int_field(season_pass, "visits_used") >= int_field(season_pass, "visits_allowed"):
        raise conflict(
            "pass_visit_allowance_exhausted",
            f"season pass {season_pass['code']!r} has used all "
            f"{int_field(season_pass, 'visits_allowed')} visits",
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


def _roster_row(code: str, own: list[Record], guide: Record | None) -> dict[str, object]:
    minutes = len(own) * TOUR_MINUTES
    return {
        "guide": code,
        "name": guide["name"] if guide else code,
        "tours": len(own),
        "completed": count_where(own, "status", "completed"),
        "visitors": sum(int_field(row, "party_size") for row in own),
        "tour_minutes": minutes,
        "guide_cost_cents": minutes * int_field(guide, "hourly_rate_cents") // 60 if guide else 0,
        "languages": sorted({str(row["language"]) for row in own}),
    }


def guide_roster_report(store: Store, period: str) -> dict[str, object]:
    """Guide assignments in a period: tours, visitors, cost."""
    assignments = period_rows(store, "guide_assignment", "tour_on", period)
    guides = records_by_code(store, "tour_guide")
    by_guide = grouped_by(assignments, "guide", where=lambda row: row["status"] != "cancelled")
    rows = [_roster_row(code, own, guides.get(code)) for code, own in sorted(by_guide.items())]
    guide_roster_report_figures: dict[str, object] = {
        "assignments": len(assignments),
        "visitors": sum(int(str(row["visitors"])) for row in rows),
        "guide_cost_cents": sum(int(str(row["guide_cost_cents"])) for row in rows),
        "guides": rows,
    }
    return period_report(period, **guide_roster_report_figures)


def incident_register(store: Store, period: str) -> dict[str, object]:
    """Visitor incidents by kind and severity, open ones named."""
    incidents = period_rows(store, "visitor_incident", "occurred_on", period)
    open_rows = [
        {
            "incident": row["code"],
            **pick(row, "occurred_on", "location", "kind", "severity", "status"),
        }
        for row in sorted(incidents, key=lambda item: str(item["occurred_on"]))
        if row["status"] != "resolved"
    ]
    incident_register_figures: dict[str, object] = {
        "incidents": len(incidents),
        "by_kind": count_by(incidents, "kind"),
        "by_severity": count_by(incidents, "severity"),
        "resolved": count_where(incidents, "status", "resolved"),
        "open_incidents": open_rows,
    }
    return period_report(period, **incident_register_figures)


def season_pass_report(store: Store, today: date) -> dict[str, object]:
    """Active season passes: allowance left, expiry, revenue."""
    passes = [row for row in store.all_records("season_pass") if row["status"] == "active"]
    rows = [
        {
            "season_pass": row["code"],
            **pick(row, "holder_name", "valid_to"),
            "days_left": ((date_of(row["valid_to"]) or today) - today).days,
            "visits_allowed": int_field(row, "visits_allowed"),
            "visits_used": int_field(row, "visits_used"),
            "visits_remaining": int_field(row, "visits_allowed") - int_field(row, "visits_used"),
            "used_bp": ratio_bp(int_field(row, "visits_used"), int_field(row, "visits_allowed")),
        }
        for row in sorted(passes, key=lambda item: str(item["valid_to"]))
    ]
    season_pass_report_figures: dict[str, object] = {
        "active_passes": len(rows),
        "revenue_cents": sum(int_field(row, "price_cents") for row in passes),
        "visits_remaining": sum(int(str(row["visits_remaining"])) for row in rows),
        "exhausted": sum(1 for row in rows if int(str(row["visits_remaining"])) == 0),
        "expiring_within_30_days": sum(1 for row in rows if 0 <= int(str(row["days_left"])) <= 30),
        "register": rows,
    }
    return as_of_report(today, **season_pass_report_figures)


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
