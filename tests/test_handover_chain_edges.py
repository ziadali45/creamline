"""Handover chain edges: unstated seals, same-day links, disputes.

A chain with no seal stated at either link states nothing about
seal continuity; it is counted apart, never as held. A same-day
second handover has a zero custody gap. The June scenario's one
dispute, handed over 15 June, is fifteen days old at period end.
"""

from __future__ import annotations

import pytest
from conftest import SeedStore, dist
from test_cold_chain import seed_handover
from test_distribution import seed_shipment
from test_handover_chain import seed_handover_scenario

from creamline.domain_handover_chain import handover_chain_report


@pytest.fixture()
def handover_disputes_june(seeded: SeedStore) -> dict:
    """The June report over the main scenario, for dispute figures."""
    seed_handover_scenario(seeded)
    return handover_chain_report(seeded, "2026-06")


def test_dispute_age_and_warmth(handover_disputes_june: dict) -> None:
    disputes = handover_disputes_june["disputes"]
    assert disputes["disputed"] == 1
    assert disputes["disputed_codes"] == ["hand-b1"]
    assert disputes["dispute_age_days"] == dist(1, 15, 15, 15, 15, 15)
    assert disputes["disputed_warm"] == 1
    assert disputes["resolved"] == 0
    assert disputes["resolved_codes"] == []
    assert disputes["note_unstated_disputes"] == 0


def seed_unsealed_chain(store: SeedStore) -> None:
    """One shipment, two same-day handovers, no seal stated."""
    seed_shipment(store, "ship-unsealed", units=8, delivered_on="2026-06-10")
    store.move("shipment", "ship-unsealed", "delivered")
    rows = (
        ("hand-u1", "Dispatch", "CarrierCo", 5000),
        ("hand-u2", "CarrierCo", "Customer", 5100),
    )
    for code, giver, receiver, temperature in rows:
        unsealed_fields = {
            "shipment": "ship-unsealed",
            "handed_over_on": "2026-06-10",
            "from_party": giver,
            "to_party": receiver,
            "temperature_mdeg": temperature,
            "seal_number": None,
        }
        seed_handover(store, code, **unsealed_fields)


def test_unstated_seals_are_not_continuity(seeded: SeedStore) -> None:
    seed_unsealed_chain(seeded)
    links = handover_chain_report(seeded, "2026-06")["links"]
    assert links["links"] == 1
    assert links["seal_held"] == 0
    assert links["seal_break_codes"] == []
    assert links["seal_unstated_links"] == 1
    assert links["party_continuity_bp"] == 10_000
    assert links["same_day_links"] == 1
    assert links["custody_gap_days"] == dist(1, 0, 0, 0, 0, 0)
    assert links["warming_mdeg"] == dist(1, 100, 100, 100, 100, 100)


def test_resolved_dispute_closes_the_register(seeded: SeedStore) -> None:
    seed_shipment(seeded, "ship-resolved", units=6, delivered_on="2026-06-14")
    seeded.move("shipment", "ship-resolved", "delivered")
    resolved_fields = {
        "shipment": "ship-resolved",
        "handed_over_on": "2026-06-12",
        "from_party": "Dispatch",
        "to_party": "CarrierCo",
        "temperature_mdeg": 8400,
        "seal_number": "SEAL-R",
        "dispute_note": "warm on arrival",
    }
    seed_handover(seeded, "hand-resolved", **resolved_fields)
    seeded.move("cold_chain_handover", "hand-resolved", "disputed")
    seeded.update(
        "cold_chain_handover",
        "hand-resolved",
        dispute_note="assessed and released by QA",
    )
    seeded.move("cold_chain_handover", "hand-resolved", "resolved")
    disputes = handover_chain_report(seeded, "2026-06")["disputes"]
    assert disputes["disputed"] == 0
    assert disputes["resolved"] == 1
    assert disputes["resolved_codes"] == ["hand-resolved"]
    assert disputes["resolved_temperature_mdeg"] == dist(1, 8400, 8400, 8400, 8400, 8400)
