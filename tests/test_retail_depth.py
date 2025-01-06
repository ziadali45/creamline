"""Retail depth: points ladder, promotion stacking, till tolerance."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seeder

from creamline.domain_retail_reports import (
    gift_card_ageing,
    loyalty_report,
    promotion_report,
    till_report,
)

seed_member = seeder(
    "loyalty_member",
    {"name": "Ana", "email": "ana@example.org", "joined_on": "2026-01-05"},
    code="ana",
)
seed_points = seeder(
    "loyalty_transaction",
    {
        "member": "ana",
        "transacted_on": "2026-06-10",
        "kind": "earn",
        "points": 120,
        "spend_cents": 12_050,
    },
    code="pts-1",
)
seed_promotion = seeder(
    "shop_promotion",
    {
        "name": "Summer cheddar week",
        "product_name": "Aged Cheddar 500g",
        "starts_on": "2026-06-15",
        "ends_on": "2026-06-21",
        "discount_bp": 1500,
        "minimum_spend_cents": 2000,
    },
    code="promo-1",
)
seed_till = seeder(
    "till_reconciliation",
    {
        "till": "shop-1",
        "business_on": "2026-06-13",
        "expected_cents": 85_000,
        "cash_cents": 30_000,
        "card_cents": 54_700,
    },
    code="till-1",
)


def test_loyalty_earn_rate_balance_and_tier_ladder(seeded: SeedStore) -> None:
    seed_member(seeded)
    with refuses("loyalty_earn_rate"):
        seed_points(seeded, "pts-wrong", points=121)
    seed_points(seeded)  # 12050c spend earns exactly 120 points
    member = seeded.get("loyalty_member", "ana")
    assert member["points_balance"] == 120 and member["tier"] == "bronze"
    with refuses("loyalty_insufficient_points"):
        seed_points(seeded, "pts-redeem", kind="redeem", points=-121, spend_cents=0)
    seed_points(seeded, "pts-big", points=900, spend_cents=90_000, transacted_on="2026-06-11")
    member = seeded.get("loyalty_member", "ana")
    assert member["points_balance"] == 1020 and member["tier"] == "gold"
    seed_points(
        seeded, "pts-spend", kind="redeem", points=-600, spend_cents=0, transacted_on="2026-06-12"
    )
    member = seeded.get("loyalty_member", "ana")
    assert member["points_balance"] == 420 and member["tier"] == "bronze"
    seeded.move("loyalty_transaction", "pts-spend", "void")
    member = seeded.get("loyalty_member", "ana")
    assert member["points_balance"] == 1020 and member["tier"] == "gold"
    with refuses("loyalty_adjust_note"):
        seed_points(seeded, "pts-adjust", kind="adjust", points=50, spend_cents=0)
    report = loyalty_report(seeded, date(2026, 6, 20))
    assert report["points_outstanding"] == 1020
    assert report["points_liability_cents"] == 1020
    assert report["earned_last_30d"] == 1020
    assert report["redeemed_last_30d"] == 0  # the redemption was voided
    assert report["top_members"][0]["code"] == "ana"  # type: ignore[index]


def test_promotion_overlap_same_product_only(seeded: SeedStore) -> None:
    seed_promotion(seeded)
    seeded.move("shop_promotion", "promo-1", "active")
    seed_promotion(seeded, "promo-2", starts_on="2026-06-20", ends_on="2026-06-27")
    with refuses("promotion_overlap"):
        seeded.move("shop_promotion", "promo-2", "active")
    seed_promotion(
        seeded,
        "promo-brie",
        product_name="Soft Brie 200g",
        starts_on="2026-06-15",
        ends_on="2026-06-21",
        discount_bp=2000,
    )
    seeded.move("shop_promotion", "promo-brie", "active")
    with refuses("promotion_window"):
        seed_promotion(seeded, "promo-bad", starts_on="2026-07-10", ends_on="2026-07-01")
    report = promotion_report(seeded, "2026-06")
    assert report["active_count"] == 2
    assert report["deepest_discount_bp"] == 2000
    assert report["promotions"][0]["code"] == "promo-brie"  # type: ignore[index]
    cheddar = next(p for p in report["promotions"] if p["code"] == "promo-1")  # type: ignore[union-attr]
    assert cheddar["days_in_period"] == 7


def test_till_variance_tolerance_and_duplicate_day(seeded: SeedStore) -> None:
    seed_till(seeded)  # counted 84700 against 85000 expected: -300, inside tolerance
    with refuses("till_variance_unexplained"):
        seed_till(seeded, "till-2", business_on="2026-06-14", cash_cents=20_000, card_cents=60_000)
    seed_till(
        seeded,
        "till-2",
        business_on="2026-06-14",
        cash_cents=20_000,
        card_cents=60_000,
        notes="Card terminal offline two hours; cash IOU logged",
    )
    with refuses("till_already_reconciled"):
        seed_till(seeded, "till-again")
    with refuses("segregation_of_duties"):
        seeded.move("till_reconciliation", "till-1", "approved", actor=MAKER)
    seeded.move("till_reconciliation", "till-1", "approved", actor=ADMIN)
    report = till_report(seeded, "2026-06")
    assert report["reconciliations"] == 2
    assert report["total_expected_cents"] == 170_000
    assert report["total_variance_cents"] == -300 - 5_000
    assert report["largest_shortage_cents"] == -5_000
    assert report["awaiting_approval"] == 1
    by_till = report["by_till"][0]  # type: ignore[index]
    assert by_till["days"] == 2 and by_till["variance_cents"] == -5_300
    first = report["rows"][0]  # type: ignore[index]
    assert first["cash_share_bp"] == 3542  # 30000/84700, half-up


def test_gift_card_ageing_buckets(seeded: SeedStore) -> None:
    seeded.make(
        "gift_card", "card-soon", initial_cents=5_000, sold_on="2026-01-01", expires_on="2026-07-01"
    )
    seeded.make(
        "gift_card",
        "card-later",
        initial_cents=8_000,
        sold_on="2026-01-01",
        expires_on="2027-06-01",
    )
    seeded.make("gift_card", "card-open", initial_cents=2_500, sold_on="2026-01-01")
    seeded.make(
        "gift_card_redemption",
        "spend-1",
        card="card-soon",
        redeemed_on="2026-06-01",
        amount_cents=1_500,
    )
    ageing = gift_card_ageing(seeded, date(2026, 6, 20))
    assert ageing["active_cards_with_balance"] == 3
    assert ageing["liability_cents"] == 3_500 + 8_000 + 2_500
    buckets = ageing["liability_by_expiry_cents"]
    assert buckets["within_30d"] == 3_500  # type: ignore[index]
    assert buckets["later"] == 8_000  # type: ignore[index]
    assert buckets["no_expiry"] == 2_500  # type: ignore[index]
    assert ageing["breakage_cents"] == 0
    assert ageing["average_balance_cents"] == 14_000 // 3


def test_retail_depth_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail.ok(
        "loyalty-member", "add", "--code", "ana", "--name", "Ana", "--joined-on", "2026-01-05"
    )
    retail.ok(
        "loyalty-transaction",
        "add",
        "--code",
        "pts-cli",
        "--member",
        "ana",
        "--transacted-on",
        "2026-06-10",
        "--kind",
        "earn",
        "--points",
        "55",
        "--spend-cents",
        "5500",
    )
    loyalty = retail.json("loyalty", "--on", "2026-06-20")
    assert loyalty["points_outstanding"] == 55
    assert loyalty["by_tier"] == [{"tier": "bronze", "members": 1, "points": 55}]
    assert retail.json("promotions", "2026-06")["active_count"] == 0
    assert retail.json("till-variance", "2026-06")["reconciliations"] == 0
    assert retail.json("gift-card-ageing", "--on", "2026-06-20")["liability_cents"] == 0
