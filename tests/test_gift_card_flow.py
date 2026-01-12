"""Gift-card period flow: issuance, redemption, liability movement.

Scenario period 2026-06, previous 2026-05. Live cards: card-old
10000 sold April, card-exp 5000 sold May expiring 15 June,
card-past 6000 sold March expiring 20 June still active, card-prev
3000 sold and fully spent in May, and June sales card-new1 2500,
card-new2 7500, card-new3 20000, with card-void 4000 void beside.
Recorded June redemptions total 9000 over six events on four cards;
a void 999 redemption sits beside. Opening liability 15000 plus
issued 30000 less redeemed 9000 less forfeited 2000 closes at
34000 with no residual. Figures hand-computed from the seeds.
"""

from __future__ import annotations

from conftest import SeedStore, seeder
from test_retail_depth import seed_gift_card

from creamline.domain_gift_card_analytics import gift_card_flow_report

seed_spend = seeder(
    "gift_card_redemption",
    {"card": "card-old", "redeemed_on": "2026-06-03", "amount_cents": 1_000},
)


# code, initial cents, sold_on, expires_on, purchaser
CARDS = (
    ("card-old", 10_000, "2026-04-10", "2026-12-31", "Ana"),
    ("card-exp", 5_000, "2026-05-02", "2026-06-15", "Ben"),
    ("card-past", 6_000, "2026-03-01", "2026-06-20", "Ana"),
    ("card-prev", 3_000, "2026-05-15", None, "Ben"),
    ("card-new1", 2_500, "2026-06-01", "2027-06-01", "Ana"),
    ("card-new2", 7_500, "2026-06-12", None, None),
    ("card-new3", 20_000, "2026-06-30", "2026-07-15", "Cora"),
    ("card-void", 4_000, "2026-06-05", None, "Ana"),
)

# code, card, redeemed_on, amount cents, till reference
SPENDS = (
    ("spend-old-may", "card-old", "2026-05-05", 3_000, "shop-1"),
    ("spend-exp-may", "card-exp", "2026-05-20", 2_000, None),
    ("spend-past-apr", "card-past", "2026-04-01", 1_000, "shop-1"),
    ("spend-prev-may", "card-prev", "2026-05-16", 3_000, "market"),
    ("spend-old-jun-a", "card-old", "2026-06-03", 2_500, "shop-1"),
    ("spend-exp-jun", "card-exp", "2026-06-10", 1_000, None),
    ("spend-new1-jun", "card-new1", "2026-06-01", 2_500, "market"),
    ("spend-new2-jun-a", "card-new2", "2026-06-12", 1_000, "shop-1"),
    ("spend-old-jun-b", "card-old", "2026-06-20", 1_500, "shop-1"),
    ("spend-new2-jun-b", "card-new2", "2026-06-25", 500, None),
    ("spend-old-void", "card-old", "2026-06-21", 999, "shop-1"),
)


def seed_flow(store: SeedStore) -> None:
    """Seed the June scenario: eight cards, eleven redemptions."""
    for code, initial, sold, expires, purchaser in CARDS:
        fields = {"initial_cents": initial, "sold_on": sold}
        if expires is not None:
            fields["expires_on"] = expires
        if purchaser is not None:
            fields["purchaser"] = purchaser
        seed_gift_card(store, code, **fields)
    for code, card, redeemed, amount, till in SPENDS:
        fields = {"card": card, "redeemed_on": redeemed, "amount_cents": amount}
        if till is not None:
            fields["till_reference"] = till
        seed_spend(store, code, **fields)
    store.move("gift_card_redemption", "spend-old-void", "void")
    store.move("gift_card", "card-exp", "expired")
    store.move("gift_card", "card-void", "void")


def test_issued_cohort_and_void_beside(seeded: SeedStore) -> None:
    seed_flow(seeded)
    issued = gift_card_flow_report(seeded, "2026-06")["issued"]
    assert issued["cards"] == 3
    assert issued["issued_cents"] == 30_000
    assert issued["initial_cents"] == {
        "count": 3,
        "total": 30_000,
        "mean": 10_000,
        "median": 7_500,
        "min": 2_500,
        "max": 20_000,
    }
    assert issued["by_status"] == {"active": 2, "redeemed": 1}
    assert issued["with_expiry"] == 2
    assert issued["without_expiry"] == 1
    assert issued["void_beside_cards"] == 1
    assert issued["void_beside_cents"] == 4_000
    assert issued["void_beside_codes"] == ["card-void"]


