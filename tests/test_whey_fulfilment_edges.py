"""Whey fulfilment edges: shortfall, no minimum, boundary days.

A second, smaller scenario: contract wc-short covers only
1-10 June with a 2,000,000 ml minimum, so its pro-rated minimum
is 666,666 ml against 300,000 covered -- a named shortfall.
Contract wc-open covers all June with no minimum stated, so its
fulfilment is None rather than a fabricated rate. Feed batches
sit exactly on wc-short's first and last covered days, proving
both window ends are inclusive.
"""

from __future__ import annotations

import pytest
from conftest import SeedStore
from test_dairy import seed_whey, seed_whey_contract
from test_vats import seed_vat_batch

from creamline.domain_whey_fulfilment import whey_fulfilment_report


def seed_edges(store: SeedStore) -> None:
    """Seed the shortfall scenario: two contracts, three batches."""
    seed_vat_batch(store, "batch-1")
    short_fields = {
        "buyer": "ShortCo",
        "price_cents_per_1000l": 1000,
        "min_monthly_ml": 2_000_000,
        "starts_on": "2026-06-01",
        "ends_on": "2026-06-10",
    }
    seed_whey_contract(store, "wc-short", **short_fields)
    store.move("whey_contract", "wc-short", "active")
    open_fields = {
        "buyer": "OpenCo",
        "price_cents_per_1000l": 500,
        "min_monthly_ml": 0,
        "starts_on": "2026-06-01",
        "ends_on": "2026-06-30",
    }
    seed_whey_contract(store, "wc-open", **open_fields)
    store.move("whey_contract", "wc-open", "active")
    rows = (
        ("edge-first", "2026-06-01", 100_000),
        ("edge-last", "2026-06-10", 200_000),
        ("edge-after", "2026-06-11", 400_000),
    )
    for code, collected, volume in rows:
        edge_fields = {
            "batch": "batch-1",
            "collected_on": collected,
            "volume_ml": volume,
            "disposition": "animal_feed",
            "protein_bp": 75,
        }
        seed_whey(store, code, **edge_fields)
        store.move("whey_batch", code, "used")


@pytest.fixture()
def whey_edges_june(seeded: SeedStore) -> dict:
    """The June report over the shortfall scenario."""
    seed_edges(seeded)
    return whey_fulfilment_report(seeded, "2026-06")


def test_short_contract_names_its_shortfall(whey_edges_june: dict) -> None:
    contract = whey_edges_june["contracts"]["wc-short"]
    assert contract["covered_days"] == 10
    assert contract["pro_rated_minimum_ml"] == 666_666
    assert contract["covered_batches"] == 2
    assert contract["covered_volume_ml"] == 300_000
    assert contract["fulfilment_bp"] == 4500
    assert contract["shortfall_ml"] == 366_666
    assert contract["surplus_ml"] == 0
    assert contract["covered_value_cents"] == 300


def test_no_minimum_contract_fulfilment_is_none(whey_edges_june: dict) -> None:
    report = whey_edges_june
    contract = report["contracts"]["wc-open"]
    assert contract["covered_days"] == 30
    assert contract["pro_rated_minimum_ml"] == 0
    assert contract["covered_volume_ml"] == 700_000
    assert contract["fulfilment_bp"] is None
    assert contract["shortfall_ml"] == 0
    assert contract["covered_value_cents"] == 350
    cells = report["cells"]["contract"]
    assert cells["short_contracts"] == ["wc-short"]
    assert cells["met_contracts"] == []
    assert cells["fulfilment_bp"]["count"] == 1
    assert cells["total_shortfall_ml"] == 366_666


def test_boundary_days_are_inclusive_and_overlap_named(whey_edges_june: dict) -> None:
    coverage = whey_edges_june["coverage"]
    assert coverage["double_covered_codes"] == ["edge-first", "edge-last"]
    assert coverage["double_covered_ml"] == 300_000
    assert coverage["single_covered_ml"] == 400_000
    assert coverage["uncovered_ml"] == 0
    assert coverage["uncovered_codes"] == []


def test_january_previous_period_crosses_year(seeded: SeedStore) -> None:
    seed_edges(seeded)
    previous = whey_fulfilment_report(seeded, "2026-01")["previous"]
    assert previous["period"] == "2025-12"
    assert previous["collected_ml"] == 0
    assert previous["active_contracts"] == 0


def test_contract_outside_period_covers_nothing(seeded: SeedStore) -> None:
    seed_edges(seeded)
    report = whey_fulfilment_report(seeded, "2026-08")
    assert report["contracts"] == {}
    assert report["coverage"]["active_overlapping"] == 0
    assert report["cohort"]["batches"] == 0
