"""Box margin analytics: exact figures by plan and empty period."""

from __future__ import annotations

from conftest import SeedStore
from test_commercial import seed_price
from test_fulfilment import seed_assignment, seed_line, seed_wave
from test_market import seed_subscription
from test_market_club import seed_box_substitution, seed_credit, seed_gift, seed_subscription_box
from test_packaging import seed_lot

from creamline.domain_subscription_analytics import box_margin_report


def _margin_boxes(seeded: SeedStore) -> None:
    seed_subscription(seeded, "sub-1")
    seed_subscription(seeded, "sub-2")
    seed_subscription(seeded, "sub-4")
    seeded.make(
        "subscription_plan",
        "fortnight",
        name="Fortnight Club",
        price_cents=2600,
        interval_days=14,
        units_per_box=2,
    )
    seed_subscription(seeded, "sub-3", plan="fortnight")
    seed_lot(seeded, "lot-1")
    seed_lot(seeded, "lot-2", product_name="Brie 300g", unit_price_cents=600)
    seed_price(seeded, "price-brie", product_name="Brie", channel="subscription", price_cents=700)
    seed_price(
        seeded, "price-cam", product_name="Camembert", channel="subscription", price_cents=950
    )
    seeded.move("price_entry", "price-brie", "active")
    seeded.move("price_entry", "price-cam", "active")
    seed_subscription_box(seeded, "box-0", packed_on="2026-05-05")
    seed_subscription_box(seeded, "box-1", packed_on="2026-06-05")
    seed_subscription_box(seeded, "box-2", subscription="sub-2", packed_on="2026-06-12")
    seed_subscription_box(
        seeded, "box-3", subscription="sub-3", packed_on="2026-06-20", units=2, price_cents=2600
    )
    seed_subscription_box(seeded, "box-4", packed_on="2026-06-25")
    seed_line(seeded, "line-1", lot="lot-1")
    seed_line(seeded, "line-2", product_name="Brie", unit_weight_grams=300, lot="lot-2")
    seed_line(seeded, "line-3", box="box-2", units=4, lot="lot-1")
    seed_line(
        seeded, "line-4", box="box-3", product_name="Brie", unit_weight_grams=300, lot="lot-2"
    )
    seed_line(seeded, "line-5", box="box-4", product_name="Mystery", units=1, unit_weight_grams=200)
    seed_line(seeded, "line-6", box="box-4", units=3, lot="lot-1")
    seed_box_substitution(seeded, "swap-1")
    seed_box_substitution(
        seeded,
        "swap-2",
        box="box-2",
        original_product="Cheddar",
        substitute_product="Mystery",
        reason="out_of_stock",
    )
    seed_credit(seeded, "credit-1", amount_cents=600, redeemed_on="2026-06-10")
    seed_credit(
        seeded,
        "credit-2",
        subscription="sub-3",
        amount_cents=300,
        issued_on="2026-06-15",
        redeemed_on="2026-06-21",
    )
    seeded.move("subscription_credit", "credit-1", "redeemed")
    seeded.move("subscription_credit", "credit-2", "redeemed")
    seed_gift(seeded, "gift-1", starts_on="2026-06-01")
    seed_gift(
        seeded,
        "gift-2",
        starts_on="2026-05-01",
        boxes_claimed=5,
        giver_name="Dan",
        recipient_name="Cleo",
    )
    seed_wave(seeded, "wave-1", capacity_boxes=10, planned_boxes=4, packed_boxes=3)
    seed_assignment(seeded, "assign-1", box="box-1")
    seed_assignment(seeded, "assign-2", subscription="sub-2", sequence=2)
    seed_assignment(seeded, "assign-3", subscription="sub-3", sequence=3)
    seed_assignment(seeded, "assign-4", subscription="sub-4", sequence=4)
    seeded.move("fulfilment_wave", "wave-1", "packing")
    seeded.move("wave_assignment", "assign-1", "packed")
    seeded.move("wave_assignment", "assign-1", "shipped")
    seeded.move("wave_assignment", "assign-2", "packed")
    seeded.update("wave_assignment", "assign-3", hold_reason="member away")
    seeded.move("wave_assignment", "assign-3", "held")


def test_box_margin_exact_figures(seeded: SeedStore) -> None:
    _margin_boxes(seeded)
    report = box_margin_report(seeded, "2026-06")
    assert report["boxes"] == 4
    club, fortnight = report["by_plan"]  # type: ignore[union-attr]
    assert club == {
        "plan": "club-monthly",
        "boxes": 3,
        "fully_valued_boxes": 2,
        "revenue_cents": 13_500,
        "content_value_cents": 6300,
        "margin_cents": 2700,
        "margin_bp": 3000,
        "margin_per_valued_box_cents": 1350,
        "substitution_delta_cents": 250,
        "credit_redeemed_cents": 600,
        "credit_per_box_cents": 200,
        "margin_after_credit_cents": 2100,
    }
    assert fortnight == {
        "plan": "fortnight",
        "boxes": 1,
        "fully_valued_boxes": 1,
        "revenue_cents": 2600,
        "content_value_cents": 1200,
        "margin_cents": 1400,
        "margin_bp": 5385,
        "margin_per_valued_box_cents": 1400,
        "substitution_delta_cents": 0,
        "credit_redeemed_cents": 300,
        "credit_per_box_cents": 300,
        "margin_after_credit_cents": 1100,
    }
    assert report["margin_distribution"] == {
        "count": 3,
        "total": 4100,
        "mean": 1366,
        "median": 1400,
        "min": 1100,
        "max": 1600,
        "q1": 1100,
        "q3": 1600,
    }
    worst = report["worst_margin_boxes"]  # type: ignore[assignment]
    assert [(row["code"], row["margin_cents"], row["margin_bp"]) for row in worst] == [  # type: ignore[union-attr]
        ("box-2", 1100, 2444),
        ("box-3", 1400, 5385),
        ("box-1", 1600, 3556),
    ]
    assert report["substitution_swaps"] == 2
    assert report["substitution_delta_cents"] == 250
    assert report["unvalued_substitution_swaps"] == 1
    assert report["credit_redeemed_cents"] == 900
    assert report["credit_per_box_cents"] == 225
    assert report["credit_without_period_box_cents"] == 0
    assert report["gift_boxes_claimed"] == 2
    assert report["gift_share_bp"] == 3333
    assert report["waves"] == 1
    assert report["wave_packed_boxes"] == 3
    assert report["packed_boxes_per_wave_tenths"] == 30
    assert report["wave_assignments"] == 4
    assert report["wave_assignment_completion_bp"] == 5000
    assert report["wave_held_assignments"] == 1
    assert report["wave_cost_per_box_cents"] is None
    assert report["boxes_not_fully_valued"] == 1
    assert report["unvalued_units"] == 1
    assert "no cost field" in str(report["content_value_basis"])


def test_box_margin_empty_period(seeded: SeedStore) -> None:
    report = box_margin_report(seeded, "2026-09")
    assert report["boxes"] == 0
    assert report["by_plan"] == []
    assert report["margin_distribution"]["count"] == 0  # type: ignore[index]
    assert report["margin_distribution"]["q1"] is None  # type: ignore[index]
    assert report["credit_per_box_cents"] == 0
    assert report["gift_share_bp"] is None
