"""Whey fulfilment cells: disposition, contract, weekday, samples.

Same June scenario as test_whey_fulfilment: feed protein stated on
whey-1 (80 bp), whey-2 (90), whey-3 (70) and missing on whey-7;
samples judge vat batches batch-1 and batch-2, leaving batch-3
whey (whey-6 disposal, whey-7 feed) unjudged.
"""

from __future__ import annotations

import pytest
from conftest import Cli, SeedStore
from test_whey_fulfilment import seed_fulfilment

from creamline.domain_whey_fulfilment import whey_fulfilment_report


@pytest.fixture()
def whey_cells_june(seeded: SeedStore) -> dict:
    """The June report, seeded once per cells test."""
    seed_fulfilment(seeded)
    return whey_fulfilment_report(seeded, "2026-06")


def test_disposition_cells_weight_protein_by_volume(whey_cells_june: dict) -> None:
    cells = whey_cells_june["cells"]["disposition"]
    feed = cells["animal_feed"]
    assert feed["batches"] == 5
    assert feed["volume_ml"] == 3_100_000
    assert feed["by_status"] == {"used": 4, "collected": 1}
    assert feed["mean_batch_ml"] == 620_000
    assert feed["protein_stated_ml"] == 2_600_000
    # (900k*80 + 400k*85 + 600k*90 + 700k*70) / 2.6M = 80.76 floored
    assert feed["weighted_protein_bp"] == 80
    assert feed["protein_missing_codes"] == ["whey-7"]
    assert cells["ricotta"]["volume_ml"] == 300_000
    assert cells["ricotta"]["weighted_protein_bp"] == 120
    assert cells["disposal"]["by_status"] == {"disposed": 1}
    assert cells["disposal"]["weighted_protein_bp"] == 60


def test_contract_cells_spread_and_totals(whey_cells_june: dict) -> None:
    cells = whey_cells_june["cells"]["contract"]
    assert cells["buyers"] == ["FarmFeed", "PigCo"]
    assert cells["buyer_count"] == 2
    assert cells["fulfilment_bp"] == {
        "count": 2,
        "total": 26_250,
        "mean": 13_125,
        "median": 13_125,
        "min": 10_000,
        "max": 16_250,
    }
    assert cells["short_contracts"] == []
    assert cells["met_contracts"] == ["wc-a", "wc-b"]
    assert cells["total_covered_value_cents"] == 2970
    assert cells["total_shortfall_ml"] == 0


def test_weekday_cells_and_weekend_share(whey_cells_june: dict) -> None:
    cells = whey_cells_june["cells"]["weekday"]
    assert cells["tuesday"] == {"batches": 1, "volume_ml": 900_000, "feed_ml": 900_000}
    assert cells["friday"]["batches"] == 2
    assert cells["friday"]["volume_ml"] == 1_000_000
    assert cells["friday"]["feed_ml"] == 600_000
    assert cells["saturday"]["volume_ml"] == 700_000
    assert cells["sunday"]["volume_ml"] == 500_000
    assert cells["weekend"] == {"volume_ml": 1_200_000, "share_bp": 3333}
    assert "wednesday" not in cells


def test_sample_section_judged_and_unjudged_volume(whey_cells_june: dict) -> None:
    samples = whey_cells_june["samples"]
    assert samples["sampled"] == 3
    assert samples["held_codes"] == ["sample-2"]
    assert samples["held_share_bp"] == 3333
    assert samples["judged_ml"] == 2_900_000
    assert samples["judged_share_bp"] == 8056
    assert samples["unjudged_codes"] == ["whey-6", "whey-7"]
    assert samples["unjudged_ml"] == 700_000
    reuse = samples["by_disposition"]["reuse"]
    assert reuse["by_status"] == {"cleared": 1}
    assert reuse["fat_bp"]["mean"] == 40
    assert reuse["ph_milli"]["median"] == 6300
    assert samples["by_disposition"]["animal_feed"]["by_status"] == {"held": 1}
    assert samples["by_disposition"]["dispose"]["by_status"] == {"disposed": 1}


def test_cli_whey_fulfilment_period(cli_admin: Cli) -> None:
    dairy = cli_admin.group("dairy")
    payload = dairy.json("whey-fulfilment", "2026-06")
    assert payload["period"] == "2026-06"
    assert payload["cohort"]["batches"] == 0
    assert payload["coverage"]["uncovered_ml"] == 0
    assert payload["gaps"]["batch_buyer"] is None