def test_redemption_flow_completing_first_and_repeat(seeded: SeedStore) -> None:
    seed_flow(seeded)
    flow = gift_card_flow_report(seeded, "2026-06")["redemptions"]
    assert flow["events"] == 6
    assert flow["redeemed_cents"] == 9_000
    assert flow["distinct_cards"] == 4
    assert flow["amount_cents"] == {
        "count": 6,
        "total": 9_000,
        "mean": 1_500,
        "median": 1_250,
        "min": 500,
        "max": 2_500,
    }
    assert flow["mean_per_card_cents"] == 2_250
    assert flow["completing_events"] == 1
    assert flow["completing_cents"] == 2_500
    assert flow["partial_events"] == 5
    assert flow["partial_cents"] == 6_500
    assert flow["first_redemption_cards"] == 2
    assert flow["first_redemption_lag_days"] == {
        "count": 2,
        "total": 0,
        "mean": 0,
        "median": 0,
        "min": 0,
        "max": 0,
    }
    assert flow["repeat_cards"] == ["card-new2", "card-old"]
    assert flow["redeemed_share_of_issued_bp"] == 3_000
    assert flow["void_beside_events"] == 1
    assert flow["void_beside_cents"] == 999
    assert flow["on_void_card_events"] == 0
    assert flow["on_unknown_card_events"] == 0


def test_liability_movement_reconciles(seeded: SeedStore) -> None:
    seed_flow(seeded)
    movement = gift_card_flow_report(seeded, "2026-06")["movement"]
    assert movement == {
        "opening_cents": 15_000,
        "issued_cents": 30_000,
        "redeemed_cents": 9_000,
        "forfeited_cents": 2_000,
        "expected_closing_cents": 34_000,
        "closing_cents": 34_000,
        "residual_cents": 0,
        "reconciles": True,
        "outstanding_cards": 4,
    }
    # Balance cache agrees with the derived closing on card-old:
    # 10000 less May 3000 and June 2500 + 1500, void 999 restored.
    assert seeded.get("gift_card", "card-old")["balance_cents"] == 3_000


def test_expiry_cohort_active_past_expiry_stands(seeded: SeedStore) -> None:
    seed_flow(seeded)
    expiry = gift_card_flow_report(seeded, "2026-06")["expiry"]
    assert expiry["cards"] == 2
    assert expiry["initial_cents"] == 11_000
    assert expiry["by_status"] == {"active": 1, "expired": 1}
    assert expiry["expired_cards"] == 1
    assert expiry["forfeited_cents"] == 2_000
    assert expiry["active_past_expiry_codes"] == ["card-past"]
    assert expiry["active_past_expiry_cents"] == 5_000
    assert expiry["redeemed_share_bp"] == 3_636
    assert expiry["expired_without_expiry_codes"] == []


def test_previous_period_deltas(seeded: SeedStore) -> None:
    seed_flow(seeded)
    previous = gift_card_flow_report(seeded, "2026-06")["previous"]
    assert previous == {
        "period": "2026-05",
        "issued_cards": 2,
        "issued_cents": 8_000,
        "redemption_events": 3,
        "redeemed_cents": 8_000,
        "closing_cents": 15_000,
        "issued_delta_cents": 22_000,
        "redeemed_delta_cents": 1_000,
        "closing_delta_cents": 19_000,
    }


def test_integrity_clean_and_envelope_shape(seeded: SeedStore) -> None:
    seed_flow(seeded)
    report = gift_card_flow_report(seeded, "2026-06")
    assert report["integrity"] == {
        "balance_mismatch_codes": [],
        "balance_drift_cents": 0,
        "over_redeemed_codes": [],
        "redemptions_before_sale_events": 0,
        "redemptions_before_sale_cents": 0,
        "redemptions_after_expiry_events": 0,
        "redemptions_after_expiry_cents": 0,
    }
    assert list(report) == [
        "period",
        "basis",
        "issued",
        "redemptions",
        "movement",
        "expiry",
        "integrity",
        "cells",
        "previous",
        "gaps",
    ]
    named_gaps = "recipient purchaser_customer void_timing expiry_moved_on"
    named_gaps += " card_issue_cost_cents redemption_channel"
    assert sorted(report["gaps"]) == sorted(named_gaps.split())
    assert all(value is None for value in report["gaps"].values())
    assert "movement" in report["basis"]
    assert "residual" in report["basis"]["movement"]


