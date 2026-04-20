"""Input expiry edges: empty, leap February, overdue active lot."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_storage import seed_culture

from creamline.domain_input_expiry import input_expiry_report


def test_empty_store_states_zeroes(seeded: SeedStore) -> None:
    input_expiry_edges_result = input_expiry_report(seeded, "2026-06")
    cultures = section(input_expiry_edges_result, "cultures")
    assert cultures["lots"] == 0
    assert cultures["active_doses_held"] == 0
    assert cultures["shelf_life_days"] == dist(0, 0, None, None, None, None)
    rennet = section(input_expiry_edges_result, "rennet")
    assert rennet["active_remaining_ml"] == 0
    assert rennet["mean_strength_imcu"] is None
    wastage = section(input_expiry_edges_result, "wastage")
    assert wastage["expired_culture_lots"] == 0
    assert wastage["expiry_share_of_active_culture_doses_bp"] is None


def test_leap_february_shelf_life(seeded: SeedStore) -> None:
    seed_culture(seeded, "cult-leap", received_on="2028-02-01", expires_on="2028-02-29", doses=4)
    cultures = section(input_expiry_report(seeded, "2028-02"), "cultures")
    assert cultures["received_in_period"] == 1
    assert cultures["shelf_life_days"] == dist(1, 28, 28, 28, 28, 28)
    assert cultures["expiring_codes"] == ["cult-leap"]
    assert cultures["expiry_buckets"] == {"within_30d": 1}


def test_overdue_active_lot_is_at_risk(seeded: SeedStore) -> None:
    seed_culture(seeded, "cult-overdue", received_on="2026-05-01", expires_on="2026-06-10", doses=6)
    input_expiry_edges_result = input_expiry_report(seeded, "2026-06")
    cultures = section(input_expiry_edges_result, "cultures")
    assert cultures["overdue_active_codes"] == ["cult-overdue"]
    assert cultures["expiry_buckets"] == {"overdue": 1}
    assert section(input_expiry_edges_result, "wastage")["culture_doses_at_risk_30d"] == 6
    assert section(input_expiry_edges_result, "wastage")["expired_culture_lots"] == 0
