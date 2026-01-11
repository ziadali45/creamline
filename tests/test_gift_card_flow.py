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


def seed_flow(store: SeedStore) -> None:
    """Seed the June scenario: eight cards, eleven redemptions."""
    seed_gift_card(
        store,
        "card-old",
        initial_cents=10_000,
        sold_on="2026-04-10",
        expires_on="2026-12-31",
        purchaser="Ana",
    )
    seed_gift_card(
        store,
        "card-exp",
        initial_cents=5_000,
        sold_on="2026-05-02",
        expires_on="2026-06-15",
        purchaser="Ben",
    )
    seed_gift_card(
        store,
        "card-past",
        initial_cents=6_000,
        sold_on="2026-03-01",
        expires_on="2026-06-20",
        purchaser="Ana",
    )
    seed_gift_card(store, "card-prev", initial_cents=3_000, sold_on="2026-05-15", purchaser="Ben")
    seed_gift_card(
        store,
        "card-new1",
        initial_cents=2_500,
        sold_on="2026-06-01",
        expires_on="2027-06-01",
        purchaser="Ana",
    )
    seed_gift_card(store, "card-new2", initial_cents=7_500, sold_on="2026-06-12")
    seed_gift_card(
        store,
        "card-new3",
        initial_cents=20_000,
        sold_on="2026-06-30",
        expires_on="2026-07-15",
        purchaser="Cora",
    )
    seed_gift_card(store, "card-void", initial_cents=4_000, sold_on="2026-06-05", purchaser="Ana")
    seed_spend(
        store,
        "spend-old-may",
        redeemed_on="2026-05-05",
        amount_cents=3_000,
        till_reference="shop-1",
    )
    seed_spend(
        store, "spend-exp-may", card="card-exp", redeemed_on="2026-05-20", amount_cents=2_000
    )
    seed_spend(
        store,
        "spend-past-apr",
        card="card-past",
        redeemed_on="2026-04-01",
        amount_cents=1_000,
        till_reference="shop-1",
    )
    seed_spend(
        store,
        "spend-prev-may",
        card="card-prev",
        redeemed_on="2026-05-16",
        amount_cents=3_000,
        till_reference="market",
    )
    seed_spend(store, "spend-old-jun-a", amount_cents=2_500, till_reference="shop-1")
    seed_spend(store, "spend-exp-jun", card="card-exp", redeemed_on="2026-06-10")
    seed_spend(
        store,
        "spend-new1-jun",
        card="card-new1",
        redeemed_on="2026-06-01",
        amount_cents=2_500,
        till_reference="market",
    )
    seed_spend(
        store,
        "spend-new2-jun-a",
        card="card-new2",
        redeemed_on="2026-06-12",
        till_reference="shop-1",
    )
    seed_spend(
        store,
        "spend-old-jun-b",
        redeemed_on="2026-06-20",
        amount_cents=1_500,
        till_reference="shop-1",
    )
    seed_spend(
        store, "spend-new2-jun-b", card="card-new2", redeemed_on="2026-06-25", amount_cents=500
    )
    seed_spend(
        store, "spend-old-void", redeemed_on="2026-06-21", amount_cents=999, till_reference="shop-1"
    )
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
    assert set(report["gaps"]) == {
        "recipient",
        "purchaser_customer",
        "void_timing",
        "expiry_moved_on",
        "card_issue_cost_cents",
        "redemption_channel",
    }
    assert all(value is None for value in report["gaps"].values())
    assert "movement" in report["basis"]
    assert "residual" in report["basis"]["movement"]
