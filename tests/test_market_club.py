"""Cheese-club depth: pauses, credits, substitutions, gift liability."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import Cli, SeedStore, refuses, seeder
from test_market import seed_subscription

from creamline.domain_market_reports import (
    credit_ledger,
    gift_liability,
    pause_calendar,
    substitution_report,
)

seed_pause = seeder(
    "subscription_pause",
    {
        "subscription": "sub-1",
        "starts_on": "2026-06-01",
        "ends_on": "2026-08-29",
        "reason": "holiday",
    },
    code="pause-1",
)
seed_credit = seeder(
    "subscription_credit",
    {
        "subscription": "sub-1",
        "issued_on": "2026-06-02",
        "amount_cents": 1500,
        "reason": "damaged_box",
        "expires_on": "2027-06-02",
    },
    code="credit-1",
)
seed_gift = seeder(
    "gift_subscription",
    {
        "plan": "club-monthly",
        "giver_name": "Ana",
        "recipient_name": "Ben",
        "starts_on": "2026-07-01",
        "expires_on": "2027-07-01",
        "boxes_total": 6,
        "boxes_claimed": 2,
    },
    code="gift-1",
)


def test_pause_overlap_and_window_refused(seeded: SeedStore) -> None:
    seed_subscription(seeded)
    seed_pause(seeded)
    with refuses("pause_overlap"):
        seed_pause(seeded, "pause-2", starts_on="2026-08-01", ends_on=None)
    with refuses("pause_window"):
        seed_pause(seeded, "pause-3", starts_on="2026-09-10", ends_on="2026-09-01")
    seed_pause(seeded, "pause-4", starts_on="2026-08-30", ends_on="2026-09-28", reason="budget")
    seeded.move("subscription_pause", "pause-4", "void")
    seed_pause(seeded, "pause-5", starts_on="2026-09-01", ends_on=None, reason="moving")


def test_pause_calendar_deferred_boxes(seeded: SeedStore) -> None:
    seed_subscription(seeded)  # monthly plan, 30-day interval
    seed_pause(seeded)  # 2026-06-01..2026-08-29 is 90 held days
    seed_subscription(seeded, "sub-2")
    seed_pause(
        seeded,
        "pause-soon",
        subscription="sub-2",
        starts_on="2026-06-25",
        ends_on="2026-07-24",
        reason="freezer_full",
    )
    report = pause_calendar(seeded, date(2026, 6, 15))
    assert report["holding_count"] == 1
    holding = report["holding_now"][0]  # type: ignore[index]
    assert holding["code"] == "pause-1"
    assert holding["deferred_boxes"] == 3
    assert [row["code"] for row in report["starting_within_30d"]] == ["pause-soon"]  # type: ignore[union-attr]
    assert report["by_reason"] == {"holiday": 1, "freezer_full": 1}
    assert report["open_ended_count"] == 0


def test_credit_redemption_deadline_and_ledger(seeded: SeedStore) -> None:
    seed_subscription(seeded)
    seed_credit(seeded)
    seed_credit(
        seeded,
        "credit-old",
        issued_on="2020-01-01",
        expires_on="2020-12-31",
        amount_cents=700,
        reason="missed_box",
    )
    with refuses("credit_expired"):
        seeded.move("subscription_credit", "credit-old", "redeemed")
    seeded.move("subscription_credit", "credit-old", "expired")
    with refuses("credit_not_expired"):
        seeded.move("subscription_credit", "credit-1", "expired")
    redeemed = seeded.move("subscription_credit", "credit-1", "redeemed")
    assert redeemed["redeemed_on"] == date.today().isoformat()
    soon = (date.today() + timedelta(days=10)).isoformat()
    seed_credit(seeded, "credit-soon", amount_cents=250, reason="goodwill", expires_on=soon)
    seed_credit(seeded, "credit-late", amount_cents=900, reason="referral", expires_on="2028-01-01")
    ledger = credit_ledger(seeded, date.today())
    assert ledger["outstanding_cents"] == 1150
    assert ledger["outstanding_by_reason_cents"] == {"goodwill": 250, "referral": 900}
    assert ledger["expiring_within_30d_cents"] == 250
    assert ledger["redeemed_cents"] == 1500
    assert ledger["redemption_rate_bp"] == 4478  # 1500/3350, half-up


def test_substitution_capacity_and_report(seeded: SeedStore) -> None:
    seed_subscription(seeded)
    seeded.make(
        "subscription_box",
        "box-1",
        subscription="sub-1",
        packed_on="2026-06-05",
        units=4,
        price_cents=4500,
    )
    seeded.make(
        "subscription_box",
        "box-2",
        subscription="sub-1",
        packed_on="2026-06-20",
        units=4,
        price_cents=4500,
    )
    swap = {
        "box": "box-1",
        "original_product": "Stilton",
        "substitute_product": "Cheddar",
        "reason": "out_of_stock",
        "units": 3,
    }
    seeded.make("box_substitution", "swap-1", **swap)
    with refuses("substitution_exceeds_box"):
        seeded.make("box_substitution", "swap-2", **{**swap, "units": 2})
    with refuses("substitution_same_product"):
        seeded.make(
            "box_substitution",
            "swap-3",
            box="box-2",
            original_product="Brie",
            substitute_product="brie",
            reason="preference",
            units=1,
        )
    seeded.make(
        "box_substitution",
        "swap-4",
        box="box-1",
        original_product="Brie",
        substitute_product="Camembert",
        reason="allergy",
        units=1,
    )
    report = substitution_report(seeded, "2026-06")
    assert report["boxes_packed"] == 2
    assert report["boxes_with_substitution"] == 1
    assert report["affected_share_bp"] == 5000
    assert report["units_by_reason"] == {"out_of_stock": 3, "allergy": 1}
    assert report["top_substitutes"] == [
        {"product": "Cheddar", "units": 3},
        {"product": "Camembert", "units": 1},
    ]
    empty = substitution_report(seeded, "2026-09")
    assert empty["affected_share_bp"] == 0 and empty["boxes_packed"] == 0


def test_gift_liability_and_claim_rules(seeded: SeedStore) -> None:
    seed_subscription(seeded)  # creates the 4500-cent monthly plan
    seed_gift(seeded)
    with refuses("gift_overclaimed"):
        seeded.update("gift_subscription", "gift-1", {"boxes_claimed": 7}, "mia")
    with refuses("gift_to_self"):
        seed_gift(seeded, "gift-self", recipient_name="ana")
    with refuses("gift_incomplete"):
        seeded.move("gift_subscription", "gift-1", "active")
        seeded.move("gift_subscription", "gift-1", "completed")
    with refuses("gift_not_expired"):
        seeded.move("gift_subscription", "gift-1", "expired")
    report = gift_liability(seeded, date(2026, 6, 20))
    assert report["open_gifts"] == 1
    assert report["unclaimed_boxes"] == 4
    assert report["liability_cents"] == 4 * 4500
    assert report["expiring_within_30d_cents"] == 0
    seeded.update("gift_subscription", "gift-1", {"boxes_claimed": 6}, "mia")
    assert seeded.move("gift_subscription", "gift-1", "completed")["status"] == "completed"
    assert gift_liability(seeded, date(2026, 6, 20))["liability_cents"] == 0


def test_club_cli_reports(cli_admin: Cli) -> None:
    market = cli_admin.group("market")
    for args in (
        (
            "subscription-plan",
            "add",
            "--code",
            "club-monthly",
            "--name",
            "Monthly Club",
            "--price-cents",
            "4500",
            "--interval-days",
            "30",
            "--units-per-box",
            "4",
        ),
        (
            "gift-subscription",
            "add",
            "--code",
            "gift-1",
            "--plan",
            "club-monthly",
            "--giver-name",
            "Ana",
            "--recipient-name",
            "Ben",
            "--starts-on",
            "2026-07-01",
            "--expires-on",
            "2027-07-01",
            "--boxes-total",
            "6",
            "--boxes-claimed",
            "2",
        ),
    ):
        market.ok(*args)
    liability = market.json("gift-liability", "--on", "2026-06-20")
    assert liability["liability_cents"] == 18_000
    assert market.json("credit-ledger", "--on", "2026-06-20")["outstanding_cents"] == 0
    assert market.json("pause-calendar", "--on", "2026-06-20")["holding_count"] == 0
    assert market.json("substitutions", "2026-06")["boxes_packed"] == 0
