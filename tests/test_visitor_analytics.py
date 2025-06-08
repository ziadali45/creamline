"""Visitor funnel analytics: conversion, revenue, guides, breakage."""

from __future__ import annotations

from conftest import Cli, SeedStore
from test_visitor_ops import seed_assignment, seed_guide, seed_incident, seed_pass, seed_visit
from test_visitors import seed_booking, seed_session, seed_tour_booking
from test_visitors_depth import seed_event, seed_feedback

from creamline.domain_visitor_analytics import visitor_funnel_report


def _visit(seeded: SeedStore, code: str, holder: str, on: str, party: int) -> None:
    seed_visit(seeded, code, **{"season_pass": holder}, visited_on=on, party_size=party)


def _pass(
    seeded: SeedStore,
    code: str,
    holder: str,
    valid_to: str,
    allowed: int,
    price: int,
    valid_from: str = "2026-01-01",
) -> None:
    fields = {
        "holder_name": holder,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "visits_allowed": allowed,
        "price_cents": price,
    }
    seed_pass(seeded, code, **fields)


def _ana_pass(seeded: SeedStore) -> None:
    _pass(seeded, "pass-a", "Ana", "2026-06-30", 10, 17_500)
    _visit(seeded, "visit-a1", "pass-a", "2026-06-05", 2)
    _visit(seeded, "visit-a2", "pass-a", "2026-06-12", 3)


def _june_visitors(seeded: SeedStore) -> None:
    tours = [
        ("tour-1", "Ana", "2026-06-13", 6, 1_500, ("checked_in", "completed")),
        ("tour-2", "Ben", "2026-06-14", 4, 2_000, ("checked_in",)),
        ("tour-3", "Cid", "2026-06-15", 2, 1_000, ("no_show",)),
        ("tour-4", "Dee", "2026-06-16", 3, 1_200, ()),
        ("tour-5", "Eli", "2026-06-17", 5, 900, ("cancelled",)),
    ]
    for code, name, on, party, price, moves in tours:
        seed_tour_booking(
            seeded,
            code,
            **{
                "visitor_name": name,
                "tour_on": on,
                "party_size": party,
                "price_cents_per_person": price,
            },
        )
        for move in moves:
            seeded.move("tour_booking", code, move)
    seed_session(seeded)
    for code, name, seats, move in [
        ("book-1", "Ana", 2, "attended"),
        ("book-2", "Ben", 3, "no_show"),
        ("book-3", "Cid", 1, "cancelled"),
    ]:
        seed_booking(seeded, code, visitor_name=name, seats=seats)
        seeded.move("tasting_booking", code, move)
    seed_event(seeded)
    seeded.move("private_event", "event-1", "confirmed")
    seeded.move("private_event", "event-1", "completed")
    seed_event(
        seeded,
        "event-2",
        **{
            "venue": "cave",
            "guests": 12,
            "hire_fee_cents": 40_000,
            "deposit_cents": 0,
            "event_on": "2026-06-21",
        },
    )
    seeded.move("private_event", "event-2", "confirmed")


def test_funnel_conversion_and_revenue_per_visitor(seeded: SeedStore) -> None:
    _june_visitors(seeded)
    report = visitor_funnel_report(seeded, "2026-06")
    tours, tastings = report["tours"], report["tastings"]
    assert tours["party_booked"] == 15
    assert tours["attended_visitors"] == 10
    assert tours["attendance_bp"] == 8_333
    assert tours["booked_revenue_cents"] == 22_600
    assert tours["mean_party_tenths"] == 50
    assert tours["cancelled_visitors"] == 5
    assert tastings["seats_no_show"] == 3
    assert tastings["seats_offered"] == 10
    assert tastings["seat_utilisation_bp"] == 5_000
    assert tastings["seats_attended"] == 2
    conversion = report["tasting_conversion"]
    assert conversion["matched_tour_parties"] == 1
    assert conversion["conversion_bp"] == 5_000
    assert conversion["aggregate_seats_per_tour_visitor_bp"] == 2_000
    revenue = report["revenue"]
    assert revenue["experience_revenue_cents"] == 82_000
    assert revenue["experience_visitors"] == 32
    assert revenue["revenue_per_visitor_cents"] == 2_562
    assert revenue["tour_cents_per_tour_visitor"] == 1_700
    assert revenue["event_cents_per_guest"] == 3_000
    assert tastings["sessions_held"] == 0
    assert tastings["mean_seats_attended_tenths"] == 20
    assert report["events"]["confirmed_pipeline_cents"] == 40_000


