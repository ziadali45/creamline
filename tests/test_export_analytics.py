"""Export lane analytics: freight per kg, lead, documents, quality."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore
from test_export_packs import seed_indicator, seed_inspection, seed_line, seed_pack, seed_pallet
from test_packaging import seed_lot
from test_visitors import seed_consignment, seed_consignment_line, seed_document
from test_visitors_depth import seed_customs, seed_freight

from creamline.domain_export_analytics import export_lane_report


def _shipped_france(seeded: SeedStore) -> None:
    seed_consignment(seeded, shipped_on="2026-06-16")
    seed_lot(seeded, "lot-1", units=100)
    seed_consignment_line(seeded, "line-1", units=60)
    issued = {
        "health_certificate": "2026-06-09",
        "certificate_of_origin": "2026-06-10",
        "invoice": "2026-06-11",
        "packing_list": "2026-06-17",
    }
    for index, (kind, on) in enumerate(issued.items()):
        seed_document(seeded, f"doc-{index}", kind=kind, reference=f"FR-{index}", issued_on=on)
        seeded.move("export_document", f"doc-{index}", "verified", actor=ADMIN)
    seeded.move("export_consignment", "exp-1", "shipped")


def _germany(seeded: SeedStore) -> None:
    seeded.make("export_consignment", "exp-2", customer="deli", destination_country="DE")


def _lanes(seeded: SeedStore) -> dict:
    report = export_lane_report(seeded, "2026-06")
    assert report["consignments"] == 2
    return {lane["destination_country"]: lane for lane in report["lanes"]}


def _france_lane(seeded: SeedStore) -> dict:
    return _lanes(seeded)["FR"]


def test_lane_freight_lead_and_documents(seeded: SeedStore) -> None:
    _shipped_france(seeded)
    _germany(seeded)
    seed_freight(seeded)
    seed_freight(
        seeded,
        "freight-2",
        carrier="SeaCold",
        mode="sea",
        booked_on="2026-06-11",
        departs_on="2026-06-20",
        arrives_on=None,
        freight_cost_cents=5_000,
        insurance_cents=0,
    )
    lane = _france_lane(seeded)
    assert lane["manifest_weight_grams"] == 30_000
    assert lane["consignment_units"] == 60
    assert lane["freight_cents"] == 30_000
    assert lane["freight_cents_per_kg"] == 1_000
    assert lane["freight_by_mode"] == {"road": 1, "sea": 1}
    assert lane["freight_by_status"] == {"booked": 2}
    assert lane["insurance_cents_per_kg"] == 50
    assert lane["documents_by_status"] == {"verified": 4}
    assert lane["documents_verified"] == 4
    assert lane["booked_to_depart_days"]["median"] == 7
    assert lane["booked_to_depart_days"]["max"] == 9
    assert lane["depart_to_arrive_days"]["median"] == 3
    assert lane["depart_to_arrive_days"]["missing_end"] == 1
    assert lane["booked_to_shipped_days"]["median"] == 5
    assert lane["documents_complete"] == 1
    assert lane["documents_issued_after_ship"] == [
        {
            "consignment": "exp-1",
            "kind": "packing_list",
            "issued_on": "2026-06-17",
            "shipped_on": "2026-06-16",
        }
    ]


def test_lane_customs_packs_pallets_indicators(seeded: SeedStore) -> None:
    _shipped_france(seeded)
    _germany(seeded)
    seed_customs(seeded)
    seeded.move("customs_declaration", "cus-1", "held")
    seed_customs(
        seeded,
        "cus-2",
        declaration_number="FR-2026-002",
        declared_on="2026-06-20",
        customs_value_cents=50_000,
        duty_bp=800,
        duty_paid_cents=3_500,
    )
    seeded.move("customs_declaration", "cus-2", "cleared")
    seed_pallet(seeded)
    seed_pallet(seeded, "pallet-2", position=2, max_load_grams=10_000)
    seed_pack(seeded, pallet="pallet-1")
    seed_line(seeded)
    seed_pack(
        seeded, "pack-2", pack_number="P-002", gross_grams=9_500, net_grams=9_000, pallet="pallet-1"
    )
    seed_inspection(seeded, result="fail", defect_count=2)
    seed_inspection(seeded, "insp-2", inspected_on="2026-06-12")
    seed_inspection(seeded, "insp-3", pack="pack-2")
    seed_indicator(seeded)
    seeded.update("temperature_indicator", "ind-1", triggered=1, read_on="2026-06-18")
    seeded.move("temperature_indicator", "ind-1", "read")
    seed_indicator(seeded, "ind-2", pack="pack-2", indicator_type="electronic")
    seeded.update("temperature_indicator", "ind-2", read_on="2026-06-18")
    seeded.move("temperature_indicator", "ind-2", "read")
    lane = _france_lane(seeded)
    assert lane["customs_held_bp"] == 5_000
    assert lane["customs_rejected_bp"] is None
    assert lane["customs_held_age_days"]["median"] == 16
    assert lane["customs_held_value_cents"] == 85_000
    assert lane["customs_expected_duty_cents"] == 14_200
    assert lane["customs_duty_paid_cents"] == 13_700
    assert lane["pack_line_weight_grams"] == 10_000
    assert lane["first_pass_bp"] == 5_000
    assert lane["reinspections"] == 1
    assert lane["defects_found"] == 2
    assert lane["pallet_load_grams"] == 20_000
    assert lane["pallet_utilisation_bp"] == 3_333
    assert lane["empty_pallets"] == ["pallet-2"]
    assert lane["indicators_triggered_bp"] == 5_000
    assert lane["triggered_packs"] == ["pack-1"]
    assert lane["sealed_packs"] == 0
    assert lane["packs_without_pallet"] == []
    assert lane["packs_by_status"] == {"packed": 2}


def test_prepared_lane_incomplete_and_basis_gaps(seeded: SeedStore) -> None:
    _shipped_france(seeded)
    _germany(seeded)
    report = export_lane_report(seeded, "2026-06")
    germany = _lanes(seeded)["DE"]
    assert germany["without_freight"] == ["exp-2"]
    assert germany["freight_cents_per_kg"] is None
    assert germany["documents_incomplete"][0]["missing_kinds"] == [
        "health_certificate",
        "certificate_of_origin",
        "invoice",
        "packing_list",
    ]
    assert "expires_on" in report["basis"]["document_expiry_gap"]
    assert "rejected" in report["basis"]["customs_gap"]
    may = export_lane_report(seeded, "2026-05")
    assert [lane["destination_country"] for lane in may["lanes"]] == ["DE"]


def test_export_lanes_cli(cli_admin: Cli) -> None:
    cli_admin.group("sales").add("customer", "deli", name="Deli Co")
    visitors = cli_admin.group("visitors")
    visitors.add("export-consignment", "exp-cli", customer="deli", destination_country="NL")
    report = visitors.json("export-lanes", "2026-06")
    assert report["consignments"] == 1
    assert report["lanes"][0]["destination_country"] == "NL"
    assert len(report["lanes"][0]["documents_incomplete"][0]["missing_kinds"]) == 4
