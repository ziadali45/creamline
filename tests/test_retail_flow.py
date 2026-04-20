"""Retail flow: exact loyalty, gift-card, till, and wastage figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_retail_depth import seed_gift_card, seed_member, seed_points, seed_promotion, seed_till
from test_retail_ops import seed_wastage

from creamline.domain_retail_flow import retail_flow_report


def _retail_scenario(seeded: SeedStore) -> None:
    seed_member(seeded, "ana", joined_on="2026-06-02")
    seed_member(seeded, "ben", name="Ben", email="ben@example.org", joined_on="2026-06-09")
    seed_points(seeded, "pts-ana", member="ana", transacted_on="2026-06-10")
    seed_points(
        seeded,
        "pts-ben",
        member="ben",
        transacted_on="2026-06-12",
        points=50,
        spend_cents=5_000,
    )
    seed_points(
        seeded,
        "pts-redeem",
        member="ana",
        transacted_on="2026-06-15",
        kind="redeem",
        points=-40,
        spend_cents=0,
    )
    seed_gift_card(
        seeded, "card-1", initial_cents=5_000, sold_on="2026-06-03", expires_on="2026-07-20"
    )
    seed_gift_card(
        seeded, "card-2", initial_cents=3_000, sold_on="2026-06-20", expires_on="2027-06-20"
    )
    seeded.make(
        "gift_card_redemption",
        "spend-1",
        card="card-1",
        redeemed_on="2026-06-18",
        amount_cents=1_850,
    )
    seed_promotion(seeded, "promo-1")
    seed_till(seeded, "till-1")
    seed_wastage(seeded, "waste-1")


def test_retail_flow_figures(seeded: SeedStore) -> None:
    _retail_scenario(seeded)
    retail_flow_result = retail_flow_report(seeded, "2026-06")
    loyalty = section(retail_flow_result, "loyalty")
    assert loyalty["members_joined"] == 2
    assert loyalty["points_earned"] == 170
    assert loyalty["points_redeemed"] == 40
    assert loyalty["net_points"] == 130
    assert loyalty["spend_cents"] == 17_050
    assert loyalty["active_members"] == 2
    cards = section(retail_flow_result, "gift_cards")
    assert cards["cards_sold"] == 2
    assert cards["initial_cents"] == 8_000
    assert cards["redeemed_cents"] == 1_850
    assert cards["balance_cents"] == 6_150
    assert cards["expiring_within_30d_codes"] == ["card-1"]
    tills = section(retail_flow_result, "tills_wastage")
    assert tills["variance_cents"] == -300
    assert tills["short_tills"] == 1
    assert tills["wastage_value_cents"] == 2_160
    cycle = section(retail_flow_result, "cycle")
    assert cycle["redeemed_share_of_spend_bp"] == 1085
    gaps = section(retail_flow_result, "gaps")
    assert gaps["promotion_sales_share_bp"] is None


def test_retail_flow_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail.add(
        "loyalty-member",
        "ana",
        name="Ana",
        email="ana@example.org",
        joined_on="2026-06-02",
    )
    retail_flow_result = retail.json("retail-flow", "2026-06")
    assert retail_flow_result["loyalty"]["members_joined"] == 1
    assert retail_flow_result["gift_cards"]["cards_sold"] == 0