def test_first_redemption_lag_distribution(seeded: SeedStore) -> None:
    # First spends land 10, 40, and 0 days after sale respectively.
    seed_gift_card(seeded, "card-lag1", initial_cents=4_000, sold_on="2026-05-22")
    seed_gift_card(seeded, "card-lag2", initial_cents=6_000, sold_on="2026-04-27")
    seed_gift_card(seeded, "card-lag3", initial_cents=2_000, sold_on="2026-06-05")
    seed_spend(seeded, "spend-lag1", card="card-lag1", redeemed_on="2026-06-01", amount_cents=1_000)
    seed_spend(seeded, "spend-lag2", card="card-lag2", redeemed_on="2026-06-06", amount_cents=2_000)
    seed_spend(seeded, "spend-lag3", card="card-lag3", redeemed_on="2026-06-05", amount_cents=500)
    flow = gift_card_flow_report(seeded, "2026-06")["redemptions"]
    assert flow["events"] == 3
    assert flow["redeemed_cents"] == 3_500
    assert flow["first_redemption_cards"] == 3
    assert flow["first_redemption_lag_days"] == {
        "count": 3,
        "total": 50,
        "mean": 16,
        "median": 10,
        "min": 0,
        "max": 40,
    }
    assert flow["completing_events"] == 0
    assert flow["repeat_cards"] == []


def test_completing_spend_by_instalments(seeded: SeedStore) -> None:
    seed_gift_card(seeded, "card-cross", initial_cents=5_000, sold_on="2026-06-01")
    seed_spend(
        seeded, "spend-cross-a", card="card-cross", redeemed_on="2026-06-02", amount_cents=2_000
    )
    seed_spend(
        seeded, "spend-cross-b", card="card-cross", redeemed_on="2026-06-03", amount_cents=2_000
    )
    seed_spend(
        seeded, "spend-cross-c", card="card-cross", redeemed_on="2026-06-04", amount_cents=1_000
    )
    flow = gift_card_flow_report(seeded, "2026-06")["redemptions"]
    # Only the third instalment reaches the 5000 initial value.
    assert flow["completing_events"] == 1
    assert flow["completing_cents"] == 1_000
    assert flow["partial_events"] == 2
    assert flow["partial_cents"] == 4_000
    assert flow["repeat_cards"] == ["card-cross"]
    assert flow["first_redemption_lag_days"]["median"] == 1
    assert seeded.get("gift_card", "card-cross")["status"] == "redeemed"


def test_denomination_band_boundaries(seeded: SeedStore) -> None:
    for index, initial in enumerate((2_500, 2_501, 5_000, 5_001, 10_000, 10_001)):
        seed_gift_card(seeded, f"card-band{index}", initial_cents=initial, sold_on="2026-06-10")
    bands = gift_card_flow_report(seeded, "2026-06")["cells"]["denomination"]
    assert bands["up_to_2500"]["cards"] == 1
    assert bands["up_to_2500"]["issued_cents"] == 2_500
    assert bands["2501_5000"]["cards"] == 2
    assert bands["2501_5000"]["issued_cents"] == 7_501
    assert bands["5001_10000"]["cards"] == 2
    assert bands["5001_10000"]["issued_cents"] == 15_001
    assert bands["over_10000"]["cards"] == 1
    assert bands["over_10000"]["issued_cents"] == 10_001


def test_blank_purchaser_and_till_are_unstated(seeded: SeedStore) -> None:
    seed_gift_card(seeded, "card-blank", initial_cents=3_000, sold_on="2026-06-08", purchaser="  ")
    seed_spend(
        seeded,
        "spend-blank",
        card="card-blank",
        redeemed_on="2026-06-09",
        amount_cents=700,
        till_reference=" ",
    )
    cells = gift_card_flow_report(seeded, "2026-06")["cells"]
    assert cells["purchaser"]["stated_purchasers"] == 0
    assert cells["purchaser"]["unstated_cards"] == 1
    assert cells["purchaser"]["unstated_cents"] == 3_000
    assert cells["purchaser"]["top_purchaser"] is None
    assert cells["till"]["stated_tills"] == 0
    assert cells["till"]["unstated_events"] == 1
    assert cells["till"]["unstated_cents"] == 700
    assert cells["till"]["top_till"] is None
