"""Visitor flow: tours, tastings, passes, events, feedback.

Visitor reports state tours, events, feedback, guides, and
incidents as separate registers. This report states the
visitor cycle as it moved in a period: tour bookings and
attendance, guide assignments, tasting fill, season-pass
sales and visits, private-event fees and deposits, and
feedback ratings, each dated by its own recorded date.
No booking-to-feedback linkage is recorded: conversion
from a tour to a return visit is ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_visitor_flow_sections import (
    event_feedback_cells,
    tasting_pass_cells,
    tour_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import in_period, ratio_bp_or_none
from creamline.units import previous_period

_VISITOR_FLOW_BASIS = {
    "tours": "bookings and assignments dated in the period; "
    "revenue over checked-in and completed parties",
    "tastings_passes": "sessions and pass visits dated in the period; passes by validity start",
    "events_feedback": "events and feedback dated in the period; deposit share over hire fees",
    "previous": "the same booking, party, and feedback derivations over the previous period",
}

_VISITOR_FLOW_GAPS = {
    "tour_to_return_conversion_bp": None,
    "booking_lead_days": None,
    "feedback_booking_code": None,
}


def _visitor_headline(
    bookings: list[Record], feedback: list[Record], period: str
) -> dict[str, object]:
    """Booking, party, and feedback totals for one period."""
    period_bookings = in_period(bookings, "tour_on", period)
    return {
        "tour_bookings": len(period_bookings),
        "party_size": sum(int(row["party_size"] or 0) for row in period_bookings),
        "feedback": len(in_period(feedback, "visit_on", period)),
    }


def visitor_flow_report(store: Store, period: str) -> dict[str, object]:
    """Tour, tasting, pass, event, and feedback flow for a period."""
    bookings = store.all_records("tour_booking")
    assignments = store.all_records("guide_assignment")
    sessions = store.all_records("tasting_session")
    tasting_bookings = store.all_records("tasting_booking")
    passes = store.all_records("season_pass")
    visits = store.all_records("pass_visit")
    events = store.all_records("private_event")
    feedback = store.all_records("visitor_feedback")
    tour_section = tour_cells(
        in_period(bookings, "tour_on", period),
        in_period(assignments, "tour_on", period),
    )
    tasting_section = tasting_pass_cells(
        in_period(sessions, "session_on", period),
        tasting_bookings,
        in_period(passes, "valid_from", period),
        in_period(visits, "visited_on", period),
    )
    event_section = event_feedback_cells(
        in_period(events, "event_on", period),
        in_period(feedback, "visit_on", period),
    )
    headline = _visitor_headline(bookings, feedback, period)
    previous = _visitor_headline(bookings, feedback, previous_period(period))
    visitor_sections: dict[str, object] = {
        "tours": tour_section,
        "tastings_passes": tasting_section,
        "events_feedback": event_section,
        "cycle": {
            "visitors": int(str(tour_section["attended_party"]))
            + int(str(tasting_section["attended_seats"]))
            + int(str(tasting_section["pass_visit_party"])),
            "tour_revenue_cents": tour_section["revenue_cents"],
            "event_fee_cents": event_section["completed_fee_cents"],
            "feedback_per_100_visitors": ratio_bp_or_none(
                int(str(event_section["feedback"])) * 100,
                int(str(tour_section["attended_party"]))
                + int(str(tasting_section["attended_seats"])),
            ),
        },
        "previous": {
            "period": previous_period(period),
            **previous,
            "party_delta": int(str(headline["party_size"])) - int(str(previous["party_size"])),
        },
    }
    return analytics_report(
        period, _VISITOR_FLOW_BASIS, visitor_sections, gaps=dict(_VISITOR_FLOW_GAPS)
    )
