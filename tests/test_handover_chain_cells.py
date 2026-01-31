"""Handover chain cells: party, chain length, shipment coverage.

Same June scenario as test_handover_chain. Dispatch only gives,
Depot East and Customer only receive, and ship-c's thirty units
delivered with no recorded custody at all.
"""

from __future__ import annotations

import pytest
from conftest import Cli, SeedStore, dist
from test_handover_chain import seed_handover_scenario

from creamline.domain_handover_chain import handover_chain_report


@pytest.fixture()
def handover_cells_june(seeded: SeedStore) -> dict:
    """The June report, seeded once per cells test."""
    seed_handover_scenario(seeded)
    return handover_chain_report(seeded, "2026-06")


def test_party_cells_giving_receiving_sinks_sources(handover_cells_june: dict) -> None:
    party = handover_cells_june["cells"]["party"]
    dispatch = party["by_party"]["Dispatch"]
    assert dispatch["giving"] == 3
    assert dispatch["receiving"] == 0
    assert dispatch["warm_touched"] == 1
    assert dispatch["disputed_touched"] == 1
    assert dispatch["mean_temperature_mdeg"] == (5100 + 8200 + 4800) // 3
    assert party["by_party"]["CarrierCo"]["receiving"] == 2
    assert party["by_party"]["CarrierCo"]["giving"] == 0
    assert party["sink_parties"] == ["CarrierCo", "Customer", "Depot East", "Northgate Logistics"]
    assert party["source_parties"] == ["Dispatch", "OtherCarrier", "northgate logistics"]


def test_chain_cells_lengths_and_shipment_rows(handover_cells_june: dict) -> None:
    chain = handover_cells_june["cells"]["chain"]
    assert chain["shipments_touched"] == 3
    assert chain["chain_length"] == dist(3, 5, 1, 2, 1, 2)
    assert chain["single_handover_shipments"] == ["ship-e"]
    assert chain["longest_chain_shipments"] == ["ship-a", "ship-b"]
    ship_a = chain["by_shipment"]["ship-a"]
    assert ship_a["handovers"] == 2
    assert ship_a["by_status"] == {"confirmed": 2}
    assert ship_a["warmest_mdeg"] == 5600
    assert ship_a["seals_stated"] == 1
    assert chain["by_shipment"]["ship-b"]["seals_stated"] == 2
    assert chain["by_shipment"]["ship-e"]["seals_stated"] == 0


def test_shipment_cells_coverage_and_warm_units(handover_cells_june: dict) -> None:
    shipment = handover_cells_june["cells"]["shipment"]
    assert shipment["delivered_shipments"] == 3
    assert shipment["delivered_units"] == 65
    assert shipment["covered_shipments"] == 2
    assert shipment["coverage_bp"] == 6667
    assert shipment["uncovered_codes"] == ["ship-c"]
    assert shipment["uncovered_units"] == 30
    assert shipment["warm_shipments"] == ["ship-b"]
    assert shipment["warm_units"] == 15
    assert shipment["returned_beside"] == 0


def test_cli_handover_chain_period(cli_admin: Cli) -> None:
    distribution = cli_admin.group("distribution")
    payload = distribution.json("handover-chain", "2026-06")
    assert payload["period"] == "2026-06"
    assert payload["cohort"]["handovers"] == 0
    assert payload["gaps"]["signature"] is None
