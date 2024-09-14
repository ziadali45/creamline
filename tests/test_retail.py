"""Retail area: gift-card balances, expiry, void restoration."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses, seeder

seed_card = seeder(
    "gift_card",
    {"initial_cents": 5000, "sold_on": "2026-06-01", "expires_on": "2027-06-01"},
    code="card-1",
)

seed_redemption = seeder(
    "gift_card_redemption",
    {"card": "card-1", "redeemed_on": "2026-06-10", "amount_cents": 1850},
)


def test_balance_starts_at_initial_and_falls_by_redemption(
    seeded: SeedStore,
) -> None:
    seed_card(seeded)
    assert seeded.get("gift_card", "card-1")["balance_cents"] == 5000
    seed_redemption(seeded, "spend-1")
    card = seeded.get("gift_card", "card-1")
    assert card["balance_cents"] == 3150
    assert card["status"] == "active"
    with refuses("redemption_exceeds_balance"):
        seed_redemption(seeded, "spend-2", amount_cents=3151)
    seed_redemption(seeded, "spend-2", amount_cents=3150)
    card = seeded.get("gift_card", "card-1")
    assert card["balance_cents"] == 0
    assert card["status"] == "redeemed"
    with refuses("gift_card_not_active"):
        seed_redemption(seeded, "spend-3", amount_cents=1)
    seeded.move("gift_card_redemption", "spend-2", "void")
    card = seeded.get("gift_card", "card-1")
    assert card["balance_cents"] == 3150
    assert card["status"] == "active"


def test_expired_card_refuses_and_window_validated(seeded: SeedStore) -> None:
    with refuses("gift_card_window"):
        seed_card(seeded, "card-bad", expires_on="2026-05-01")
    with refuses("gift_card_balance"):
        seed_card(seeded, "card-bad", balance_cents=100)
    seed_card(seeded)
    with refuses("gift_card_expired"):
        seed_redemption(seeded, "spend-late", redeemed_on="2027-06-02")


def test_retail_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "retail",
        "gift-card",
        "card-1",
        initial_cents=5000,
        sold_on="2026-06-01",
        expires_on="2027-06-01",
    )
    cli_admin.add(
        "retail",
        "gift-card-redemption",
        "spend-1",
        card="card-1",
        redeemed_on="2026-06-10",
        amount_cents=1850,
    )
    balance = cli_admin.json("retail", "card-balance", "card-1")
    assert balance["balance_cents"] == 3150
    assert balance["spent_cents"] == 1850
    summary = cli_admin.json("retail", "summary")
    assert summary["outstanding_balance_cents"] == 3150
