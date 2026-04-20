"""Visitor flow: exact tour, tasting, pass, event, feedback figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_visitor_ops import seed_assignment, seed_guide, seed_pass, seed_visit
from test_visitors import seed_booking, seed_session, seed_tour_booking
from test_visitors_depth import seed_event, seed_feedback

from creamline.domain_visitor_flow import visitor_flow_report


def _visitor_scenario(seeded: SeedStore) -> None:
    seed_tour_booking(seeded, "tour-1", tour_on="2026-06-13", party_size=6)
    seeded.move("tour_booking", "tour-1", "checked_in")
    seeded.move("tour_booking", "tour-1", "completed")
    seed_tour_booking(
        seeded,
        "tour-2",
        visitor_name="Ben",
        tour_on="2026-06-14",
        starts_at="11:30",
        party_size=4,
        price_cents_per_person=1_200,
    )
    seeded.move("tour_booking", "tour-2", "no_show")
    seed_guide(seeded)
    seed_assignment(seeded, "assign-1", tour_on="2026-06-13", party_size=6)
    seed_session(seeded, "taste-1", session_on="2026-06-13", seats=10)
    seed_booking(seeded, "taste-book-1", session="taste-1", seats=7)
    seeded.move("tasting_session", "taste-1", "held")
    seeded.move("tasting_booking", "taste-book-1", "attended")
    seed_pass(seeded, "pass-1", valid_from="2026-06-01", price_cents=9_000)
    seed_visit(seeded, "visit-1", visited_on="2026-06-15", party_size=2)
    seed_event(seeded, "event-1", event_on="2026-06-20")
    seeded.move("private_event", "event-1", "confirmed")
    seeded.move("private_event", "event-1", "completed")
    seed_feedback(seeded, "fb-1", visit_on="2026-06-13", rating=5)
    seed_feedback(seeded, "fb-2", visit_on="2026-06-14", source="tasting", rating=2, would_return=0)


def test_visitor_flow_figures(seeded: SeedStore) -> None:
    _visitor_scenario(seeded)
    visitor_flow_result = visitor_flow_report(seeded, "2026-06")
    tours = section(visitor_flow_result, "tours")
    assert tours["bookings"] == 2
    assert tours["party_size"] == 10
    assert tours["attended_party"] == 6
    assert tours["attendance_bp"] == 6000
    assert tours["revenue_cents"] == 9_000
    assert tours["assignments"] == 1
    tastings = section(visitor_flow_result, "tastings_passes")
    assert tastings["sessions"] == 1
    assert tastings["attended_seats"] == 7
    assert tastings["passes_sold"] == 1
    assert tastings["pass_visit_party"] == 2
    events = section(visitor_flow_result, "events_feedback")
    assert events["completed_fee_cents"] == 60_000
    assert events["deposit_share_bp"] == 3333
    assert events["mean_rating_x100"] == 350
    assert events["low_rating_codes"] == ["fb-2"]
    cycle = section(visitor_flow_result, "cycle")
    assert cycle["visitors"] == 15
    gaps = section(visitor_flow_result, "gaps")
    assert gaps["tour_to_return_conversion_bp"] is None


def test_visitor_flow_cli(cli_admin: Cli) -> None:
    visitors = cli_admin.group("visitors")
    visitors.add(
        "tour-booking",
        "tour-cli",
        visitor_name="Ana",
        tour_on="2026-06-13",
        starts_at="10:00",
        party_size=5,
        price_cents_per_person=1_500,
    )
    visitor_flow_result = visitors.json("visitor-flow", "2026-06")
    assert visitor_flow_result["tours"]["bookings"] == 1
    assert visitor_flow_result["tours"]["party_size"] == 5
