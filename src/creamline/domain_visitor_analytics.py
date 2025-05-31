"""Visitor funnel analytics: tours, tastings, guides, passes.

Booked-to-attended funnel, revenue per visitor, guide load,
feedback distribution, and season-pass breakage from batched
scans. Derivations and field gaps are stated in the basis: no
customer identity links tour to tasting, no guide roster sets
availability, no pass sale date or single-visit price exists.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_visitor_ops import TOUR_MINUTES
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    grouped_by,
    median_of,
    period_report,
    period_rows,
    pick,
    ratio_bp_or_none,
    records_by_code,
)
from creamline.units import period_bounds

ATTENDED_TOUR = ("checked_in", "completed")


def _num(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _people(rows: list[Record], field: str, statuses: tuple[str, ...]) -> int:
    return sum(_num(row, field) for row in rows if row["status"] in statuses)


def _feedback_cell(rows: list[Record]) -> dict[str, object]:
    ratings = [_num(row, "rating") for row in rows]
    return {
        "responses": len(rows),
        "rating_counts": {str(star): ratings.count(star) for star in range(1, 6)},
        "mean_rating_tenths": sum(ratings) * 10 // len(ratings) if ratings else None,
        "median_rating": median_of(ratings),
        "would_return_bp": ratio_bp_or_none(
            sum(1 for r in rows if _num(r, "would_return")), len(rows)
        ),
        "low_ratings": sum(1 for rating in ratings if rating <= 2),
    }


def _guide_rows(assignments: list[Record], guides: dict[str, Record]) -> list[dict[str, object]]:
    live = [row for row in assignments if row["status"] != "cancelled"]
    rows: list[dict[str, object]] = []
    for code, own in sorted(grouped_by(live, "guide").items()):
        guide = guides.get(code)
        minutes = len(own) * TOUR_MINUTES
        party = sum(_num(row, "party_size") for row in own)
        rate = _num(guide, "hourly_rate_cents") if guide else 0
        rows.append(
            {
                "guide": code,
                "name": guide["name"] if guide else code,
                "tours_assigned": len(own),
                "tours_completed": sum(1 for row in own if row["status"] == "completed"),
                "assigned_minutes": minutes,
                "assigned_hours_tenths": minutes * 10 // 60,
                "available_minutes": None,
                "utilisation_bp": None,
                "visitors_led": party,
                "mean_party_tenths": party * 10 // len(own),
                "tour_days": len({str(row["tour_on"]) for row in own}),
                "languages": sorted({str(row["language"]) for row in own}),
                "guide_cost_cents": minutes * rate // 60 if guide else None,
            }
        )
    return rows


def _pass_rows(expired: list[Record], reference_ticket: int | None) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for row in sorted(expired, key=lambda r: (str(r["valid_to"]), str(r["code"]))):
        price, used = _num(row, "price_cents"), _num(row, "visits_used")
        allowed = _num(row, "visits_allowed")
        break_even = None
        if reference_ticket:
            break_even = (price + reference_ticket - 1) // reference_ticket
        rows.append(
            {
                "season_pass": row["code"],
                **pick(row, "holder_name", "valid_to", "status"),
                "price_cents": price,
                "visits_allowed": allowed,
                "visits_used": used,
                "visits_unused": allowed - used,
                "break_even_visits": break_even,
                "below_break_even": used < break_even if break_even is not None else None,
                "unused_value_cents": price * (allowed - used) // allowed if allowed else None,
                "cost_per_used_visit_cents": price // used if used else None,
            }
        )
    return rows


def visitor_funnel_report(store: Store, period: str) -> dict[str, object]:
    """Booked-to-attended funnel, revenue per visitor, pass breakage."""
    period_bounds(period)
    tours = period_rows(store, "tour_booking", "tour_on", period)
    sessions = period_rows(store, "tasting_session", "session_on", period)
    session_map = {str(row["code"]): row for row in sessions}
    tastings = [r for r in store.all_records("tasting_booking") if str(r["session"]) in session_map]
    events = period_rows(store, "private_event", "event_on", period)
    feedback = period_rows(
        store, "visitor_feedback", "visit_on", period, only_statuses=("recorded",)
    )
    assignments = period_rows(store, "guide_assignment", "tour_on", period)
    guides = records_by_code(store, "tour_guide")
    incidents = period_rows(store, "visitor_incident", "occurred_on", period)
    passes = store.all_records("season_pass")
    expired = [
        row
        for row in passes
        if str(row["valid_to"]).startswith(period) and row["status"] != "revoked"
    ]
    pass_visits = period_rows(
        store, "pass_visit", "visited_on", period, only_statuses=("recorded",)
    )

    attended_tours = [row for row in tours if row["status"] in ATTENDED_TOUR]
    tour_visitors = _people(tours, "party_size", ATTENDED_TOUR)
    tasting_visitors = _people(tastings, "seats", ("attended",))
    event_guests = _people(events, "guests", ("completed",))
    experience_visitors = tour_visitors + tasting_visitors + event_guests
    tour_revenue = sum(
        _num(row, "party_size") * _num(row, "price_cents_per_person") for row in attended_tours
    )
    tasting_revenue = sum(
        _num(row, "seats") * _num(session_map[str(row["session"])], "price_cents_per_seat")
        for row in tastings
        if row["status"] == "attended"
    )
    event_revenue = sum(
        _num(row, "hire_fee_cents") for row in events if row["status"] == "completed"
    )
    revenue = tour_revenue + tasting_revenue + event_revenue

    tasting_keys = {
        (
            str(row["visitor_name"]).strip().lower(),
            str(session_map[str(row["session"])]["session_on"]),
        )
        for row in tastings
        if row["status"] == "attended"
    }
    matched = sum(
        1
        for row in attended_tours
        if (str(row["visitor_name"]).strip().lower(), str(row["tour_on"])) in tasting_keys
    )
    tickets = [
        _num(row, "price_cents_per_person")
        for row in attended_tours
        if _num(row, "price_cents_per_person") > 0
    ]
    reference_ticket = median_of(tickets)
    pass_rows = _pass_rows(expired, reference_ticket)
    below = [row for row in pass_rows if row["below_break_even"]]
    guide_rows = _guide_rows(assignments, guides)
    denominator = experience_visitors + sum(_num(row, "party_size") for row in pass_visits)
    seats_offered = sum(
        _num(row, "seats") for row in sessions if row["status"] in ("scheduled", "held")
    )
    return period_report(
        period,
        tours={
            "bookings": len(tours),
            "by_status": count_by(tours, "status"),
            "party_booked": _people(tours, "party_size", (*ATTENDED_TOUR, "booked", "no_show")),
            "attended_bookings": len(attended_tours),
            "attended_visitors": tour_visitors,
            "no_show_visitors": _people(tours, "party_size", ("no_show",)),
            "attendance_bp": ratio_bp_or_none(
                tour_visitors, tour_visitors + _people(tours, "party_size", ("no_show",))
            ),
            "revenue_cents": tour_revenue,
        },
        tastings={
            "sessions": len(sessions),
            "sessions_by_status": count_by(sessions, "status"),
            "seats_offered": seats_offered,
            "bookings": len(tastings),
            "by_status": count_by(tastings, "status"),
            "seats_booked": _people(tastings, "seats", ("booked", "attended", "no_show")),
            "seats_attended": tasting_visitors,
            "seat_utilisation_bp": ratio_bp_or_none(
                _people(tastings, "seats", ("booked", "attended", "no_show")), seats_offered
            ),
            "revenue_cents": tasting_revenue,
        },
        tasting_conversion={
            "matched_tour_parties": matched,
            "attended_tour_parties": len(attended_tours),
            "conversion_bp": ratio_bp_or_none(matched, len(attended_tours)),
            "aggregate_seats_per_tour_visitor_bp": ratio_bp_or_none(
                tasting_visitors, tour_visitors
            ),
        },
        events={
            "by_status": count_by(events, "status"),
            "completed_guests": event_guests,
            "completed_revenue_cents": event_revenue,
            "confirmed_pipeline_cents": sum(
                _num(row, "hire_fee_cents") for row in events if row["status"] == "confirmed"
            ),
        },
        revenue={
            "experience_revenue_cents": revenue,
            "experience_visitors": experience_visitors,
            "revenue_per_visitor_cents": revenue // experience_visitors
            if experience_visitors
            else None,
            "tour_cents_per_tour_visitor": tour_revenue // tour_visitors if tour_visitors else None,
            "tasting_cents_per_seat": tasting_revenue // tasting_visitors
            if tasting_visitors
            else None,
            "pass_sales_proxy_cents": sum(
                _num(row, "price_cents")
                for row in passes
                if str(row["valid_from"]).startswith(period) and row["status"] != "revoked"
            ),
        },
        guides={
            "rows": guide_rows,
            "assignments": len(assignments),
            "cancelled_assignments": sum(1 for row in assignments if row["status"] == "cancelled"),
            "assigned_minutes": sum(int(str(row["assigned_minutes"])) for row in guide_rows),
            "active_guides": sum(1 for row in guides.values() if row["status"] == "active"),
            "active_without_assignments": sorted(
                code
                for code, guide in guides.items()
                if guide["status"] == "active"
                and code not in {str(row["guide"]) for row in guide_rows}
            ),
        },
        feedback={
            "overall": _feedback_cell(feedback),
            "by_source": {
                source: _feedback_cell(rows)
                for source, rows in sorted(grouped_by(feedback, "source").items())
            },
        },
        season_passes={
            "reference_ticket_cents": reference_ticket,
            "expired_in_period": len(pass_rows),
            "below_break_even": len(below),
            "breakage_bp": ratio_bp_or_none(len(below), len(pass_rows)),
            "unused_value_cents": sum(
                int(str(row["unused_value_cents"] or 0)) for row in pass_rows
            ),
            "visits_used_distribution": count_by(
                [{"visits_used": row["visits_used"]} for row in pass_rows], "visits_used"
            ),
            "rows": pass_rows,
            "period_visits": len(pass_visits),
            "period_party_admitted": sum(_num(row, "party_size") for row in pass_visits),
            "period_distinct_passes": len({str(row["season_pass"]) for row in pass_visits}),
        },
        incidents={
            "count": len(incidents),
            "by_kind": count_by(incidents, "kind"),
            "by_severity": count_by(incidents, "severity"),
            "open": sum(1 for row in incidents if row["status"] != "resolved"),
            "major_or_critical": sum(
                1 for row in incidents if row["severity"] in ("major", "critical")
            ),
            "visitor_denominator": denominator,
            "per_1000_visitors_x100": len(incidents) * 100_000 // denominator
            if denominator
            else None,
            "bp_of_visitors": ratio_bp_or_none(len(incidents), denominator),
        },
        basis={
            "attended": "tour checked_in/completed party; tasting attended seats "
            "via sessions in period (bookings carry no date)",
            "tasting_conversion": "attended tour party whose trimmed lower-cased "
            "visitor_name attended a tasting that day; no customer id, same-name "
            "parties can false-match; aggregate ratio stated apart",
            "revenue_per_visitor": "attended tour+tasting+completed event fees over "
            "tour visitors+tasting seats+completed guests (expected counts, no "
            "headcount field); pass money is a valid_from proxy, excluded",
            "guide_utilisation_gap": "no assignment duration (90-minute convention) "
            "and no guide roster/available hours; assigned exact, utilisation None",
            "feedback": "recorded feedback by source; no booking link exists",
            "pass_break_even": "ceil(price / median attended tour ticket in period), "
            "None without a priced attended tour; expired cohort is valid_to in "
            "period, not revoked, whatever the lagging status says",
            "incident_rate": "incidents over experience visitors plus pass-visit "
            "party admitted; per-1000 scaled x100, bp alongside",
        },
    )
