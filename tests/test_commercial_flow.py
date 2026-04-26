"""Commercial flow: exact quotation, price, discount, terms figures."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, section
from test_commercial import seed_line, seed_price, seed_quotation
from test_commercial_depth import seed_discount, seed_target, seed_terms

from creamline.domain_commercial_flow import commercial_flow_report


def _commercial_scenario(seeded: SeedStore) -> None:
    seed_quotation(seeded, "quote-1", quoted_on="2026-06-01", valid_until="2027-07-15")
    seed_line(seeded, "qline-1", quotation="quote-1", units=40, unit_price_cents=850)
    seed_line(
        seeded,
        "qline-2",
        quotation="quote-1",
        product_name="brie 200g",
        units=10,
        unit_price_cents=1_100,
    )
    seeded.move("quotation", "quote-1", "sent")
    seeded.move("quotation", "quote-1", "accepted", actor=ADMIN)
    seed_quotation(seeded, "quote-2", quoted_on="2026-06-10", valid_until="2027-06-30")
    seed_line(seeded, "qline-3", quotation="quote-2", units=20, unit_price_cents=900)
    seeded.move("quotation", "quote-2", "sent")
    seeded.move("quotation", "quote-2", "declined")
    seed_price(seeded, "price-1", effective_from="2026-06-01")
    seeded.move("price_entry", "price-1", "active")
    seed_discount(seeded, "disc-1", starts_on="2026-06-01", ends_on="2026-06-30")
    seeded.move("discount_agreement", "disc-1", "active")
    seed_terms(seeded, "terms-1", effective_from="2026-06-01")
    seed_target(seeded, "target-1", period="2026-06")


def test_commercial_flow_figures(seeded: SeedStore) -> None:
    _commercial_scenario(seeded)
    commercial_result = commercial_flow_report(seeded, "2026-06")
    quotations = section(commercial_result, "quotations")
    assert quotations["quotations"] == 2
    assert quotations["value_cents"] == 63_000
    assert quotations["accepted_value_cents"] == 45_000
    assert quotations["acceptance_bp"] == 5000
    assert quotations["quoted_units"] == 70
    prices = section(commercial_result, "prices_discounts")
    assert prices["prices"] == 1
    assert prices["discounts"] == 1
    assert prices["active_discount_codes"] == ["disc-1"]
    terms = section(commercial_result, "terms_targets")
    assert terms["terms"] == 1
    assert terms["credit_limit_cents"] == 50_000
    assert terms["target_cents"] == 50_000
    assert terms["target_units"] == 600
    gaps = section(commercial_result, "gaps")
    assert gaps["quotation_decided_on"] is None


def test_commercial_flow_cli(cli_admin: Cli) -> None:
    commercial = cli_admin.group("commercial")
    report = commercial.json("commercial-flow", "2026-06")
    assert report["quotations"]["quotations"] == 0
    assert report["prices_discounts"]["prices"] == 0
