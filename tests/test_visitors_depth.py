"""Visitors depth: venue capacity, feedback, freight per kg, duty variance."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder
from test_packaging import seed_lot
from test_visitors import seed_consignment

from creamline.domain_visitors_depth import (
    customs_register,
    events_report,
    feedback_report,
    freight_report,
)

seed_event = seeder(
    "private_event",
    {
        "host_name": "Ana",
        "event_on": "2026-06-20",
        "starts_at": "18:00",
        "ends_at": "21:00",
        "venue": "tasting_room",
        "guests": 20,
        "hire_fee_cents": 60_000,
        "deposit_cents": 20_000,
    },
    code="event-1",
)
seed_feedback = seeder(
    "visitor_feedback",
    {
        "visit_on": "2026-06-13",
        "source": "tour",
        "rating": 5,
        "would_return": 1,
        "comment": "The cave tour was superb",
    },
    code="fb-1",
)
seed_freight = seeder(
    "freight_booking",
    {
        "consignment": "exp-1",
        "carrier": "ColdChain Ltd",
        "mode": "road",
        "booked_on": "2026-06-10",
        "departs_on": "2026-06-15",
        "arrives_on": "2026-06-18",
        "freight_cost_cents": 25_000,
        "insurance_cents": 1_500,
    },
    code="freight-1",
)
seed_customs = seeder(
    "customs_declaration",
    {
        "consignment": "exp-1",
        "declaration_number": "GB-2026-001",
        "declared_on": "2026-06-14",
        "customs_value_cents": 85_000,
        "duty_bp": 1200,
        "duty_paid_cents": 10_200,
    },
    code="cus-1",
)


def test_event_capacity_overlap_and_deposit(seeded: SeedStore) -> None:
    seed_event(seeded)
    seeded.move("private_event", "event-1", "confirmed")
    with refuses("event_over_capacity"):
        seed_event(seeded, "event-big", venue="cave", guests=13, event_on="2026-06-21")
    with refuses("event_venue_overlap"):
        seed_event(seeded, "event-clash", starts_at="20:00", ends_at="22:00")
        seeded.move("private_event", "event-clash", "confirmed")
    with refuses("event_deposit_exceeds_fee"):
        seed_event(seeded, "event-deposit", event_on="2026-06-22", deposit_cents=60_001)
    with refuses("event_window"):
        seed_event(
            seeded, "event-window", event_on="2026-06-23", starts_at="21:00", ends_at="18:00"
        )
    seed_event(
        seeded, "event-cave", venue="cave", guests=12, hire_fee_cents=40_000, deposit_cents=40_000
    )
    seeded.move("private_event", "event-cave", "confirmed")
    report = events_report(seeded, "2026-06")
    assert report["confirmed_or_completed"] == 2
    assert report["hire_revenue_cents"] == 100_000
    assert report["deposits_held_cents"] == 60_000
    assert report["balance_due_cents"] == 40_000
    venues = {row["venue"]: row for row in report["by_venue"]}  # type: ignore[union-attr]
    assert venues["tasting_room"]["minutes"] == 180
    assert venues["cave"]["capacity"] == 12


def test_feedback_averages_and_low_ratings_named(seeded: SeedStore) -> None:
    seed_feedback(seeded)
    seed_feedback(seeded, "fb-2", rating=4, comment="Great cheese, cold cave")
    seed_feedback(
        seeded,
        "fb-3",
        source="tasting",
        rating=2,
        would_return=0,
        comment="Session started twenty minutes late",
    )
    seed_feedback(seeded, "fb-4", source="tasting", rating=5, visit_on="2026-06-14")
    seed_feedback(seeded, "fb-july", visit_on="2026-07-01", rating=1, would_return=0)
    report = feedback_report(seeded, "2026-06")
    assert report["responses"] == 4
    assert report["average_rating_tenths"] == 40  # (5+4+2+5)/4
    assert report["would_return_bp"] == 7500
    assert report["five_star_share_bp"] == 5000
    sources = {row["source"]: row for row in report["by_source"]}  # type: ignore[union-attr]
    assert sources["tour"]["average_rating_tenths"] == 45
    assert sources["tasting"]["average_rating_tenths"] == 35
    low = report["low_ratings"]
    assert [row["code"] for row in low] == ["fb-3"]  # type: ignore[union-attr]
    assert "twenty minutes late" in low[0]["comment"]  # type: ignore[index]


def test_freight_dates_and_cost_per_kilogram(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_lot(seeded, "lot-1", units=100)  # 500g units
    seeded.make("consignment_line", "line-1", consignment="exp-1", finished_lot="lot-1", units=100)
    seed_freight(seeded)
    with refuses("freight_dates"):
        seed_freight(seeded, "freight-early", departs_on="2026-06-09")
    with refuses("freight_dates"):
        seed_freight(seeded, "freight-late", arrives_on="2026-06-14")
    seeded.move("freight_booking", "freight-1", "in_transit")
    report = freight_report(seeded, "2026-06")
    assert report["bookings"] == 1
    assert report["manifest_weight_grams"] == 50_000
    assert report["freight_cents_per_kg"] == 500  # 25000c over 50kg
    assert report["average_transit_days_tenths"] == 30
    assert report["in_transit"] == 1
    modes = {row["mode"]: row for row in report["by_mode"]}  # type: ignore[union-attr]
    assert modes["road"]["insurance_cents"] == 1_500


def test_customs_duty_variance_and_held(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_customs(seeded)  # 85000 at 1200bp = 10200 expected, paid in full
    seed_customs(
        seeded,
        "cus-2",
        declaration_number="GB-2026-002",
        customs_value_cents=50_000,
        duty_bp=800,
        duty_paid_cents=3_500,
    )
    seeded.move("customs_declaration", "cus-2", "held")
    seeded.move("customs_declaration", "cus-1", "cleared")
    register = customs_register(seeded, date(2026, 6, 20))
    assert register["held_count"] == 1
    assert register["held_value_cents"] == 50_000
    assert register["cleared_count"] == 1
    assert register["total_expected_duty_cents"] == 10_200 + 4_000
    assert register["total_duty_paid_cents"] == 10_200 + 3_500
    assert register["total_variance_cents"] == -500
    rows = {row["code"]: row for row in register["declarations"]}  # type: ignore[union-attr]
    assert rows["cus-1"]["variance_cents"] == 0
    assert rows["cus-1"]["days_since_declared"] == 6
    seeded.move("customs_declaration", "cus-2", "cleared")
    assert customs_register(seeded, date(2026, 6, 20))["held_count"] == 0


def test_visitors_depth_cli(cli_admin: Cli) -> None:
    visitors = cli_admin.group("visitors")
    visitors.ok(
        "private-event",
        "add",
        "--code",
        "event-cli",
        "--host-name",
        "Ana",
        "--event-on",
        "2026-06-20",
        "--starts-at",
        "18:00",
        "--ends-at",
        "21:00",
        "--venue",
        "courtyard",
        "--guests",
        "45",
        "--hire-fee-cents",
        "90000",
        "--deposit-cents",
        "30000",
    )
    visitors.ok("private-event", "transition", "event-cli", "confirmed")
    events = visitors.json("events", "2026-06")
    assert events["hire_revenue_cents"] == 90_000
    assert events["balance_due_cents"] == 60_000
    visitors.ok(
        "visitor-feedback",
        "add",
        "--code",
        "fb-cli",
        "--visit-on",
        "2026-06-20",
        "--source",
        "event",
        "--rating",
        "5",
        "--would-return",
        "true",
    )
    assert visitors.json("feedback", "2026-06")["average_rating_tenths"] == 50
    assert visitors.json("freight", "2026-06")["bookings"] == 0
    assert visitors.json("customs", "--on", "2026-06-20")["held_count"] == 0
