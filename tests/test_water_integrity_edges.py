"""Water integrity edges: empty, no balance, leap February, single reading."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_environment_depth import seed_reading

from creamline.domain_water_integrity import water_integrity_report


def test_empty_store_states_zeroes_and_unrecorded_balance(seeded: SeedStore) -> None:
    water_integrity_edges_result = water_integrity_report(seeded, "2026-06")
    assert water_integrity_edges_result["meters"] == []
    integrity = section(water_integrity_edges_result, "integrity")
    assert integrity["meters"] == 0
    assert integrity["readings"] == 0
    assert integrity["estimated_bp"] is None
    assert integrity["usage_ml"] == 0
    assert integrity["daily_usage_ml"] == dist(0, 0, None, None, None, None)
    reconciliation = section(water_integrity_edges_result, "reconciliation")
    assert reconciliation["recorded"] is False
    assert reconciliation["intake_ml"] is None
    assert reconciliation["intake_less_meter_ml"] is None
    assert reconciliation["meter_share_of_intake_bp"] is None
    discharge = section(water_integrity_edges_result, "discharge")
    assert discharge["volume_ml"] == 0
    assert discharge["balance_effluent_ml"] is None
    assert discharge["discharge_share_of_balance_bp"] is None


def test_single_reading_has_no_interval_or_daily_rate(seeded: SeedStore) -> None:
    seed_reading(seeded, "wm-only", meter="only", read_on="2026-06-15", reading_ml=42_000)
    water_integrity_edges_result = water_integrity_report(seeded, "2026-06")
    meters = water_integrity_edges_result["meters"]
    assert isinstance(meters, list)
    only = meters[0]
    assert only["usage_ml"] == 0
    assert only["span_days"] == 0
    assert only["daily_usage_ml"] is None
    assert only["intervals"] == 0
    assert only["largest_interval"] is None
    assert only["stale_days_at_period_end"] == 15
    assert section(water_integrity_edges_result, "integrity")["meters_without_opening"] == ["only"]


def test_leap_february_span_and_period_days(seeded: SeedStore) -> None:
    seed_reading(seeded, "wm-leap-open", meter="leap", read_on="2028-01-31", reading_ml=1_000_000)
    seed_reading(seeded, "wm-leap-close", meter="leap", read_on="2028-02-29", reading_ml=1_290_000)
    water_integrity_edges_result = water_integrity_report(seeded, "2028-02")
    meters = water_integrity_edges_result["meters"]
    assert isinstance(meters, list)
    leap = meters[0]
    assert leap["usage_ml"] == 290_000
    assert leap["span_days"] == 29
    assert leap["daily_usage_ml"] == 10_000
    assert leap["covers_period_end"] is True
    assert section(water_integrity_edges_result, "integrity")["period_days"] == 29
    assert section(water_integrity_edges_result, "previous")["period"] == "2028-01"
