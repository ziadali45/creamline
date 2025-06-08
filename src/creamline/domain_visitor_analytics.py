"""Visitor funnel analytics: tours, tastings, guides, passes.

Booked-to-attended funnel, revenue per visitor, guide load,
feedback distribution, and season-pass breakage from batched
scans. Derivations and field gaps are stated in the basis: no
customer identity links tour to tasting, no guide roster sets
availability, no pass sale date or single-visit price exists.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_visitors import TOUR_MINUTES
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
RECORDED = ("recorded",)


def _num(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _per(total: int, count: int) -> int | None:
    """Floor-divided per-unit figure; no denominator states None."""
    return total // count if count else None


def _tenths(total: int, count: int) -> int | None:
    return total * 10 // count if count else None


def _key(name: object, on: object) -> tuple[str, str]:
    """Tasting-conversion match key: trimmed lower-cased name and day."""
    return str(name).strip().lower(), str(on)


def _people(rows: list[Record], field: str, statuses: tuple[str, ...]) -> int:
    return sum(_num(row, field) for row in rows if row["status"] in statuses)


def _feedback_cell(rows: list[Record]) -> dict[str, object]:
    ratings = [_num(row, "rating") for row in rows]
    return {
        "responses": len(rows),
        "rating_counts": {str(star): ratings.count(star) for star in range(1, 6)},
        "mean_rating_tenths": _tenths(sum(ratings), len(ratings)),
        "median_rating": median_of(ratings),
        "would_return": sum(1 for r in rows if _num(r, "would_return")),
        "would_return_bp": ratio_bp_or_none(
            sum(1 for r in rows if _num(r, "would_return")), len(rows)
        ),
        "low_ratings": sum(1 for rating in ratings if rating <= 2),
        "low_share_bp": ratio_bp_or_none(sum(1 for r in ratings if r <= 2), len(rows)),
    }


def _guide_row(code: str, own: list[Record], guide: Record | None) -> dict[str, object]:
    minutes = len(own) * TOUR_MINUTES
    party = sum(_num(row, "party_size") for row in own)
    rate = _num(guide, "hourly_rate_cents") if guide else 0
    return {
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


def _pass_row(row: Record, reference_ticket: int | None) -> dict[str, object]:
    price, used = _num(row, "price_cents"), _num(row, "visits_used")
    allowed = _num(row, "visits_allowed")
    break_even = (price + reference_ticket - 1) // reference_ticket if reference_ticket else None
    return {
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


def visitor_funnel_report(store: Store, period: str) -> dict[str, object]:
    """Booked-to-attended funnel, revenue per visitor, pass breakage."""
    period_bounds(period)
    tours = period_rows(store, "tour_booking", "tour_on", period)
    sessions = period_rows(store, "tasting_session", "session_on", period)
    session_map = {str(row["code"]): row for row in sessions}
    tastings = [r for r in store.all_records("tasting_booking") if str(r["session"]) in session_map]
    events = period_rows(store, "private_event", "event_on", period)
    feedback = period_rows(store, "visitor_feedback", "visit_on", period, only_statuses=RECORDED)
    assignments = period_rows(store, "guide_assignment", "tour_on", period)
    guides = records_by_code(store, "tour_guide")
    incidents = period_rows(store, "visitor_incident", "occurred_on", period)
    passes = store.all_records("season_pass")
    expired = [
        r for r in passes if str(r["valid_to"]).startswith(period) and r["status"] != "revoked"
    ]
    pass_visits = period_rows(store, "pass_visit", "visited_on", period, only_statuses=RECORDED)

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
    event_revenue = _people(events, "hire_fee_cents", ("completed",))
    revenue = tour_revenue + tasting_revenue + event_revenue

    tasting_keys = {
        _key(row["visitor_name"], session_map[str(row["session"])]["session_on"])
        for row in tastings
        if row["status"] == "attended"
    }
    matched = sum(
        1 for r in attended_tours if _key(r["visitor_name"], r["tour_on"]) in tasting_keys
    )
    tickets = [price for r in attended_tours if (price := _num(r, "price_cents_per_person")) > 0]
    reference_ticket = median_of(tickets)
    pass_rows = [
        _pass_row(row, reference_ticket)
        for row in sorted(expired, key=lambda r: (str(r["valid_to"]), str(r["code"])))
    ]
    below = [row for row in pass_rows if row["below_break_even"]]
    live_assignments = [row for row in assignments if row["status"] != "cancelled"]
    guide_rows = [
        _guide_row(code, own, guides.get(code))
        for code, own in sorted(grouped_by(live_assignments, "guide").items())
    ]
    denominator = experience_visitors + sum(_num(row, "party_size") for row in pass_visits)
    seats_offered = _people(sessions, "seats", ("scheduled", "held"))
    seats_booked = _people(tastings, "seats", ("booked", "attended", "no_show"))
    no_show_visitors = _people(tours, "party_size", ("no_show",))
    return period_report(
        period,
        tours={
            "bookings": len(tours),
            "by_status": count_by(tours, "status"),
            "party_booked": _people(tours, "party_size", (*ATTENDED_TOUR, "booked", "no_show")),
            "attended_bookings": len(attended_tours),
            "attended_visitors": tour_visitors,
            "no_show_visitors": no_show_visitors,
            "cancelled_visitors": _people(tours, "party_size", ("cancelled",)),
            "attendance_bp": ratio_bp_or_none(tour_visitors, tour_visitors + no_show_visitors),
            "revenue_cents": tour_revenue,
            "booked_revenue_cents": sum(
                _num(r, "party_size") * _num(r, "price_cents_per_person")
                for r in tours
                if r["status"] != "cancelled"
            ),
            "mean_party_tenths": _tenths(tour_visitors, len(attended_tours)),
        },
        tastings={
            "sessions": len(sessions),
            "sessions_by_status": count_by(sessions, "status"),
            "seats_offered": seats_offered,
            "bookings": len(tastings),
            "by_status": count_by(tastings, "status"),
            "seats_booked": seats_booked,
            "seats_attended": tasting_visitors,
            "seats_no_show": _people(tastings, "seats", ("no_show",)),
            "seat_utilisation_bp": ratio_bp_or_none(seats_booked, seats_offered),
            "revenue_cents": tasting_revenue,
            "sessions_held": sum(1 for r in sessions if r["status"] == "held"),
            "mean_seats_attended_tenths": _tenths(tasting_visitors, len(sessions)),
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
            "confirmed_pipeline_cents": _people(events, "hire_fee_cents", ("confirmed",)),
        },
        revenue={
            "experience_revenue_cents": revenue,
            "experience_visitors": experience_visitors,
            "revenue_per_visitor_cents": _per(revenue, experience_visitors),
            "tour_cents_per_tour_visitor": _per(tour_revenue, tour_visitors),
            "tasting_cents_per_seat": _per(tasting_revenue, tasting_visitors),
            "event_cents_per_guest": _per(event_revenue, event_guests),
            "pass_sales_proxy_cents": sum(
                _num(row, "price_cents")
                for row in passes
                if str(row["valid_from"]).startswith(period) and row["status"] != "revoked"
            ),
        },
        guides={
            "rows": guide_rows,
            "assignments": len(assignments),
            "guides_with_assignments": len(guide_rows),
            "total_visitors_led": sum(int(str(r["visitors_led"])) for r in guide_rows),
            "mean_tours_per_guide_tenths": _tenths(
                sum(int(str(r["tours_assigned"])) for r in guide_rows), len(guide_rows)
            ),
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
            "visits_used_distribution": count_by(pass_rows, "visits_used"),
            "rows": pass_rows,
            "period_visits": len(pass_visits),
            "period_party_admitted": sum(_num(row, "party_size") for row in pass_visits),
            "active_passes": sum(1 for r in passes if r["status"] == "active"),
            "period_distinct_passes": len({str(row["season_pass"]) for row in pass_visits}),
        },
        incidents={
            "count": len(incidents),
            "by_kind": count_by(incidents, "kind"),
            "by_severity": count_by(incidents, "severity"),
            "open": sum(1 for row in incidents if row["status"] != "resolved"),
            "resolved": sum(1 for row in incidents if row["status"] == "resolved"),
            "locations": sorted({str(row["location"]) for row in incidents}),
            "major_or_critical": sum(
                1 for row in incidents if row["severity"] in ("major", "critical")
            ),
            "visitor_denominator": denominator,
            "per_1000_visitors_x100": _per(len(incidents) * 100_000, denominator),
            "bp_of_visitors": ratio_bp_or_none(len(incidents), denominator),
        },
        basis={
            "attended": "tour checked_in/completed party; tasting attended seats "
            "via sessions in period (bookings carry no date)",
            "tasting_conversion": "attended tour party whose trimmed lower-cased "
            "visitor_name attended a tasting that day; no customer id exists",
            "revenue_per_visitor": "attended tour+tasting+completed event fees over "
            "their visitors (guests expected, no headcount); pass proxy excluded",
            "guide_utilisation_gap": "no assignment duration (90-minute convention) "
            "and no guide roster/available hours; assigned exact, utilisation None",
            "feedback": "recorded feedback by source; no booking link exists",
            "guide_cost": "assigned minutes x hourly_rate_cents // 60 per guide; "
            "a retired guide with assignments in period is still costed",
            "pass_break_even": "ceil(price / median attended tour ticket), None "
            "without one; expired cohort valid_to in period, not revoked",
            "incident_rate": "incidents over experience visitors plus pass-visit "
            "party admitted; per-1000 scaled x100, bp alongside",
        },
    )
