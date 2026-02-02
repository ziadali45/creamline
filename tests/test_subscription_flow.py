"""Subscription flow: exact June figures for pauses, credits, cadence."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_market import seed_subscription
from test_market_club import seed_credit, seed_gift, seed_pause, seed_subscription_box

from creamline.domain_subscription_flow import subscription_flow_report


def _june_flow(seeded: SeedStore) -> None:
    seed_subscription(
        seeded, "sub-1", started_on="2026-04-01", next_box_on="2026-06-20", boxes_sent=5
    )
    seed_subscription(
        seeded, "sub-2", started_on="2026-04-15", next_box_on="2026-07-05", boxes_sent=3
    )
    seed_subscription(
        seeded, "sub-4", started_on="2026-05-20", next_box_on="2026-06-01", boxes_sent=2
    )
    seed_subscription(
        seeded, "sub-6", started_on="2026-06-15", next_box_on="2026-07-15", boxes_sent=0
    )
    seeded.make(
        "subscription_plan",
        "fortnight",
        name="Fortnight Club",
        price_cents=2600,
        interval_days=14,
        units_per_box=2,
    )
    seed_subscription(
        seeded,
        "sub-3",
        plan="fortnight",
        started_on="2026-05-01",
        next_box_on="2026-06-10",
        boxes_sent=7,
    )
    seed_subscription(
        seeded,
        "sub-5",
        plan="fortnight",
        started_on="2026-03-01",
        next_box_on="2026-05-01",
        boxes_sent=9,
    )
    seed_pause(
        seeded,
        "pause-1",
        subscription="sub-3",
        starts_on="2026-05-20",
        ends_on="2026-07-10",
        reason="holiday",
    )
    seed_pause(
        seeded,
        "pause-2",
        subscription="sub-4",
        starts_on="2026-06-05",
        ends_on="2026-06-20",
        reason="budget",
    )
    seed_pause(
        seeded,
        "pause-3",
        subscription="sub-6",
        starts_on="2026-06-25",
        ends_on=None,
        reason="moving",
    )
    seed_pause(
        seeded,
        "pause-4",
        subscription="sub-2",
        starts_on="2026-05-01",
        ends_on="2026-05-10",
        reason="holiday",
    )
    seed_pause(
        seeded,
        "pause-5",
        subscription="sub-5",
        starts_on="2026-06-02",
        ends_on="2026-06-09",
        reason="other",
    )
    seeded.move("subscription_pause", "pause-5", "void")
    seed_pause(
        seeded,
        "pause-6",
        subscription="sub-2",
        starts_on="2026-06-01",
        ends_on="2026-06-01",
        reason="freezer_full",
    )
    seeded.move("subscription", "sub-4", "paused")
    seeded.move("subscription", "sub-5", "cancelled")
    seed_credit(
        seeded,
        "cr-open-before",
        subscription="sub-1",
        issued_on="2026-05-10",
        amount_cents=1000,
        reason="missed_box",
        expires_on="2026-07-20",
    )
    seed_credit(
        seeded,
        "cr-redeem-before",
        subscription="sub-2",
        issued_on="2026-04-10",
        amount_cents=400,
        reason="goodwill",
        expires_on="2027-04-10",
        redeemed_on="2026-05-15",
    )
    seeded.move("subscription_credit", "cr-redeem-before", "redeemed")
    seed_credit(
        seeded,
        "cr-redeem-june",
        subscription="sub-2",
        issued_on="2026-05-20",
        amount_cents=700,
        reason="damaged_box",
        expires_on="2027-05-20",
        redeemed_on="2026-06-12",
    )
    seeded.move("subscription_credit", "cr-redeem-june", "redeemed")
    seed_credit(
        seeded,
        "cr-expire-june",
        subscription="sub-3",
        issued_on="2026-05-05",
        amount_cents=500,
        reason="referral",
        expires_on="2026-06-18",
    )
    seeded.move("subscription_credit", "cr-expire-june", "expired")
    seed_credit(
        seeded,
        "cr-issued-june",
        subscription="sub-1",
        issued_on="2026-06-08",
        amount_cents=900,
        reason="goodwill",
        expires_on="2026-07-15",
    )
    seed_credit(
        seeded,
        "cr-issued-redeemed-june",
        subscription="sub-6",
        issued_on="2026-06-03",
        amount_cents=300,
        reason="missed_box",
        expires_on="2027-06-03",
        redeemed_on="2026-06-20",
    )
    seeded.move("subscription_credit", "cr-issued-redeemed-june", "redeemed")
    seed_credit(
        seeded,
        "cr-expired-before",
        subscription="sub-2",
        issued_on="2026-03-01",
        amount_cents=600,
        reason="referral",
        expires_on="2026-05-20",
    )
    seeded.move("subscription_credit", "cr-expired-before", "expired")
    seed_credit(
        seeded,
        "cr-void",
        subscription="sub-4",
        issued_on="2026-06-11",
        amount_cents=800,
        reason="damaged_box",
        expires_on="2026-12-11",
    )
    seeded.move("subscription_credit", "cr-void", "void")
    seed_subscription_box(seeded, "box-1", subscription="sub-1", packed_on="2026-06-05")
    seeded.move("subscription_box", "box-1", "shipped")
    seed_subscription_box(seeded, "box-2", subscription="sub-1", packed_on="2026-06-26")
    seed_subscription_box(
        seeded, "box-3", subscription="sub-2", packed_on="2026-06-12", units=3, price_cents=4200
    )
    seeded.move("subscription_box", "box-3", "collected")
    seed_subscription_box(
        seeded, "box-4", subscription="sub-3", packed_on="2026-06-20", units=2, price_cents=2600
    )
    seeded.move("subscription_box", "box-4", "shipped")
    seed_subscription_box(
        seeded, "box-5", subscription="sub-6", packed_on="2026-06-30", units=5, price_cents=5000
    )
    seed_subscription_box(seeded, "box-may", subscription="sub-2", packed_on="2026-05-12")
    seed_gift(
        seeded,
        "gift-1",
        starts_on="2026-05-01",
        expires_on="2026-07-20",
        boxes_total=6,
        boxes_claimed=2,
    )
    seed_gift(
        seeded,
        "gift-2",
        plan="fortnight",
        giver_name="Dan",
        recipient_name="Cleo",
        starts_on="2026-06-01",
        expires_on="2026-12-01",
        boxes_total=4,
        boxes_claimed=4,
    )
    seeded.move("gift_subscription", "gift-2", "active")
    seeded.move("gift_subscription", "gift-2", "completed")
    seed_gift(
        seeded,
        "gift-3",
        giver_name="Eve",
        recipient_name="Fay",
        starts_on="2026-06-15",
        expires_on="2026-07-10",
        boxes_total=3,
        boxes_claimed=0,
    )
    seeded.move("gift_subscription", "gift-3", "active")
    seed_gift(
        seeded,
        "gift-4",
        giver_name="Gus",
        recipient_name="Hal",
        starts_on="2025-12-01",
        expires_on="2026-06-15",
        boxes_total=5,
        boxes_claimed=1,
    )
    seeded.move("gift_subscription", "gift-4", "active")
    seeded.move("gift_subscription", "gift-4", "expired")
    seed_gift(
        seeded,
        "gift-5",
        plan="fortnight",
        giver_name="Ivy",
        recipient_name="Jay",
        starts_on="2026-07-01",
        expires_on="2027-01-01",
        boxes_total=2,
        boxes_claimed=0,
    )
    seed_gift(
        seeded,
        "gift-6",
        giver_name="Kim",
        recipient_name="Lou",
        starts_on="2026-04-01",
        expires_on="2026-06-30",
        boxes_total=2,
        boxes_claimed=2,
    )


def test_pause_days_are_clipped_to_the_period(seeded: SeedStore) -> None:
    _june_flow(seeded)
    pauses = section(subscription_flow_report(seeded, "2026-06"), "pauses")
    assert pauses["pauses_touching"] == 4
    assert pauses["pause_days"] == 53
    assert pauses["subscriptions_paused"] == 4
    assert pauses["mean_pause_days"] == 13
    assert pauses["clipped_days"] == dist(4, 53, 13, 11, 1, 30)
    assert pauses["open_ended_touching"] == 1
    assert pauses["starting_in_period"] == 3
    assert pauses["ending_in_period"] == 2
    assert pauses["void_beside"] == 1
    assert pauses["subscription_days"] == dist(4, 53, 13, 11, 1, 30)
    assert pauses["largest_holder"] == {
        "subscription": "sub-3",
        "pause_days": 30,
        "share_bp": 5660,
    }
    assert pauses["by_reason"] == {
        "holiday": {"pauses": 1, "pause_days": 30, "share_bp": 5660, "subscriptions": 1},
        "budget": {"pauses": 1, "pause_days": 16, "share_bp": 3019, "subscriptions": 1},
        "moving": {"pauses": 1, "pause_days": 6, "share_bp": 1132, "subscriptions": 1},
        "freezer_full": {"pauses": 1, "pause_days": 1, "share_bp": 189, "subscriptions": 1},
    }


def test_credit_liability_reconciles_by_dated_movement(seeded: SeedStore) -> None:
    _june_flow(seeded)
    credits = section(subscription_flow_report(seeded, "2026-06"), "credits")
    assert credits["opening_cents"] == 2200
    assert credits["opening_credits"] == 3
    assert credits["issued_cents"] == 1200
    assert credits["issued_credits"] == 2
    assert credits["redeemed_cents"] == 1000
    assert credits["redeemed_credits"] == 2
    assert credits["expired_cents"] == 500
    assert credits["expired_credits"] == 1
    assert credits["expected_closing_cents"] == 1900
    assert credits["closing_cents"] == 1900
    assert credits["residual_cents"] == 0
    assert credits["reconciles"] is True
    assert credits["void_beside_cents"] == 800
    assert credits["issued_before_still_open"] == 1
    by_reason = credits["by_reason"]
    assert isinstance(by_reason, dict)
    assert by_reason["missed_box"]["net_cents"] == 0
    assert by_reason["damaged_box"]["net_cents"] == -700
    assert by_reason["referral"]["net_cents"] == -500
    assert by_reason["goodwill"]["net_cents"] == 900
    pressure = credits["pressure"]
    assert isinstance(pressure, dict)
    assert pressure["open_at_period_end"] == {
        "credits": 2,
        "cents": 1900,
        "codes": ["cr-issued-june", "cr-open-before"],
    }
    assert pressure["past_expiry_still_issued"]["credits"] == 0
    assert pressure["expiring_within_30d"]["cents"] == 1900
    assert pressure["expiring_later"]["credits"] == 0
    assert pressure["age_days"] == dist(2, 73, 36, 36, 22, 51)
    assert pressure["redemption_lag_days"] == dist(2, 40, 20, 20, 17, 23)
    assert pressure["expiry_wait_days"] == dist(1, 44, 44, 44, 44, 44)
    assert pressure["largest_holder"] == {
        "subscription": "sub-1",
        "cents": 1900,
        "share_bp": 10000,
    }


def test_cadence_at_period_end_respects_covering_pauses(seeded: SeedStore) -> None:
    _june_flow(seeded)
    cadence = section(subscription_flow_report(seeded, "2026-06"), "cadence")
    assert cadence["active_subscriptions"] == 4
    assert cadence["paused_at_period_end"] == 2
    assert cadence["overdue_codes"] == ["sub-1"]
    assert cadence["overdue_days"] == dist(1, 10, 10, 10, 10, 10)
    assert cadence["due_within_7d_codes"] == ["sub-2"]
    assert cadence["by_status"] == {"active": 4, "paused": 1, "cancelled": 1}
    assert cadence["boxes_sent_total"] == 26
    by_plan = cadence["by_plan"]
    assert isinstance(by_plan, dict)
    assert by_plan["club-monthly"] == {
        "subscriptions": 4,
        "by_status": {"active": 3, "paused": 1},
        "active": 3,
        "overdue": 1,
        "overdue_share_bp": 3333,
        "due_within_7d": 1,
        "paused_at_period_end": 1,
        "boxes_sent": 10,
    }
    assert by_plan["fortnight"] == {
        "subscriptions": 2,
        "by_status": {"active": 1, "cancelled": 1},
        "active": 1,
        "overdue": 0,
        "overdue_share_bp": 0,
        "due_within_7d": 0,
        "paused_at_period_end": 1,
        "boxes_sent": 16,
    }


def test_boxes_and_gifts_state_period_flow(seeded: SeedStore) -> None:
    _june_flow(seeded)
    report = subscription_flow_report(seeded, "2026-06")
    boxes = section(report, "boxes")
    assert boxes["packed"] == 5
    assert boxes["by_status"] == {"shipped": 2, "packed": 2, "collected": 1}
    assert boxes["units"] == 18
    assert boxes["value_cents"] == 20800
    assert boxes["subscriptions_served"] == 4
    assert boxes["repeat_subscriptions"] == ["sub-1"]
    assert boxes["units_distribution"] == dist(5, 18, 3, 4, 2, 5)
    assert boxes["price_distribution_cents"] == dist(5, 20800, 4160, 4500, 2600, 5000)
    assert boxes["value_per_unit_cents"] == 1155
    assert boxes["served_share_bp"] == 6667
    assert boxes["by_weekday"] == {"friday": 3, "saturday": 1, "tuesday": 1}
    gifts = section(report, "gifts")
    assert gifts["overlapping"] == 5
    assert gifts["open_gifts"] == 3
    assert gifts["boxes_claimed"] == 9
    assert gifts["boxes_total"] == 20
    assert gifts["claim_pace_bp"] == 4500
    assert gifts["unclaimed_boxes_open"] == 7
    assert gifts["unclaimed_value_cents"] == 31500
    assert gifts["open_without_plan_price"] == 0
    assert gifts["expiring_within_30d_codes"] == ["gift-1", "gift-3"]
    assert gifts["fully_claimed_codes"] == ["gift-2", "gift-6"]
    assert gifts["untouched_codes"] == ["gift-3"]
    assert gifts["by_status"] == {
        "purchased": 2,
        "completed": 1,
        "active": 1,
        "expired": 1,
    }
    assert gifts["expiry_buckets"] == {
        "at_or_before_period_end": 1,
        "within_30d_after_period_end": 2,
        "later_than_30d": 0,
    }
    assert gifts["claim_pace_distribution_bp"] == dist(5, 25333, 5066, 3333, 0, 10000)
    assert gifts["unclaimed_distribution"] == dist(3, 7, 2, 3, 0, 4)


def test_previous_period_and_gaps_are_stated(seeded: SeedStore) -> None:
    _june_flow(seeded)
    report = subscription_flow_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    previous = section(report, "previous")
    assert previous == {
        "period": "2026-05",
        "pause_days": 22,
        "pauses_touching": 2,
        "issued_cents": 2200,
        "redeemed_cents": 400,
        "expected_closing_cents": 2200,
        "pause_days_delta": 31,
        "issued_delta_cents": -1000,
        "closing_delta_cents": -300,
    }
    assert report["gaps"] == {
        "cancelled_on": None,
        "pause_requested_on": None,
        "credit_spend_reference": None,
        "gift_claim_dates": None,
        "churn_reason": None,
    }
    basis = report["basis"]
    assert isinstance(basis, dict)
    assert "clipped" in str(basis["pauses"])
    assert "void" in str(basis["credit_residual"])
