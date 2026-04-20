"""Subscription flow: exact June figures for pauses, credits, cadence."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_market import seed_subscription
from test_market_club import seed_credit, seed_gift, seed_pause, seed_subscription_box

from creamline.domain_subscription_flow import subscription_flow_report


def _june_flow(seeded: SeedStore) -> None:
    seeded.make(
        "subscription_plan",
        "fortnight",
        name="Fortnight Flow",
        price_cents=2600,
        interval_days=14,
        units_per_box=2,
    )
    subscriptions = [
        ("sub-1", "club-monthly", "2026-04-01", "2026-06-20", 5),
        ("sub-2", "club-monthly", "2026-04-15", "2026-07-05", 3),
        ("sub-4", "club-monthly", "2026-05-20", "2026-06-01", 2),
        ("sub-6", "club-monthly", "2026-06-15", "2026-07-15", 0),
        ("sub-3", "fortnight", "2026-05-01", "2026-06-10", 7),
        ("sub-5", "fortnight", "2026-03-01", "2026-05-01", 9),
    ]
    for code, plan, started, next_box, sent in subscriptions:
        seed_subscription(
            seeded, code, plan=plan, started_on=started, next_box_on=next_box, boxes_sent=sent
        )
    pauses = [
        ("pause-1", "sub-3", "2026-05-20", "2026-07-10", "holiday"),
        ("pause-2", "sub-4", "2026-06-05", "2026-06-20", "budget"),
        ("pause-3", "sub-6", "2026-06-25", None, "moving"),
        ("pause-4", "sub-2", "2026-05-01", "2026-05-10", "holiday"),
        ("pause-5", "sub-5", "2026-06-02", "2026-06-09", "other"),
        ("pause-6", "sub-2", "2026-06-01", "2026-06-01", "freezer_full"),
    ]
    for code, sub, starts, ends, reason in pauses:
        seed_pause(seeded, code, subscription=sub, starts_on=starts, ends_on=ends, reason=reason)
    seeded.move("subscription_pause", "pause-5", "void")
    seeded.move("subscription", "sub-4", "paused")
    seeded.move("subscription", "sub-5", "cancelled")
    credits = [
        ("cr-open-before", "sub-1", "2026-05-10", 1000, "missed_box", "2026-07-20", None, None),
        (
            "cr-redeem-before",
            "sub-2",
            "2026-04-10",
            400,
            "goodwill",
            "2027-04-10",
            "2026-05-15",
            "redeemed",
        ),
        (
            "cr-redeem-june",
            "sub-2",
            "2026-05-20",
            700,
            "damaged_box",
            "2027-05-20",
            "2026-06-12",
            "redeemed",
        ),
        ("cr-expire-june", "sub-3", "2026-05-05", 500, "referral", "2026-06-18", None, "expired"),
        ("cr-issued-june", "sub-1", "2026-06-08", 900, "goodwill", "2026-07-15", None, None),
        (
            "cr-issued-redeemed-june",
            "sub-6",
            "2026-06-03",
            300,
            "missed_box",
            "2027-06-03",
            "2026-06-20",
            "redeemed",
        ),
        (
            "cr-expired-before",
            "sub-2",
            "2026-03-01",
            600,
            "referral",
            "2026-05-20",
            None,
            "expired",
        ),
        ("cr-void", "sub-4", "2026-06-11", 800, "damaged_box", "2026-12-11", None, "void"),
    ]
    for code, sub, issued, amount, reason, expires, redeemed, target in credits:
        seed_credit(
            seeded,
            code,
            subscription=sub,
            issued_on=issued,
            amount_cents=amount,
            reason=reason,
            expires_on=expires,
            redeemed_on=redeemed,
        )
        if target:
            seeded.move("subscription_credit", code, target)
    boxes = [
        ("box-1", "sub-1", "2026-06-05", 4, 4500, "shipped"),
        ("box-2", "sub-1", "2026-06-26", 4, 4500, None),
        ("box-3", "sub-2", "2026-06-12", 3, 4200, "collected"),
        ("box-4", "sub-3", "2026-06-20", 2, 2600, "shipped"),
        ("box-5", "sub-6", "2026-06-30", 5, 5000, None),
        ("box-may", "sub-2", "2026-05-12", 4, 4500, None),
    ]
    for code, sub, packed, units, price, target in boxes:
        seed_subscription_box(
            seeded, code, subscription=sub, packed_on=packed, units=units, price_cents=price
        )
        if target:
            seeded.move("subscription_box", code, target)
    gifts = [
        ("gift-1", "club-monthly", "Ana", "Ben", "2026-05-01", "2026-07-20", 6, 2, ()),
        (
            "gift-2",
            "fortnight",
            "Dan",
            "Cleo",
            "2026-06-01",
            "2026-12-01",
            4,
            4,
            ("active", "completed"),
        ),
        ("gift-3", "club-monthly", "Eve", "Fay", "2026-06-15", "2026-07-10", 3, 0, ("active",)),
        (
            "gift-4",
            "club-monthly",
            "Gus",
            "Hal",
            "2025-12-01",
            "2026-06-15",
            5,
            1,
            ("active", "expired"),
        ),
        ("gift-5", "fortnight", "Ivy", "Jay", "2026-07-01", "2027-01-01", 2, 0, ()),
        ("gift-6", "club-monthly", "Kim", "Lou", "2026-04-01", "2026-06-30", 2, 2, ()),
    ]
    for code, plan, giver, recipient, starts, expires, total, claimed, moves in gifts:
        seed_gift(
            seeded,
            code,
            plan=plan,
            giver_name=giver,
            recipient_name=recipient,
            starts_on=starts,
            expires_on=expires,
            boxes_total=total,
            boxes_claimed=claimed,
        )
        for target in moves:
            seeded.move("gift_subscription", code, target)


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
    subscription_flow_result = subscription_flow_report(seeded, "2026-06")
    boxes = section(subscription_flow_result, "boxes")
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
    gifts = section(subscription_flow_result, "gifts")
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
    subscription_flow_result = subscription_flow_report(seeded, "2026-06")
    assert subscription_flow_result["period"] == "2026-06"
    previous = section(subscription_flow_result, "previous")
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
    assert subscription_flow_result["gaps"] == {
        "cancelled_on": None,
        "pause_requested_on": None,
        "credit_spend_reference": None,
        "gift_claim_dates": None,
        "churn_reason": None,
    }
    basis = subscription_flow_result["basis"]
    assert isinstance(basis, dict)
    assert "clipped" in str(basis["pauses"])
    assert "void" in str(basis["credit_residual"])
