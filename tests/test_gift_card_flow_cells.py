"""Gift-card flow cells, integrity anomalies, and empty period.

Cell figures read the June scenario seeded in
``test_gift_card_flow``: issued 30000 across bands 2500/7500/20000,
redemption flow 9000 with shop-1 taking 5000, purchasers Ana, Cora,
and one unstated. Anomaly scenarios adjust dates or the balance
cache after seeding, which is how such rows can exist at all: the
validators refuse them at write time, so the report names them
instead of assuming them away.
"""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, refuses_period
from test_gift_card_flow import seed_flow, seed_spend
from test_retail_depth import seed_gift_card

from creamline.domain_gift_card_analytics import gift_card_flow_report


def _cells(seeded: SeedStore) -> dict[str, object]:
    """Cells section of the seeded June scenario."""
    seed_flow(seeded)
    return gift_card_flow_report(seeded, "2026-06")["cells"]


def test_denomination_cells_issued_and_outstanding(seeded: SeedStore) -> None:
    bands = _cells(seeded)["denomination"]
    assert bands["up_to_2500"] == {
        "cards": 1,
        "issued_cents": 2_500,
        "share_bp": 833,
        "mean_cents": 2_500,
        "outstanding_cards": 0,
        "outstanding_cents": 0,
    }
    assert bands["2501_5000"] == {
        "cards": 0,
        "issued_cents": 0,
        "share_bp": 0,
        "mean_cents": None,
        "outstanding_cards": 0,
        "outstanding_cents": 0,
    }
    # Outstanding in the band is card-old 3000, card-new2 6000, and
    # active-past-expiry card-past 5000, not only June sales.
    assert bands["5001_10000"] == {
        "cards": 1,
        "issued_cents": 7_500,
        "share_bp": 2_500,
        "mean_cents": 7_500,
        "outstanding_cards": 3,
        "outstanding_cents": 14_000,
    }
    assert bands["over_10000"] == {
        "cards": 1,
        "issued_cents": 20_000,
        "share_bp": 6_667,
        "mean_cents": 20_000,
        "outstanding_cards": 1,
        "outstanding_cents": 20_000,
    }


def test_purchaser_and_till_cells_unstated_apart(seeded: SeedStore) -> None:
    cells = _cells(seeded)
    purchaser = cells["purchaser"]
    assert purchaser["stated_purchasers"] == 2
    assert purchaser["repeat_purchasers"] == []
    assert purchaser["top_purchaser"] == {
        "name": "Cora",
        "issued_cents": 20_000,
        "share_bp": 6_667,
    }
    assert purchaser["unstated_cards"] == 1
    assert purchaser["unstated_cents"] == 7_500
    assert purchaser["by_purchaser"]["Ana"] == {
        "cards": 1,
        "issued_cents": 2_500,
        "share_bp": 833,
        "mean_cents": 2_500,
    }
    till = cells["till"]
    assert till["stated_tills"] == 2
    assert till["top_till"] == {
        "name": "shop-1",
        "redeemed_cents": 5_000,
        "share_bp": 5_556,
    }
    assert till["unstated_events"] == 2
    assert till["unstated_cents"] == 1_500
    assert till["by_till"]["shop-1"] == {
        "events": 3,
        "redeemed_cents": 5_000,
        "share_bp": 5_556,
        "mean_cents": 1_666,
    }
    assert till["by_till"]["market"] == {
        "events": 1,
        "redeemed_cents": 2_500,
        "share_bp": 2_778,
        "mean_cents": 2_500,
    }


def test_weekday_cells_all_seven_days(seeded: SeedStore) -> None:
    weekday = _cells(seeded)["weekday"]
    assert list(weekday) == [
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]
    # 1 June 2026 is a Monday: card-new1 sold and spent that day.
    assert weekday["monday"] == {
        "issued_cards": 1,
        "issued_cents": 2_500,
        "redemption_events": 1,
        "redeemed_cents": 2_500,
    }
    assert weekday["tuesday"]["issued_cents"] == 20_000
    assert weekday["tuesday"]["redemption_events"] == 0
    assert weekday["wednesday"]["redemption_events"] == 2
    assert weekday["wednesday"]["redeemed_cents"] == 3_500
    assert weekday["thursday"]["redeemed_cents"] == 500
    assert weekday["friday"]["issued_cents"] == 7_500
    assert weekday["friday"]["redeemed_cents"] == 1_000
    assert weekday["saturday"]["redeemed_cents"] == 1_500
    assert weekday["sunday"] == {
        "issued_cards": 0,
        "issued_cents": 0,
        "redemption_events": 0,
        "redeemed_cents": 0,
    }


def test_repeat_purchaser_named(seeded: SeedStore) -> None:
    seed_gift_card(seeded, "card-r1", initial_cents=1_000, sold_on="2026-06-02", purchaser="Dana")
    seed_gift_card(seeded, "card-r2", initial_cents=3_000, sold_on="2026-06-09", purchaser="Dana")
    seed_gift_card(seeded, "card-r3", initial_cents=6_000, sold_on="2026-06-16")
    purchaser = gift_card_flow_report(seeded, "2026-06")["cells"]["purchaser"]
    assert purchaser["stated_purchasers"] == 1
    assert purchaser["repeat_purchasers"] == ["Dana"]
    assert purchaser["top_purchaser"] == {
        "name": "Dana",
        "issued_cents": 4_000,
        "share_bp": 4_000,
    }
    assert purchaser["by_purchaser"]["Dana"]["mean_cents"] == 2_000
    assert purchaser["unstated_cents"] == 6_000


