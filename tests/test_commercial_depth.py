"""Commercial depth: discounts, governed prices, targets, credit."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, Cli, SeedStore, refuses, seed_customer, seeder
from test_commercial import seed_price
from test_finance import seed_invoice

from creamline.domain_commercial import current_price
from creamline.domain_commercial_reports import (
    credit_exposure,
    discount_register,
    price_change_register,
    sales_target_attainment,
)

seed_discount = seeder(
    "discount_agreement",
    {
        "customer": "deli",
        "product_name": "cheddar 250g",
        "discount_bp": 750,
        "minimum_units": 24,
        "starts_on": "2026-06-01",
        "ends_on": "2026-06-30",
    },
    code="disc-1",
)
seed_change = seeder(
    "price_change_request",
    {
        "product_name": "cheddar 250g",
        "channel": "wholesale",
        "current_price_cents": 850,
        "proposed_price_cents": 935,
        "effective_from": "2026-07-01",
        "reason": "milk contract repriced",
    },
    code="change-1",
)
seed_target = seeder(
    "sales_target",
    {"channel": "wholesale", "period": "2026-06", "target_cents": 50_000, "target_units": 600},
    code="target-1",
)
seed_terms = seeder(
    "customer_terms",
    {
        "customer": "deli",
        "credit_limit_cents": 50_000,
        "payment_terms_days": 30,
        "early_payment_discount_bp": 200,
        "early_window_days": 7,
        "effective_from": "2026-06-01",
    },
    code="terms-1",
)


def test_discount_overlap_product_and_whole_range(seeded: SeedStore) -> None:
    seed_customer(seeded)
    seed_discount(seeded)
    seeded.move("discount_agreement", "disc-1", "active")
    seed_discount(seeded, "disc-2", discount_bp=1000)
    with refuses("discount_already_active"):
        seeded.move("discount_agreement", "disc-2", "active")
    seed_discount(seeded, "disc-brie", product_name="brie 200g", discount_bp=500)
    seeded.move("discount_agreement", "disc-brie", "active")
    seed_discount(seeded, "disc-all", product_name=None, discount_bp=300)
    with refuses("discount_already_active"):
        seeded.move("discount_agreement", "disc-all", "active")
    seed_discount(seeded, "disc-july", starts_on="2026-07-01", ends_on="2026-07-31")
    seeded.move("discount_agreement", "disc-july", "active")
    with refuses("discount_window"):
        seed_discount(seeded, "disc-backwards", starts_on="2026-08-10", ends_on="2026-08-01")
    register = discount_register(seeded, date(2026, 6, 15))
    assert register["active_agreements"] == 3
    assert register["live_today"] == 2
    assert register["expiring_within_30d"] == 2
    assert register["deepest_discount_bp"] == 750
    assert register["customers_covered"] == 1
    seeded.move("discount_agreement", "disc-1", "ended")
    seeded.move("discount_agreement", "disc-2", "active")
    assert discount_register(seeded, date(2026, 6, 15))["deepest_discount_bp"] == 1000


def test_price_change_governed_and_applied(seeded: SeedStore) -> None:
    seed_price(seeded, "price-1")
    seeded.move("price_entry", "price-1", "active")
    with refuses("price_change_stale_current"):
        seed_change(seeded, "change-stale", current_price_cents=800)
    with refuses("price_change_no_move"):
        seed_change(seeded, "change-flat", proposed_price_cents=850)
    with refuses("price_change_stale_current"):
        seed_change(
            seeded,
            "change-ghost",
            product_name="gouda 300g",
            current_price_cents=700,
            proposed_price_cents=770,
        )
    seed_change(seeded)
    pending = price_change_register(seeded, date(2026, 6, 20))
    assert pending["submitted"] == 1
    row = pending["pending"][0]  # type: ignore[index]
    assert row["change_cents"] == 85
    assert row["change_bp"] == 1000  # 850 -> 935 is exactly +10%
    assert row["overdue_to_apply"] is False
    seeded.move("price_change_request", "change-1", "approved", actor=ADMIN)
    late = price_change_register(seeded, date(2026, 7, 5))
    assert late["approved"] == 1
    assert late["overdue_to_apply"] == 1
    seeded.move("price_change_request", "change-1", "applied", actor=ADMIN)
    assert current_price(seeded, "cheddar 250g", "wholesale") == 935
    assert seeded.get("price_entry", "price-1")["status"] == "retired"
    assert seeded.get("price_entry", "change-1-entry")["status"] == "active"
    assert price_change_register(seeded, date(2026, 7, 5))["applied"] == 1


def test_sales_target_attainment_by_channel(seeded: SeedStore) -> None:
    seed_customer(seeded)  # deli, wholesale
    seed_customer(seeded, "cafe", name="Cafe Co", channel="retail")
    seed_invoice(
        seeded, "inv-june", issued_on="2026-06-10", due_on="2026-06-24", amount_cents=60_000
    )
    seed_invoice(
        seeded,
        "inv-cafe",
        customer="cafe",
        issued_on="2026-06-12",
        due_on="2026-06-26",
        amount_cents=20_000,
    )
    seed_invoice(
        seeded, "inv-july", issued_on="2026-07-02", due_on="2026-07-16", amount_cents=99_000
    )
    seed_invoice(
        seeded, "inv-void", issued_on="2026-06-15", due_on="2026-06-29", amount_cents=77_000
    )
    seeded.move("invoice", "inv-void", "void", actor=ADMIN)
    seed_target(seeded)
    seeded.move("sales_target", "target-1", "confirmed", actor=ADMIN)
    seed_target(seeded, "target-2", target_cents=55_000)
    with refuses("sales_target_already_confirmed"):
        seeded.move("sales_target", "target-2", "confirmed", actor=ADMIN)
    seed_target(seeded, "target-retail", channel="retail", target_cents=40_000)
    seeded.move("sales_target", "target-retail", "confirmed", actor=ADMIN)
    seed_target(seeded, "target-market", channel="market", target_cents=10_000)
    report = sales_target_attainment(seeded, "2026-06")
    assert report["target_cents"] == 90_000
    assert report["invoiced_cents"] == 80_000
    assert report["channels_met"] == 1
    assert report["unconfirmed_targets"] == 2
    by_channel = {row["channel"]: row for row in report["channels"]}  # type: ignore[union-attr]
    assert by_channel["wholesale"]["attainment_bp"] == 12_000
    assert by_channel["wholesale"]["remaining_cents"] == 0
    assert by_channel["retail"]["attainment_bp"] == 5_000
    assert by_channel["retail"]["remaining_cents"] == 20_000
    with refuses("invalid_period"):
        seed_target(seeded, "target-bad", period="2026-13")


def test_credit_exposure_against_limit(seeded: SeedStore) -> None:
    seed_customer(seeded)
    seed_customer(seeded, "cafe", name="Cafe Co", channel="retail")
    seed_terms(seeded)
    with refuses("customer_terms_already_active"):
        seed_terms(seeded, "terms-2", credit_limit_cents=80_000)
    with refuses("terms_early_window_too_wide"):
        seed_terms(seeded, "terms-cafe", customer="cafe", early_window_days=30)
    with refuses("terms_early_window_missing"):
        seed_terms(seeded, "terms-cafe", customer="cafe", early_window_days=0)
    seed_invoice(
        seeded,
        "inv-big",
        issued_on="2026-05-20",
        due_on="2026-06-03",
        amount_cents=70_000,
        paid_cents=10_000,
    )
    seed_invoice(
        seeded,
        "inv-cafe",
        customer="cafe",
        issued_on="2026-06-10",
        due_on="2026-06-24",
        amount_cents=5_000,
    )
    report = credit_exposure(seeded, date(2026, 6, 15))
    assert report["active_terms"] == 1
    assert report["total_owed_cents"] == 60_000
    assert report["total_overdue_cents"] == 60_000
    assert report["over_limit_customers"] == ["deli"]
    assert report["customers_without_terms"] == ["cafe"]
    assert report["owed_without_terms_cents"] == 5_000
    deli = report["customers"][0]  # type: ignore[index]
    assert deli["headroom_cents"] == -10_000
    assert deli["utilisation_bp"] == 12_000
    seeded.move("customer_terms", "terms-1", "suspended")
    seed_terms(seeded, "terms-3", credit_limit_cents=100_000)
    relaxed = credit_exposure(seeded, date(2026, 6, 15))
    assert relaxed["over_limit_customers"] == []
    assert relaxed["customers"][0]["headroom_cents"] == 40_000  # type: ignore[index]


def test_commercial_depth_cli(cli_admin: Cli) -> None:
    commercial = cli_admin.group("commercial")
    cli_admin.group("sales").ok("customer", "add", "--code", "deli", "--name", "Deli Co")
    commercial.ok(
        "discount-agreement",
        "add",
        "--code",
        "disc-cli",
        "--customer",
        "deli",
        "--product-name",
        "cheddar 250g",
        "--discount-bp",
        "750",
        "--starts-on",
        "2026-06-01",
        "--ends-on",
        "2026-06-30",
    )
    commercial.ok("discount-agreement", "transition", "disc-cli", "active")
    register = commercial.json("discount-register", "--on", "2026-06-15")
    assert register["live_today"] == 1
    assert register["deepest_discount_bp"] == 750
    assert commercial.json("price-changes", "--on", "2026-06-15")["submitted"] == 0
    assert commercial.json("credit-exposure", "--on", "2026-06-15")["customers_without_terms"] == [
        "deli"
    ]
    assert commercial.json("target-attainment", "2026-06")["target_cents"] == 0
