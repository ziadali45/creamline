"""Subscription flow edges: empty, residual, boundaries, leap clipping."""

from __future__ import annotations

from datetime import date

from conftest import SeedStore, dist, section
from test_market import seed_subscription
from test_market_club import seed_credit, seed_pause

from creamline.domain_subscription_flow import subscription_flow_report
from creamline.domain_subscription_sections import gift_cells


def test_empty_store_states_zeroes_and_none_gaps(seeded: SeedStore) -> None:
    subscription_flow_edges_result = subscription_flow_report(seeded, "2026-06")
    pauses = section(subscription_flow_edges_result, "pauses")
    assert pauses["pause_days"] == 0
    assert pauses["mean_pause_days"] is None
    assert pauses["clipped_days"] == dist(0, 0, None, None, None, None)
    assert pauses["largest_holder"] is None
    credits = section(subscription_flow_edges_result, "credits")
    assert credits["opening_cents"] == 0
    assert credits["closing_cents"] == 0
    assert credits["reconciles"] is True
    pressure = credits["pressure"]
    assert isinstance(pressure, dict)
    assert pressure["largest_holder"] is None
    cadence = section(subscription_flow_edges_result, "cadence")
    assert cadence["active_subscriptions"] == 0
    assert cadence["by_plan"] == {}
    boxes = section(subscription_flow_edges_result, "boxes")
    assert boxes["packed"] == 0
    assert boxes["value_per_unit_cents"] is None
    assert boxes["served_share_bp"] is None
    gifts = section(subscription_flow_edges_result, "gifts")
    assert gifts["overlapping"] == 0
    assert gifts["claim_pace_bp"] is None
    previous = section(subscription_flow_edges_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["pause_days_delta"] == 0


def test_future_credit_is_residual_and_past_expiry_is_pressure(
    seeded: SeedStore,
) -> None:
    seed_subscription(seeded, "sub-edge", next_box_on="2026-07-01")
    seed_credit(
        seeded,
        "cr-past-expiry",
        subscription="sub-edge",
        issued_on="2026-05-01",
        amount_cents=650,
        reason="missed_box",
        expires_on="2026-06-10",
    )
    seed_credit(
        seeded,
        "cr-future",
        subscription="sub-edge",
        issued_on="2026-07-02",
        amount_cents=275,
        reason="goodwill",
        expires_on="2027-07-02",
    )
    credits = section(subscription_flow_report(seeded, "2026-06"), "credits")
    assert credits["opening_cents"] == 650
    assert credits["issued_cents"] == 0
    assert credits["expected_closing_cents"] == 650
    assert credits["closing_cents"] == 925
    assert credits["residual_cents"] == 275
    assert credits["reconciles"] is False
    pressure = credits["pressure"]
    assert isinstance(pressure, dict)
    assert pressure["open_at_period_end"] == {
        "credits": 1,
        "cents": 650,
        "codes": ["cr-past-expiry"],
    }
    assert pressure["past_expiry_still_issued"]["codes"] == ["cr-past-expiry"]
    assert pressure["expiring_within_30d"]["credits"] == 0
    assert pressure["age_days"] == dist(1, 60, 60, 60, 60, 60)


def test_cadence_boundaries_at_period_end(seeded: SeedStore) -> None:
    seed_subscription(seeded, "sub-overdue", next_box_on="2026-06-29")
    seed_subscription(seeded, "sub-due-end", next_box_on="2026-06-30")
    seed_subscription(seeded, "sub-due-seven", next_box_on="2026-07-07")
    seed_subscription(seeded, "sub-due-eight", next_box_on="2026-07-08")
    seed_subscription(seeded, "sub-paused-status", next_box_on="2026-06-01")
    seeded.move("subscription", "sub-paused-status", "paused")
    seed_subscription(seeded, "sub-cancelled-status", next_box_on="2026-06-01")
    seeded.move("subscription", "sub-cancelled-status", "cancelled")
    cadence = section(subscription_flow_report(seeded, "2026-06"), "cadence")
    assert cadence["active_subscriptions"] == 4
    assert cadence["overdue_codes"] == ["sub-overdue"]
    assert cadence["overdue_days"] == dist(1, 1, 1, 1, 1, 1)
    assert cadence["due_within_7d_codes"] == ["sub-due-end", "sub-due-seven"]
    assert cadence["by_status"] == {"active": 4, "paused": 1, "cancelled": 1}


def test_leap_february_pause_clips_to_twenty_nine_days(seeded: SeedStore) -> None:
    seed_subscription(seeded, "sub-leap", started_on="2028-01-01", next_box_on="2028-03-15")
    seed_pause(
        seeded,
        "pause-leap",
        subscription="sub-leap",
        starts_on="2028-01-30",
        ends_on="2028-03-02",
        reason="holiday",
    )
    pauses = section(subscription_flow_report(seeded, "2028-02"), "pauses")
    assert pauses["pauses_touching"] == 1
    assert pauses["pause_days"] == 29
    assert pauses["starting_in_period"] == 0
    assert pauses["ending_in_period"] == 0
    assert pauses["clipped_days"] == dist(1, 29, 29, 29, 29, 29)


def test_gift_with_unknown_plan_keeps_boxes_without_value() -> None:
    gifts = gift_cells(
        [
            {
                "code": "gift-unknown-plan",
                "status": "active",
                "plan": "missing-plan",
                "starts_on": "2026-06-01",
                "expires_on": "2026-12-01",
                "boxes_total": 5,
                "boxes_claimed": 2,
            }
        ],
        {},
        date(2026, 6, 1),
        date(2026, 6, 30),
    )
    assert gifts["overlapping"] == 1
    assert gifts["unclaimed_boxes_open"] == 3
    assert gifts["unclaimed_value_cents"] == 0
    assert gifts["open_without_plan_price"] == 1
    assert gifts["claim_pace_bp"] == 4000
    assert gifts["expiry_buckets"] == {
        "at_or_before_period_end": 0,
        "within_30d_after_period_end": 0,
        "later_than_30d": 1,
    }
