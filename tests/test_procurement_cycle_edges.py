"""Procurement cycle edges: empty, claim without order, leap February."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_procurement import seed_order
from test_procurement_depth import seed_claim, seed_requisition

from creamline.domain_procurement_cycle import procurement_cycle_report


def test_empty_store_states_zeroes_and_none_rates(seeded: SeedStore) -> None:
    procurement_cycle_edges_result = procurement_cycle_report(seeded, "2026-06")
    requisitions = section(procurement_cycle_edges_result, "requisitions")
    assert requisitions["requisitions"] == 0
    assert requisitions["ordered_bp"] is None
    assert requisitions["largest_estimate"] is None
    orders = section(procurement_cycle_edges_result, "orders")
    assert orders["orders"] == 0
    assert orders["unit_fulfilment_bp"] is None
    assert orders["value_fulfilment_bp"] is None
    claims = section(procurement_cycle_edges_result, "claims")
    assert claims["recovery_bp"] is None
    cycle = section(procurement_cycle_edges_result, "cycle")
    assert cycle["order_value_share_of_estimate_bp"] is None
    assert cycle["receipt_share_of_order_value_bp"] is None


def test_claim_without_order_has_no_lag(seeded: SeedStore) -> None:
    seed_order(seeded)
    seed_claim(
        seeded,
        "claim-loose",
        purchase_order=None,
        claimed_on="2026-06-20",
        kind="quality",
        claim_amount_cents=4000,
        recovered_cents=1000,
    )
    claims = section(procurement_cycle_report(seeded, "2026-06"), "claims")
    assert claims["claims"] == 1
    assert claims["recovery_bp"] == 2500
    assert claims["order_to_claim_days"] == dist(0, 0, None, None, None, None)


def test_leap_february_requisition_lead(seeded: SeedStore) -> None:
    seed_requisition(
        seeded,
        "req-leap",
        submitted_on="2028-02-01",
        needed_on="2028-02-29",
        urgency="normal",
        estimated_cost_cents=12_000,
    )
    procurement_cycle_edges_result = procurement_cycle_report(seeded, "2028-02")
    requisitions = section(procurement_cycle_edges_result, "requisitions")
    assert requisitions["lead_days"] == dist(1, 28, 28, 28, 28, 28)
    assert section(procurement_cycle_edges_result, "previous")["period"] == "2028-01"
