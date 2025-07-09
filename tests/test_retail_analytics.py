"""Retail analytics: loyalty liability, breakage, gift-card dormancy."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore
from test_retail_depth import seed_gift_card, seed_member, seed_points

from creamline.domain_retail_analytics import loyalty_liability_report

TODAY = date(2026, 6, 20)


def _earn(store: SeedStore, code: str, member: str, on: str, points: int, spend: int) -> None:
    seed_points(
        store, code, member=member, transacted_on=on, kind="earn", points=points, spend_cents=spend
    )


def _move(store: SeedStore, code: str, member: str, on: str, kind: str, points: int) -> None:
    seed_points(
        store,
        code,
        member=member,
        transacted_on=on,
        kind=kind,
        points=points,
        spend_cents=0,
        note="goodwill" if kind == "adjust" else None,
    )


def _seed_members(store: SeedStore) -> None:
    seed_member(store)  # ana, joined 2026-01-05
    seed_member(store, "ben", name="Ben", email="ben@example.org", joined_on="2025-01-10")
    seed_member(store, "cy", name="Cy", email="cy@example.org", joined_on="2026-03-01")
    seed_member(store, "dee", name="Dee", email="dee@example.org", joined_on="2024-06-01")
    seed_member(store, "eli", name="Eli", email="eli@example.org", joined_on="2026-02-14")
    _earn(store, "ana-old", "ana", "2025-07-01", 600, 60_000)
    _earn(store, "ana-new", "ana", "2026-06-10", 120, 12_050)
    _move(store, "ana-burn", "ana", "2026-06-12", "redeem", -200)
    _earn(store, "ben-earn", "ben", "2025-08-15", 300, 30_000)
    _move(store, "ben-expire", "ben", "2025-12-01", "expire", -60)
    _move(store, "ben-burn", "ben", "2025-12-10", "redeem", -40)
    _earn(store, "cy-earn", "cy", "2026-05-01", 50, 5_050)
    _move(store, "cy-adjust", "cy", "2026-05-02", "adjust", 10)
    _earn(store, "eli-earn", "eli", "2026-04-01", 80, 8_000)
    store.move("loyalty_member", "eli", "suspended")


def test_loyalty_liability_tiers_concentration_and_dormancy(seeded: SeedStore) -> None:
    _seed_members(seeded)
    loyalty = loyalty_liability_report(seeded, TODAY)["loyalty"]
    assert loyalty["active_members"] == 4
    assert loyalty["members_by_status"] == {"active": 4, "suspended": 1, "closed": 0}
    assert loyalty["points_outstanding"] == 520 + 200 + 60
    assert loyalty["liability_cents"] == 780  # one cent per point
    assert loyalty["non_active_points"] == 80  # eli, suspended
    assert loyalty["zero_balance_members"] == 1  # dee never moved
    tiers = {row["tier"]: row for row in loyalty["by_tier"]}
    assert tiers["bronze"]["members"] == 3 and tiers["bronze"]["points"] == 260
    assert tiers["bronze"]["points_share_bp"] == 3333
    assert tiers["silver"]["points"] == 520 and tiers["silver"]["mean_points"] == 520
    assert tiers["gold"]["members"] == 0 and tiers["gold"]["mean_points"] is None
    assert loyalty["concentration_bp"] == {"top_1": 6667, "top_5": 10_000, "top_10": 10_000}
    assert loyalty["dormant_members"] == 1  # ben, silent since 2025-12-10
    assert loyalty["dormant_points"] == 200


def test_loyalty_flow_breakage_and_fifo_expiry(seeded: SeedStore) -> None:
    _seed_members(seeded)
    loyalty = loyalty_liability_report(seeded, TODAY)["loyalty"]
    flow90 = loyalty["flow_90d"]
    assert (flow90["earned"], flow90["redeemed"], flow90["expired"]) == (250, 200, 0)
    assert flow90["adjusted_net"] == 10 and flow90["net_change"] == 60
    assert flow90["burn_ratio_bp"] == 8000
    assert flow90["earn_spend_cents"] == 25_100
    assert flow90["points_per_1000_spend_cents"] == 9
    flow365 = loyalty["flow_365d"]
    assert (flow365["earned"], flow365["redeemed"], flow365["expired"]) == (1150, 240, 60)
    assert flow365["net_change"] == 860 and flow365["burn_ratio_bp"] == 2087
    assert loyalty["breakage_bp_trailing_365d"] == 2000  # 60 expired of 300 that left
    assert loyalty["expected_breakage_points"] == 156
    assert loyalty["liability_after_breakage_cents"] == 780 - 156
    exposure = loyalty["expiry_exposure"]
    assert exposure["fifo_points"] == 780 and loyalty["unaged_points"] == 0
    # Ana's surviving 2025-07-01 lot is 400 after FIFO burn; Ben's is 200.
    assert exposure["expiring_within_30d"] == 400
    assert exposure["expiring_within_90d"] == 600
    assert exposure["past_convention"] == 0
    assert exposure["oldest_lot_on"] == "2025-07-01"


def _spend(store: SeedStore, code: str, card: str, on: str, cents: int) -> None:
    store.make("gift_card_redemption", code, card=card, redeemed_on=on, amount_cents=cents)


def test_gift_card_dormancy_lag_and_forfeiture(seeded: SeedStore) -> None:
    seed_gift_card(
        seeded, "card-a", initial_cents=5_000, sold_on="2025-01-05", expires_on="2026-06-01"
    )
    seed_gift_card(
        seeded, "card-b", initial_cents=8_000, sold_on="2026-06-01", expires_on="2027-06-01"
    )
    seed_gift_card(
        seeded, "card-c", initial_cents=2_500, sold_on="2024-12-01", expires_on="2025-12-01"
    )
    seed_gift_card(seeded, "card-d", initial_cents=4_000, sold_on="2025-03-01")
    seed_gift_card(seeded, "card-e", initial_cents=1_000, sold_on="2026-06-15")
    _spend(seeded, "spend-a", "card-a", "2025-01-20", 1_500)
    _spend(seeded, "spend-b", "card-b", "2026-06-05", 3_000)
    _spend(seeded, "spend-d", "card-d", "2025-09-01", 4_000)
    seeded.move("gift_card", "card-c", "expired")
    cards = loyalty_liability_report(seeded, TODAY)["gift_cards"]
    assert cards["cards"] == 5 and cards["active_cards"] == 3
    assert cards["unredeemed_balance_cents"] == 3_500 + 5_000 + 1_000
    assert cards["redemption_rate_bp"] == 4146  # 8500 of 20500 issued
    assert cards["never_redeemed_cards"] == 2
    assert cards["dormant_card_codes"] == ["card-a"]
    assert cards["dormant_balance_cents"] == 3_500 and cards["dormant_share_bp"] == 3684
    lag = cards["first_redemption_lag_days"]
    assert (lag["count"], lag["mean"], lag["median"], lag["max"]) == (3, 67, 15, 184)
    assert cards["first_redemption_lag_buckets"] == {
        "0_7d": 1,
        "8_30d": 1,
        "31_90d": 0,
        "91_180d": 0,
        "over_180d": 1,
    }
    assert cards["mature_cohort_cards"] == 3
    assert cards["mature_breakage_bp"] == 5217  # 6000 stranded of 11500 mature issue
    assert cards["expiry_forfeiture_cents"] == 2_500 + 3_500
    assert cards["active_past_expiry_cards"] == 1
    assert cards["fully_redeemed_cards"] == 1
    assert cards["mean_active_balance_cents"] == 9_500 // 3


def test_loyalty_liability_empty(seeded: SeedStore) -> None:
    empty = loyalty_liability_report(seeded, TODAY)
    assert empty["loyalty"]["points_outstanding"] == 0
    assert empty["loyalty"]["breakage_bp_trailing_365d"] is None
    assert empty["gift_cards"]["redemption_rate_bp"] is None


def test_loyalty_liability_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail.add("loyalty-member", "mara", name="Mara", joined_on="2026-04-18")
    retail.add(
        "loyalty-transaction",
        "mara-earn",
        member="mara",
        transacted_on="2026-06-02",
        kind="earn",
        points="33",
        spend_cents="3300",
    )
    report = retail.json("loyalty-liability", on="2026-06-20")
    assert report["loyalty"]["liability_cents"] == 33
    assert report["gift_cards"]["unredeemed_balance_cents"] == 0
