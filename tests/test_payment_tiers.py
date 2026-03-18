"""Payment-tier analytics: exact premium, band, commitment figures."""

from __future__ import annotations

from conftest import ADMIN, QA, Cli, SeedStore, refuses_period
from test_intake import seed_load
from test_suppliers import seed_contract

from creamline.domain_payment_tiers import payment_tier_report

_FIELDS = ("supplier", "received_on", "volume_ml", "fat_bp", "protein_bp")
_LOADS = (
    ("tier-a", "hill-farm", "2026-06-02", 4_000_000, 390, 330),
    ("tier-b", "hill-farm", "2026-06-03", 2_000_000, 370, 320),
    ("tier-c", "hill-farm", "2026-06-04", 1_000_000, 380, 325),
    ("tier-d", "vale-farm", "2026-06-20", 3_000_000, 400, 340),
    ("tier-e", "vale-farm", "2026-06-10", 1_500_000, 390, 335),
    ("tier-f", "hill-farm", "2026-06-05", 500_000, 360, 310),
    ("tier-may", "hill-farm", "2026-05-20", 2_000_000, 390, 330),
)  # fmt: skip
_EXTRA = (  # supplier, contract, starts, ends, approve
    ("vale-farm", "vale-2026", "2026-06-15", "2026-07-20", True),
    ("fern-farm", "fern-2026", "2026-01-01", "2026-12-31", True),
    ("moor-farm", "moor-draft", "2026-06-01", "2026-12-31", False),
)  # fmt: skip


def _payment_tiers_scenario(seeded: SeedStore) -> dict:
    seed_contract(seeded, min_volume_ml=10_000_000, max_volume_ml=12_000_000)
    seeded.move("contract", "hill-2026", "approved", ADMIN)
    for supplier, contract, starts, ends, approve in _EXTRA:
        seeded.make("supplier", supplier, name=supplier.title())
        seeded.move("supplier", supplier, "active", ADMIN)
        seeded.make("contract", contract, supplier=supplier, starts_on=starts, ends_on=ends,
                    base_price_cents_per_litre=50, base_fat_bp=380, base_protein_bp=330,
                    fat_premium_bp=5, protein_premium_bp=10,
                    min_volume_ml=1_000_000, max_volume_ml=2_000_000)  # fmt: skip
        if approve:
            seeded.move("contract", contract, "approved", ADMIN)
    for code, *rest in _LOADS:
        seed_load(seeded, code, **dict(zip(_FIELDS, rest, strict=True)))
        seeded.move("milk_intake", code, "accepted", QA)
    return payment_tier_report(seeded, "2026-06")


def test_tier_premium_and_bands(seeded: SeedStore) -> None:
    report = _payment_tiers_scenario(seeded)
    assert (report["paid_loads"], report["paid_volume_ml"], report["priced_loads"],
            report["priced_coverage_bp"]) == (6, 12_000_000, 5, 8333)  # fmt: skip
    assert (report["unpriced_loads"], report["unpriced_volume_ml"],
            report["unpriced_suppliers"]) == (["tier-e"], 1_500_000, ["vale-farm"])  # fmt: skip
    assert (report["value_cents"], report["base_value_cents"], report["premium_cents"],
            report["premium_share_bp"]) == (477_000, 465_000, 12_000, 252)  # fmt: skip
    assert (report["premium_cents_per_1000l"], report["effective_cents_per_litre"]) == (1142, 45)
    price = report["price_cents_per_litre"]
    assert (price["mean"], price["median"], price["min"], price["max"]) == (44, 43, 42, 51)
    assert (
        report["cheapest_loads"],
        report["priciest_loads"],
        report["price_spread_cents_per_litre"],
    ) == (["tier-b", "tier-f"], ["tier-d"], 9)
    tiers = report["tiers"]
    assert (tiers["base_only"]["loads"], tiers["base_only"]["value_cents"],
            tiers["premium_1_99bp"]["loads"]) == (2, 105_000, 0)  # fmt: skip
    assert (tiers["premium_100_299bp"]["premium_cents"],
            tiers["premium_300bp_plus"]["value_share_bp"]) == (4000, 3690)  # fmt: skip
    composition = report["composition"]
    assert (composition["fat_earning_loads"], composition["both_earning_loads"],
            composition["neither_earning_loads"], composition["fat_below_base_loads"]) == (
        3, 3, 2, 1)  # fmt: skip
    assert (composition["fat_over_bp"]["mean"], composition["protein_over_bp"]["mean"],
            composition["earned_premium_bp"]["median"]) == (10, 5, 200)  # fmt: skip
    assert (report["plus_100bp_fat_delta_cents"],
            report["plus_100bp_protein_delta_cents"]) == (39_000, 75_000)  # fmt: skip
    assert report["quality_penalty_cents"] is None
    assert "no stored tier table" in report["basis"]["tiers"]


def test_tier_suppliers_contracts_previous(seeded: SeedStore) -> None:
    report = _payment_tiers_scenario(seeded)
    hill, vale = report["by_supplier"]
    assert (hill["supplier"], hill["value_cents"], hill["premium_cents"],
            hill["effective_cents_per_litre"]) == ("hill-farm", 324_000, 9000, 43)  # fmt: skip
    assert (vale["value_share_bp"], report["top_supplier_share_bp"],
            report["top_three_supplier_share_bp"]) == (3208, 6792, 10_000)  # fmt: skip
    contracts = report["contracts"]
    hill_row, vale_row = contracts["by_contract"]
    assert (hill_row["covers_whole_period"], hill_row["below_min_shortfall_ml"],
            hill_row["above_max_excess_ml"], hill_row["max_utilisation_bp"]) == (
        True, 2_500_000, 0, 6250)  # fmt: skip
    assert (vale_row["covers_whole_period"], vale_row["below_min_shortfall_ml"],
            vale_row["max_utilisation_bp"]) == (False, None, None)  # fmt: skip
    assert contracts["expiring_within_30d_after_period"] == [
        {"contract": "vale-2026", "ends_on": "2026-07-20",
         "volume_ml": 3_000_000, "value_cents": 153_000}]  # fmt: skip
    assert (contracts["overlapping_without_priced_loads"],
            contracts["draft_overlapping"]) == (["fern-2026"], ["moor-draft"])  # fmt: skip
    previous = report["value_vs_previous"]
    assert (previous["previous"], previous["delta"], previous["delta_bp"],
            previous["previous_premium_share_bp"]) == (88_000, 389_000, 44_205, 455)  # fmt: skip


def test_tier_empty_period(seeded: SeedStore) -> None:
    empty = payment_tier_report(seeded, "2026-06")
    assert (empty["paid_loads"], empty["value_cents"], empty["premium_share_bp"],
            empty["top_supplier_share_bp"]) == (0, 0, None, None)  # fmt: skip
    refuses_period(lambda: payment_tier_report(seeded, "2026-13"))


def test_tier_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("intake").json("payment-tiers", "2026-06")
    assert (result["priced_loads"], result["transport_cost_cents"]) == (0, None)