def test_guide_load_feedback_and_incident_rate(seeded: SeedStore) -> None:
    _june_visitors(seeded)
    seed_guide(seeded)
    seed_guide(
        seeded,
        "guide-noah",
        **{
            "name": "Noah",
            "languages": "english",
            "max_group_size": 10,
            "hourly_rate_cents": 2_400,
        },
    )
    seed_assignment(seeded)
    seeded.move("guide_assignment", "assign-1", "completed")
    seed_assignment(seeded, "assign-2", tour_on="2026-06-11", party_size=4, language="arabic")
    seed_assignment(seeded, "assign-3", tour_on="2026-06-12", party_size=2)
    seeded.move("guide_assignment", "assign-3", "cancelled")
    for code, source, rating, again in [
        ("fb-1", "tour", 5, 1),
        ("fb-2", "tour", 3, 0),
        ("fb-3", "tasting", 2, 0),
        ("fb-4", "tasting", 4, 1),
    ]:
        seed_feedback(
            seeded,
            code,
            **{
                "source": source,
                "rating": rating,
                "would_return": again,
                "comment": f"visit note {code}",
            },
        )
    seed_incident(seeded)
    seed_incident(
        seeded,
        "incident-2",
        **{
            "occurred_on": "2026-06-11",
            "location": "cave door",
            "kind": "lost_property",
            "severity": "minor",
            "description": "Umbrella left by the cave door",
        },
    )
    seeded.move("visitor_incident", "incident-2", "resolved")
    _ana_pass(seeded)
    report = visitor_funnel_report(seeded, "2026-06")
    mia = report["guides"]["rows"][0]
    assert mia["assigned_minutes"] == 180
    assert mia["assigned_hours_tenths"] == 30
    assert mia["available_minutes"] is None
    assert mia["utilisation_bp"] is None
    assert mia["guide_cost_cents"] == 9_000
    assert report["guides"]["active_without_assignments"] == ["guide-noah"]
    assert report["guides"]["cancelled_assignments"] == 1
    assert report["guides"]["mean_tours_per_guide_tenths"] == 20
    assert report["guides"]["guides_with_assignments"] == 1
    assert report["guides"]["total_visitors_led"] == 12
    overall = report["feedback"]["overall"]
    assert overall["rating_counts"] == {"1": 0, "2": 1, "3": 1, "4": 1, "5": 1}
    assert overall["mean_rating_tenths"] == 35
    assert overall["median_rating"] == 3
    assert overall["would_return"] == 2
    assert overall["low_share_bp"] == 2_500
    assert report["feedback"]["by_source"]["tour"]["median_rating"] == 4
    incidents = report["incidents"]
    assert incidents["visitor_denominator"] == 37
    assert incidents["per_1000_visitors_x100"] == 5_405
    assert incidents["bp_of_visitors"] == 541
    assert incidents["open"] == 1
    assert incidents["resolved"] == 1
    assert incidents["locations"] == ["cave door", "shop steps"]


def test_season_pass_breakage_against_median_ticket(seeded: SeedStore) -> None:
    _june_visitors(seeded)
    _ana_pass(seeded)
    _pass(seeded, "pass-b", "Ben", "2026-06-15", 4, 3_500)
    _visit(seeded, "visit-b1", "pass-b", "2026-05-10", 1)
    _visit(seeded, "visit-b2", "pass-b", "2026-05-20", 1)
    seeded.move("season_pass", "pass-b", "expired")
    _pass(seeded, "pass-c", "Cid", "2026-12-31", 6, 9_000, valid_from="2026-06-01")
    report = visitor_funnel_report(seeded, "2026-06")
    passes = report["season_passes"]
    assert passes["reference_ticket_cents"] == 1_750
    assert passes["expired_in_period"] == 2
    assert passes["below_break_even"] == 1
    assert passes["breakage_bp"] == 5_000
    assert passes["unused_value_cents"] == 15_750
    assert passes["visits_used_distribution"] == {"2": 2}
    assert passes["period_visits"] == 2
    assert passes["period_party_admitted"] == 5
    assert passes["active_passes"] == 2
    rows = {row["season_pass"]: row for row in passes["rows"]}
    assert rows["pass-a"]["break_even_visits"] == 10
    assert rows["pass-a"]["cost_per_used_visit_cents"] == 8_750
    assert rows["pass-b"]["below_break_even"] is False
    assert report["revenue"]["pass_sales_proxy_cents"] == 9_000


def test_visitor_funnel_cli(cli_admin: Cli) -> None:
    visitors = cli_admin.group("visitors")
    visitors.add(
        "tour-booking",
        "tour-cli",
        **{
            "visitor_name": "Fay",
            "tour_on": "2026-06-13",
            "starts_at": "09:00",
            "party_size": 3,
            "price_cents_per_person": 1_100,
        },
    )
    report = visitors.json("visitor-funnel", "2026-06")
    assert report["tours"]["bookings"] == 1
    assert report["tours"]["attended_visitors"] == 0
    assert report["revenue"]["revenue_per_visitor_cents"] is None