def test_redemption_after_expiry_leaves_named_residual(seeded: SeedStore) -> None:
    seed_gift_card(
        seeded,
        "card-late",
        initial_cents=5_000,
        sold_on="2026-05-01",
        expires_on="2026-12-31",
    )
    seed_spend(seeded, "spend-late", card="card-late", redeemed_on="2026-06-10", amount_cents=1_000)
    # Expiry is then corrected back before the spend and the card
    # moved expired: forfeiture strands the full 5000 at 5 June,
    # while the 1000 spend also left through the flow.
    seeded.adjust("gift_card", "card-late", {"expires_on": "2026-06-05"}, ADMIN)
    seeded.move("gift_card", "card-late", "expired")
    report = gift_card_flow_report(seeded, "2026-06")
    movement = report["movement"]
    assert movement["opening_cents"] == 5_000
    assert movement["redeemed_cents"] == 1_000
    assert movement["forfeited_cents"] == 5_000
    assert movement["expected_closing_cents"] == -1_000
    assert movement["closing_cents"] == 0
    assert movement["residual_cents"] == 1_000
    assert movement["reconciles"] is False
    integrity = report["integrity"]
    assert integrity["redemptions_after_expiry_events"] == 1
    assert integrity["redemptions_after_expiry_cents"] == 1_000
    assert integrity["balance_mismatch_codes"] == []


def test_balance_drift_and_spend_before_sale_named(seeded: SeedStore) -> None:
    seed_gift_card(seeded, "card-drift", initial_cents=5_000, sold_on="2026-06-01")
    seed_spend(
        seeded, "spend-drift", card="card-drift", redeemed_on="2026-06-02", amount_cents=1_000
    )
    seeded.adjust("gift_card", "card-drift", {"balance_cents": 1_234}, ADMIN)
    seed_gift_card(seeded, "card-early", initial_cents=5_000, sold_on="2026-06-01")
    seed_spend(seeded, "spend-early", card="card-early", redeemed_on="2026-06-03", amount_cents=500)
    seeded.adjust("gift_card", "card-early", {"sold_on": "2026-06-05"}, ADMIN)
    integrity = gift_card_flow_report(seeded, "2026-06")["integrity"]
    assert integrity["balance_mismatch_codes"] == ["card-drift"]
    assert integrity["balance_drift_cents"] == 1_234 - 4_000
    assert integrity["over_redeemed_codes"] == []
    assert integrity["redemptions_before_sale_events"] == 1
    assert integrity["redemptions_before_sale_cents"] == 500
    assert integrity["redemptions_after_expiry_events"] == 0


def test_expired_without_expiry_date_stands_and_is_named(seeded: SeedStore) -> None:
    seed_gift_card(seeded, "card-noexp", initial_cents=4_000, sold_on="2026-05-03")
    seeded.move("gift_card", "card-noexp", "expired")
    report = gift_card_flow_report(seeded, "2026-06")
    assert report["expiry"]["expired_without_expiry_codes"] == ["card-noexp"]
    assert report["expiry"]["cards"] == 0
    # No expiry date means the derived liability cannot be dated
    # out of the movement; it stands in opening and closing alike.
    assert report["movement"]["opening_cents"] == 4_000
    assert report["movement"]["closing_cents"] == 4_000
    assert report["movement"]["residual_cents"] == 0


def test_empty_period_states_zeroes_and_none_shares(seeded: SeedStore) -> None:
    report = gift_card_flow_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    assert report["issued"]["cards"] == 0
    assert report["issued"]["initial_cents"]["mean"] is None
    assert report["redemptions"]["events"] == 0
    assert report["redemptions"]["redeemed_share_of_issued_bp"] is None
    assert report["redemptions"]["mean_per_card_cents"] is None
    assert report["movement"]["closing_cents"] == 0
    assert report["movement"]["reconciles"] is True
    assert report["movement"]["outstanding_cards"] == 0
    assert report["expiry"]["redeemed_share_bp"] is None
    bands = report["cells"]["denomination"]
    assert bands["up_to_2500"]["share_bp"] is None
    assert bands["over_10000"]["outstanding_cents"] == 0
    assert report["cells"]["purchaser"]["top_purchaser"] is None
    assert report["cells"]["till"]["top_till"] is None
    assert report["previous"]["closing_cents"] == 0
    assert report["previous"]["issued_delta_cents"] == 0
    refuses_period(lambda: gift_card_flow_report(seeded, "2026-13"))


def test_gift_card_flow_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail.add(
        "gift-card",
        "card-cli",
        initial_cents="5000",
        sold_on="2026-06-01",
        purchaser="Ana",
    )
    report = retail.json("gift-card-flow", "2026-06")
    assert report["period"] == "2026-06"
    assert report["issued"]["cards"] == 1
    assert report["issued"]["issued_cents"] == 5_000
    assert report["movement"]["closing_cents"] == 5_000
    assert report["cells"]["purchaser"]["top_purchaser"]["name"] == "Ana"
