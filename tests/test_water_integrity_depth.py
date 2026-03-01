"""Water integrity depth: concentration, extremes, coverage, loads."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_water_integrity import _june_water

from creamline.domain_water_integrity import water_integrity_report


def test_usage_concentration_across_meters(seeded: SeedStore) -> None:
    _june_water(seeded)
    concentration = section(water_integrity_report(seeded, "2026-06"), "concentration")
    assert concentration["usage_ml_by_meter"] == {
        "boiler": 300_000,
        "main": 2_400_000,
        "yard": 150_000,
    }
    assert concentration["usage_shares_bp"] == {
        "boiler": 1053,
        "main": 8421,
        "yard": 526,
    }
    assert concentration["largest_meter"] == {
        "meter": "main",
        "usage_ml": 2_400_000,
        "share_bp": 8421,
    }
    assert concentration["top_two_share_bp"] == 9474
    assert concentration["usage_distribution_ml"] == dist(
        3, 2_850_000, 950_000, 300_000, 150_000, 2_400_000
    )


def test_interval_extremes_name_fastest_slowest_longest(seeded: SeedStore) -> None:
    _june_water(seeded)
    extremes = section(water_integrity_report(seeded, "2026-06"), "interval_extremes")
    assert extremes["intervals"] == 8
    assert extremes["gap_days"] == dist(8, 75, 9, 7, 7, 21)
    assert extremes["estimated_intervals"] == 3
    fastest = extremes["fastest_interval"]
    assert isinstance(fastest, dict)
    assert fastest["meter"] == "main"
    assert fastest["from_on"] == "2026-06-07"
    assert fastest["to_on"] == "2026-06-14"
    assert fastest["usage_ml"] == 800_000
    assert fastest["daily_usage_ml"] == 114_285
    slowest = extremes["slowest_interval"]
    assert isinstance(slowest, dict)
    assert slowest["meter"] == "yard"
    assert slowest["to_on"] == "2026-06-20"
    assert slowest["daily_usage_ml"] == 0
    longest = extremes["longest_gap_interval"]
    assert isinstance(longest, dict)
    assert longest["meter"] == "yard"
    assert longest["days"] == 21
    assert longest["usage_ml"] == 150_000
    assert longest["daily_usage_ml"] == 7142


def test_weekly_reading_coverage(seeded: SeedStore) -> None:
    _june_water(seeded)
    coverage = section(water_integrity_report(seeded, "2026-06"), "reading_coverage")
    assert coverage["by_week_bucket"] == {
        "days_1_7": {"readings": 2, "estimated": 0},
        "days_8_14": {"readings": 3, "estimated": 2},
        "days_15_21": {"readings": 3, "estimated": 1},
        "days_22_30": {"readings": 1, "estimated": 0},
    }
    assert coverage["meters_read_in_final_week"] == ["main"]


def test_discharge_pollutant_loads(seeded: SeedStore) -> None:
    _june_water(seeded)
    discharge = section(water_integrity_report(seeded, "2026-06"), "discharge")
    assert discharge["bod_load_grams"] == 130
    assert discharge["cod_load_grams"] == 260
    assert discharge["solids_load_grams"] == 195
    assert discharge["peak_bod_mg_per_litre"] == 200
