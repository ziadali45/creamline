"""Export integrity packs, pallets, inspections, and edges."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, section
from test_export_integrity import _cell, _dist, _export_scenario

from creamline.domain_export_integrity import export_integrity_report


def test_export_pack_pallet_and_inspection_agreement(seeded: SeedStore) -> None:
    _export_scenario(seeded)
    report = export_integrity_report(seeded, "2026-06")
    packs = section(report, "packs")
    assert packs["packs"] == 4
    assert packs["packs_by_status"] == {"opened": 1, "packed": 1, "sealed": 1, "shipped": 1}
    assert packs["gross_grams"] == 40000
    assert packs["net_grams"] == 37500
    assert packs["tare_grams"] == 2500
    assert packs["unsealed_packs"] == ["pack3", "pack4"]
    assert packs["without_seal_number"] == ["pack3"]
    assert packs["pack_lines"] == 6
    assert packs["line_weight_grams"] == 37500
    assert _dist(packs["net_fill_bp"]) == (4, 40000, 10000, 10000, 10000, 10000)
    assert packs["manifest_weight_grams"] == 37500
    assert packs["pack_net_vs_manifest_grams"] == 0
    assert packs["pallets"] == 4
    assert packs["pallets_by_status"] == {"built": 2, "wrapped": 2}
    assert _dist(packs["pallet_load_bp"]) == (4, 34355, 8588, 8583, 7500, 9688)
    assert packs["overloaded_pallets"] == []
    assert packs["inspections"] == 4
    assert packs["inspections_by_result"] == {"fail": 2, "pass": 2}
    assert packs["inspection_pass_bp"] == 5000
    assert packs["defect_count"] == 3
    assert packs["packs_latest_fail"] == ["pack3"]
    assert packs["packs_without_inspection"] == ["pack4"]
    assert packs["indicators_read"] == 3
    assert packs["indicators_triggered"] == 2
    assert packs["triggered_packs"] == ["pack2", "pack4"]
    by_pack = _cell(packs, "by_pack")
    first = _cell(by_pack, "pack1")
    assert first["weight_identity_ok"] is True
    assert first["line_weight_grams"] == 15000
    assert first["net_fill_bp"] == 10000
    assert first["latest_inspection"] == "pass"
    second = _cell(by_pack, "pack2")
    assert second["inspections"] == 2
    assert second["defect_count"] == 2
    assert second["triggered_indicators"] == 1
    assert _cell(by_pack, "pack3")["latest_inspection"] == "fail"
    by_pallet = _cell(packs, "by_pallet")
    pallet_one = _cell(by_pallet, "pal1")
    assert pallet_one["load_grams"] == 16000
    assert pallet_one["load_bp"] == 8000
    assert pallet_one["headroom_grams"] == 4000
    assert _cell(by_pallet, "pal2")["load_bp"] == 9688
    assert _cell(by_pallet, "pal3")["headroom_grams"] == 1000


def test_export_cycle_previous_and_gaps(seeded: SeedStore) -> None:
    _export_scenario(seeded)
    report = export_integrity_report(seeded, "2026-06")
    cycle = section(report, "cycle")
    assert cycle["shipped_in_period"] == 2
    assert cycle["prepared"] == 2
    assert cycle["document_complete_bp"] == 5000
    assert cycle["manifest_weight_grams"] == 37500
    assert cycle["pack_net_vs_manifest_grams"] == 0
    assert cycle["freight_cost_cents"] == 55000
    assert cycle["duty_variance_cents"] == -900
    assert cycle["triggered_packs"] == ["pack2", "pack4"]
    assert cycle["packs_latest_fail"] == ["pack3"]
    previous = section(report, "previous")
    assert previous["period"] == "2026-05"
    assert previous["shipped"] == 1
    assert previous["freight_bookings"] == 1
    assert previous["freight_cost_cents"] == 12000
    assert previous["customs_declarations"] == 1
    assert previous["packs"] == 1
    assert previous["inspections"] == 1
    assert previous["inspection_fails"] == 0
    assert previous["shipped_delta"] == 1
    assert previous["freight_cost_delta"] == 43000
    gaps = section(report, "gaps")
    assert gaps["exchange_rate_milli"] is None
    assert gaps["buyer_payment_cents"] is None
    assert gaps["arrival_condition"] is None
    assert gaps["carbon_grams"] is None
    basis = section(report, "basis")
    assert "manifest weight" in str(basis["freight"])
    assert "declared value" in str(basis["customs"])


def test_export_integrity_clean_august(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    make("customer", "cust-aug", name="August Buyer")
    make("packaging_run", "run-aug", product_name="Edam", packed_on="2026-08-01",
         units=20, unit_weight_grams=250, shelf_life_days=60)  # fmt: skip
    make("finished_lot", "lot-aug", run="run-aug", product_name="Edam", units=20,
         unit_weight_grams=250, packed_on="2026-08-01", expires_on="2026-09-30",
         unit_price_cents=450)  # fmt: skip
    make("export_consignment", "exp-aug", customer="cust-aug", destination_country="France",
         shipped_on="2026-08-10", carrier="SeaCo", customs_reference="FR-AUG")  # fmt: skip
    make("consignment_line", "line-aug", consignment="exp-aug", finished_lot="lot-aug", units=20)
    kinds = ("health_certificate", "certificate_of_origin", "invoice", "packing_list")
    for index, kind in enumerate(kinds):
        code = f"doc-aug-{index}"
        make("export_document", code, consignment="exp-aug", kind=kind, reference=code,
             issued_on="2026-08-05")  # fmt: skip
        move("export_document", code, "verified", actor=QA)
    make("freight_booking", "fr-aug", consignment="exp-aug", carrier="SeaCo", mode="sea",
         booked_on="2026-08-01", departs_on="2026-08-10", arrives_on="2026-08-17",
         freight_cost_cents=5000, insurance_cents=500)  # fmt: skip
    make("customs_declaration", "cu-aug", consignment="exp-aug",
         declaration_number="DEC-AUG", declared_on="2026-08-09",
         customs_value_cents=9000, duty_bp=1000, duty_paid_cents=900)  # fmt: skip
    move("customs_declaration", "cu-aug", "cleared", actor=QA)
    make("export_pallet", "pal-aug", consignment="exp-aug", position=1,
         stacked_on="2026-08-09", max_load_grams=10000)  # fmt: skip
    make("export_pack", "pack-aug", consignment="exp-aug", pack_number="P1",
         packed_on="2026-08-08", gross_grams=5500, tare_grams=500, net_grams=5000,
         seal_number="S-AUG", pallet="pal-aug")  # fmt: skip
    make("pack_line", "pl-aug", pack="pack-aug", finished_lot="lot-aug", units=20,
         unit_weight_grams=250)  # fmt: skip
    make("pack_inspection", "ins-aug", pack="pack-aug", inspected_on="2026-08-09",
         inspector="Mia", result="pass", defect_count=0)  # fmt: skip
    make("temperature_indicator", "ind-aug", pack="pack-aug", indicator_type="chemical",
         threshold_mdeg=8000, triggered=0, read_on="2026-08-17")  # fmt: skip
    move("temperature_indicator", "ind-aug", "read", actor=QA)
    move("export_pack", "pack-aug", "sealed", actor=QA)
    move("export_pallet", "pal-aug", "wrapped", actor=QA)
    move("export_pack", "pack-aug", "shipped", actor=QA)
    move("export_consignment", "exp-aug", "shipped", actor=QA)
    report = export_integrity_report(seeded, "2026-08")
    assert section(report, "consignments")["document_complete_bp"] == 10000
    assert section(report, "consignments")["manifest_weight_grams"] == 5000
    assert section(report, "freight")["duty_variance_cents"] == 0
    assert section(report, "packs")["pack_net_vs_manifest_grams"] == 0
    assert section(report, "packs")["triggered_packs"] == []
    assert section(report, "previous")["shipped"] == 0


def test_export_integrity_empty_period(seeded: SeedStore) -> None:
    report = export_integrity_report(seeded, "2026-06")
    assert section(report, "consignments")["cohort"] == 0
    assert section(report, "consignments")["document_complete_bp"] is None
    assert section(report, "freight")["freight_bookings"] == 0
    assert section(report, "packs")["packs"] == 0
    assert section(report, "packs")["inspection_pass_bp"] is None
    assert section(report, "gaps")["carbon_grams"] is None


def test_export_integrity_cli(cli_admin: Cli) -> None:
    visitors = cli_admin.group("visitors")
    report = visitors.json("export-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["consignments"]["cohort"] == 0
    assert report["gaps"]["buyer_payment_cents"] is None
    text = visitors.ok("export-integrity", "2026-06").out
    assert "carbon_grams" in text


def test_export_freight_and_customs_agreement(seeded: SeedStore) -> None:
    _export_scenario(seeded)
    report = export_integrity_report(seeded, "2026-06")
    freight = section(report, "freight")
    assert freight["freight_bookings"] == 4
    assert freight["live_freight"] == 3
    assert freight["freight_by_status"] == {"booked": 1, "cancelled": 1, "delivered": 2}
    assert freight["freight_by_mode"] == {"road": 1, "sea": 2}
    assert freight["freight_cost_cents"] == 55000
    assert freight["insurance_cents"] == 3500
    assert _dist(freight["transit_days"]) == (3, 17, 5, 7, 3, 7)
    assert _dist(freight["cost_per_kg_cents"]) == (3, 7000, 2333, 2000, 1000, 4000)
    by_carrier = _cell(freight, "by_carrier")
    sea = _cell(by_carrier, "SeaCo")
    assert sea["bookings"] == 2
    assert sea["freight_cost_cents"] == 40000
    assert _dist(sea["lead_days"]) == (2, 14, 7, 7, 7, 7)
    assert _cell(by_carrier, "RoadCo")["freight_cost_cents"] == 15000
    by_booking = _cell(freight, "by_booking")
    first = _cell(by_booking, "fr1")
    assert first["booking_lead_days"] == 9
    assert first["transit_days"] == 7
    assert first["cost_per_kg_cents"] == 2000
    assert _cell(by_booking, "fr3")["booking_lead_days"] == 26
    assert freight["customs_declarations"] == 4
    assert freight["customs_by_status"] == {"cleared": 2, "held": 1, "lodged": 1}
    assert freight["customs_value_cents"] == 72000
    assert freight["expected_duty_cents"] == 5300
    assert freight["duty_paid_cents"] == 4400
    assert freight["duty_variance_cents"] == -900
    assert freight["held_declarations"] == ["cu3"]
    by_declaration = _cell(freight, "by_declaration")
    assert _cell(by_declaration, "cu2")["duty_variance_cents"] == 100
    assert _cell(by_declaration, "cu3")["expected_duty_cents"] == 1000


def test_export_consignment_document_and_manifest(seeded: SeedStore) -> None:
    _export_scenario(seeded)
    report = export_integrity_report(seeded, "2026-06")
    consignments = section(report, "consignments")
    assert report["period"] == "2026-06"
    assert consignments["consignments"] == 6
    assert consignments["shipped_in_period"] == 2
    assert consignments["prepared"] == 2
    assert consignments["cohort"] == 4
    assert consignments["by_status"] == {
        "cancelled": 1,
        "delivered": 1,
        "prepared": 2,
        "shipped": 2,
    }
    assert consignments["shipped_by_destination"] == {"France": 1, "Germany": 1}
    assert consignments["prepared_by_destination"] == {"France": 1, "Spain": 1}
    assert consignments["carriers"] == ["RoadCo", "SeaCo"]
    assert consignments["without_customs_reference"] == ["exp3"]
    assert consignments["documents_issued_in_period"] == 15
    assert consignments["documents_by_kind"] == {
        "certificate_of_origin": 4,
        "health_certificate": 4,
        "invoice": 4,
        "packing_list": 3,
    }
    assert consignments["documents_by_status"] == {"prepared": 2, "rejected": 1, "verified": 12}
    assert consignments["document_complete"] == ["exp1", "exp2"]
    assert consignments["document_complete_bp"] == 5000
    assert consignments["missing_document_consignments"] == ["exp3", "exp4"]
    assert consignments["manifest_lines"] == 6
    assert consignments["manifest_units"] == 90
    assert consignments["manifest_weight_grams"] == 37500
    assert consignments["manifest_value_cents"] == 72000
    by_consignment = _cell(consignments, "by_consignment")
    first = _cell(by_consignment, "exp1")
    assert first["document_complete"] is True
    assert first["units"] == 50
    assert first["weight_grams"] == 15000
    assert first["value_cents"] == 29000
    assert first["lots"] == ["lot-a", "lot-b"]
    third = _cell(by_consignment, "exp3")
    assert third["missing_documents"] == ["certificate_of_origin", "invoice", "packing_list"]
    assert third["weight_grams"] == 2500
    by_lot = _cell(consignments, "by_lot")
    lot_a = _cell(by_lot, "lot-a")
    assert lot_a["packed_units"] == 50
    assert lot_a["packed_bp"] == 5000
    assert lot_a["weight_grams"] == 12500
    assert lot_a["value_cents"] == 25000
    assert _cell(by_lot, "lot-b")["packed_bp"] == 7500
    assert _cell(by_lot, "lot-c")["consignments"] == ["exp2", "exp4"]


def test_export_destination_and_customer_cells(seeded: SeedStore) -> None:
    _export_scenario(seeded)
    report = export_integrity_report(seeded, "2026-06")
    consignments = section(report, "consignments")
    by_destination = _cell(consignments, "by_destination")
    france = _cell(by_destination, "France")
    assert france["consignments"] == 2
    assert france["by_status"] == {"prepared": 1, "shipped": 1}
    assert france["units"] == 60
    assert france["weight_grams"] == 17500
    assert france["value_cents"] == 34000
    assert france["document_complete"] == 1
    assert france["customers"] == ["cust-a"]
    assert france["carriers"] == ["SeaCo"]
    germany = _cell(by_destination, "Germany")
    assert germany["consignments"] == 1
    assert germany["by_status"] == {"delivered": 1}
    assert germany["units"] == 25
    assert germany["weight_grams"] == 15000
    assert germany["value_cents"] == 28000
    assert germany["document_complete"] == 1
    spain = _cell(by_destination, "Spain")
    assert spain["consignments"] == 1
    assert spain["document_complete"] == 0
    assert spain["carriers"] == ["AirCo"]
    by_customer = _cell(consignments, "by_customer")
    alpha = _cell(by_customer, "cust-a")
    assert alpha["consignments"] == 2
    assert alpha["destinations"] == ["France"]
    assert alpha["units"] == 60
    assert alpha["weight_grams"] == 17500
    assert alpha["value_cents"] == 34000
    assert alpha["document_complete"] == 1
    assert alpha["missing_document_consignments"] == ["exp3"]
    beta = _cell(by_customer, "cust-b")
    assert beta["consignments"] == 1
    assert beta["destinations"] == ["Germany"]
    assert beta["missing_document_consignments"] == []
    gamma = _cell(by_customer, "cust-c")
    assert gamma["consignments"] == 1
    assert gamma["destinations"] == ["Spain"]
    assert gamma["value_cents"] == 10000
    assert gamma["missing_document_consignments"] == ["exp4"]
