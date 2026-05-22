"""Cell builders for visitor flow reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import WEEKDAYS, date_of, int_field


def tour_cells(bookings: list[Record], assignments: list[Record]) -> dict[str, object]:
    """Tour bookings and guide assignments dated in the period."""
    attended = [row for row in bookings if row["status"] in ("checked_in", "completed")]
    return {
        "bookings": len(bookings),
        "by_status": count_by(bookings, "status"),
        "party_size": sum(int_field(row, "party_size") for row in bookings),
        "attended_party": sum(int_field(row, "party_size") for row in attended),
        "attendance_bp": ratio_bp_or_none(
            sum(int_field(row, "party_size") for row in attended),
            sum(int_field(row, "party_size") for row in bookings),
        ),
        "revenue_cents": sum(
            int_field(row, "party_size") * int_field(row, "price_cents_per_person")
            for row in attended
        ),
        "booked_revenue_cents": sum(
            int_field(row, "party_size") * int_field(row, "price_cents_per_person")
            for row in bookings
        ),
        "party_distribution": distribution(int_field(row, "party_size") for row in bookings),
        "by_weekday": count_by(
            bookings,
            lambda row: WEEKDAYS[(date_of(row.get("tour_on")) or date(2000, 1, 3)).weekday()],
        ),
        "assignments": len(assignments),
        "assignments_by_status": count_by(assignments, "status"),
        "assignment_party": sum(int_field(row, "party_size") for row in assignments),
        "by_guide": {
            guide: {
                "tours": len(group),
                "party_size": sum(int_field(row, "party_size") for row in group),
            }
            for guide, group in sorted(grouped_by(assignments, "guide").items())
        },
        "by_language": count_by(assignments, "language"),
    }


def tasting_pass_cells(
    sessions: list[Record],
    bookings: list[Record],
    passes: list[Record],
    visits: list[Record],
) -> dict[str, object]:
    """Tasting sessions, bookings, season passes, and pass visits."""
    held = [row for row in sessions if row["status"] == "held"]
    attended = [row for row in bookings if row["status"] == "attended"]
    return {
        "sessions": len(sessions),
        "sessions_by_status": count_by(sessions, "status"),
        "seats_offered": sum(int_field(row, "seats") for row in sessions),
        "seats_booked": sum(int_field(row, "booked_seats") for row in sessions),
        "fill_bp": ratio_bp_or_none(
            sum(int_field(row, "booked_seats") for row in sessions),
            sum(int_field(row, "seats") for row in sessions),
        ),
        "held_revenue_cents": sum(
            int_field(row, "booked_seats") * int_field(row, "price_cents_per_seat") for row in held
        ),
        "bookings": len(bookings),
        "bookings_by_status": count_by(bookings, "status"),
        "attended_seats": sum(int_field(row, "seats") for row in attended),
        "passes_sold": len(passes),
        "passes_by_status": count_by(passes, "status"),
        "pass_revenue_cents": sum(int_field(row, "price_cents") for row in passes),
        "visits_allowed": sum(int_field(row, "visits_allowed") for row in passes),
        "visits_used": sum(int_field(row, "visits_used") for row in passes),
        "pass_visits": len(visits),
        "pass_visit_party": sum(int_field(row, "party_size") for row in visits),
    }


def event_feedback_cells(events: list[Record], feedback: list[Record]) -> dict[str, object]:
    """Private events and visitor feedback dated in the period."""
    completed = [row for row in events if row["status"] == "completed"]
    ratings = [int_field(row, "rating") for row in feedback]
    return {
        "events": len(events),
        "events_by_status": count_by(events, "status"),
        "events_by_venue": count_by(events, "venue"),
        "guests": sum(int_field(row, "guests") for row in events),
        "hire_fee_cents": sum(int_field(row, "hire_fee_cents") for row in events),
        "completed_fee_cents": sum(int_field(row, "hire_fee_cents") for row in completed),
        "deposit_cents": sum(int_field(row, "deposit_cents") for row in events),
        "deposit_share_bp": ratio_bp_or_none(
            sum(int_field(row, "deposit_cents") for row in events),
            sum(int_field(row, "hire_fee_cents") for row in events),
        ),
        "feedback": len(feedback),
        "feedback_by_source": count_by(feedback, "source"),
        "rating_distribution": distribution(ratings),
        "mean_rating_x100": (sum(ratings) * 100 // len(ratings) if ratings else None),
        "would_return_bp": ratio_bp_or_none(
            sum(1 for row in feedback if row["would_return"]), len(feedback)
        ),
        "low_rating_codes": sorted(
            str(row["code"]) for row in feedback if int_field(row, "rating") <= 2
        ),
    }
