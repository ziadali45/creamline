"""Handover chain integrity: custody continuity in June.

Shipment ship-a passes Dispatch to Northgate Logistics on 10 June
at 5100 mdeg under seal SEAL-1, then northgate logistics (case
variant) to Depot East on 11 June at 5600 under the same seal:
party continuity, seal held, warming 500. Shipment ship-b passes
Dispatch to CarrierCo on 15 June at 8200 (warm, disputed), then
OtherCarrier to Customer on 17 June at 7900 under a different
seal: party break, seal break, cooling 300. Ship-c delivered with
no handover; ship-e has one unsealed handover; ship-d's clean
chain sits in May. Figures hand-computed from the seeds.
"""

from __future__ import annotations

import pytest
from conftest import QA, SeedStore, dist, refuses_period
from test_cold_chain import seed_handover
from test_distribution import seed_shipment

from creamline.domain_handover_chain import handover_chain_report

# code, units, delivered_on or None, final status
SHIPMENT_ROWS = (
    ("ship-a", 20, "2026-06-12", "delivered"),
    ("ship-b", 15, "2026-06-18", "delivered"),
    ("ship-c", 30, "2026-06-20", "delivered"),
    ("ship-d", 10, "2026-05-20", "delivered"),
    ("ship-e", 12, None, "loaded"),
)

# code, shipment, handed_over_on, from, to, temperature, seal, status
HANDOVER_ROWS = (
    ("hand-d1", "ship-d", "2026-05-18", "Dispatch", "CarrierCo", 5000, "S-D", "confirmed"),
    ("hand-d2", "ship-d", "2026-05-19", "CarrierCo", "Customer", 5200, "S-D", "confirmed"),
    (
        "hand-a1",
        "ship-a",
        "2026-06-10",
        "Dispatch",
        "Northgate Logistics",
        5100,
        "SEAL-1",
        "confirmed",
    ),
    (
        "hand-a2",
        "ship-a",
        "2026-06-11",
        "northgate logistics",
        "Depot East",
        5600,
        "SEAL-1",
        "confirmed",
    ),
    ("hand-b1", "ship-b", "2026-06-15", "Dispatch", "CarrierCo", 8200, "SEAL-9", "disputed"),
    ("hand-b2", "ship-b", "2026-06-17", "OtherCarrier", "Customer", 7900, "SEAL-10", "recorded"),
    ("hand-e1", "ship-e", "2026-06-22", "Dispatch", "CarrierCo", 4800, None, "recorded"),
)


def seed_handover_scenario(store: SeedStore) -> None:
    """Seed five shipments and seven handovers across May and June."""
    for code, units, delivered, status in SHIPMENT_ROWS:
        shipment_fields: dict[str, object] = {"units": units}
        if delivered is not None:
            shipment_fields["delivered_on"] = delivered
        seed_shipment(store, code, **shipment_fields)
        if status == "delivered":
            store.move("shipment", code, "delivered")
    for code, shipment, handed, giver, receiver, temperature, seal, status in HANDOVER_ROWS:
        handover_keys = ("shipment", "handed_over_on", "from_party", "to_party")
        handover_values = (shipment, handed, giver, receiver)
        handover_fields = dict(zip(handover_keys, handover_values, strict=True))
        handover_fields["temperature_mdeg"] = temperature
        if seal is not None:
            handover_fields["seal_number"] = seal
        else:
            handover_fields["seal_number"] = None
        if status == "disputed":
            handover_fields["dispute_note"] = "warm on arrival, assessing"
        seed_handover(store, code, **handover_fields)
        if status == "confirmed":
            store.move("cold_chain_handover", code, "confirmed", actor=QA)
        elif status == "disputed":
            store.move("cold_chain_handover", code, "disputed")


@pytest.fixture()
def handover_june(seeded: SeedStore) -> dict:
    """The June handover chain report over the seeded scenario."""
    seed_handover_scenario(seeded)
    return handover_chain_report(seeded, "2026-06")


def test_cohort_warmth_bands_and_disputes(handover_june: dict) -> None:
    cohort = handover_june["cohort"]
    assert cohort["handovers"] == 5
    assert cohort["shipments"] == 3
    assert cohort["by_status"] == {"confirmed": 2, "disputed": 1, "recorded": 2}
    assert cohort["warm_handovers"] == 1
    assert cohort["warm_share_bp"] == 2000
    assert cohort["warmest_mdeg"] == 8200
    assert cohort["temperature_mdeg"] == dist(5, 31_600, 6320, 5600, 4800, 8200)
    assert cohort["unsealed"] == 1
    assert cohort["disputed_codes"] == ["hand-b1"]
    assert cohort["temperature_bands"] == {
        "at_or_below_4000": 0,
        "4001_to_6000": 3,
        "6001_to_8000": 1,
        "above_8000": 1,
    }


def test_links_party_seal_warming_and_gaps(handover_june: dict) -> None:
    links = handover_june["links"]
    assert links["links"] == 2
    assert links["party_break_codes"] == ["hand-b2"]
    assert links["party_continuity_bp"] == 5000
    assert links["seal_held"] == 1
    assert links["seal_break_codes"] == ["hand-b2"]
    assert links["seal_unstated_links"] == 0
    assert links["warming_mdeg"] == dist(2, 200, 100, 100, -300, 500)
    assert links["warming_links"] == 1
    assert links["cooling_links"] == 1
    assert links["custody_gap_days"] == dist(2, 3, 1, 1, 1, 2)
    assert links["same_day_links"] == 0


def test_previous_period_clean_chain_delta(handover_june: dict) -> None:
    previous = handover_june["previous"]
    assert previous["period"] == "2026-05"
    assert previous["handovers"] == 2
    assert previous["links"] == 1
    assert previous["party_breaks"] == 0
    assert previous["seal_breaks"] == 0
    assert previous["delivered_shipments"] == 1
    assert previous["uncovered_shipments"] == 0
    assert previous["party_breaks_delta"] == 1
    assert previous["uncovered_units_delta"] == 30


def test_gaps_none_and_period_refuses(handover_june: dict, seeded: SeedStore) -> None:
    assert handover_june["gaps"] == {
        "handed_over_at": None,
        "vehicle": None,
        "signature": None,
        "seal_photograph": None,
        "custody_duration_minutes": None,
    }
    refuses_period(lambda: handover_chain_report(seeded, "2026-6"))


def test_empty_period_states_zeroes(seeded: SeedStore) -> None:
    report = handover_chain_report(seeded, "2026-06")
    assert report["cohort"]["handovers"] == 0
    assert report["cohort"]["warmest_mdeg"] is None
    assert report["links"]["links"] == 0
    assert report["links"]["party_continuity_bp"] is None
    assert report["cells"]["shipment"]["coverage_bp"] is None
