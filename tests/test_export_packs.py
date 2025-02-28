"""Export packs: weight identity, sealing, inspection gate, readiness."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, Cli, SeedStore, refuses, seeder
from test_packaging import seed_lot
from test_visitors import seed_consignment

from creamline.domain_export_pack_reports import export_readiness, pack_manifest, pack_register

seed_pack = seeder(
    "export_pack",
    {
        "consignment": "exp-1",
        "pack_number": "P-001",
        "packed_on": "2026-06-10",
        "gross_grams": 10_500,
        "tare_grams": 500,
        "net_grams": 10_000,
    },
    code="pack-1",
)
seed_line = seeder(
    "pack_line",
    {"pack": "pack-1", "finished_lot": "lot-1", "units": 20, "unit_weight_grams": 500},
    code="line-1",
)
seed_pallet = seeder(
    "export_pallet",
    {"consignment": "exp-1", "position": 1, "stacked_on": "2026-06-10", "max_load_grams": 50_000},
    code="pallet-1",
)
seed_inspection = seeder(
    "pack_inspection",
    {"pack": "pack-1", "inspected_on": "2026-06-11", "inspector": "quinn", "result": "pass"},
    code="insp-1",
)
seed_indicator = seeder(
    "temperature_indicator",
    {"pack": "pack-1", "indicator_type": "chemical", "threshold_mdeg": 8000},
    code="ind-1",
)


def _sealed_pack(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_pack(seeded, seal_number="SEAL-1")
    seeded.move("export_pack", "pack-1", "sealed")


def test_pack_weight_identity_and_live_number(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    with refuses("export_pack_weight_identity"):
        seed_pack(seeded, gross_grams=10_400)
    seed_pack(seeded)
    with refuses("export_pack_number_live"):
        seed_pack(seeded, "pack-2")
    seed_pack(seeded, "pack-2", pack_number="P-002")
    assert seeded.get("export_pack", "pack-2")["status"] == "packed"


def test_pack_lines_bounded_by_net_and_lot_weight(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_lot(seeded)
    seed_pack(seeded)
    with refuses("pack_line_unit_weight"):
        seed_line(seeded, unit_weight_grams=450, units=10)
    with refuses("pack_line_exceeds_net"):
        seed_line(seeded, units=21)
    seed_line(seeded)
    with refuses("pack_line_exceeds_net"):
        seed_line(seeded, "line-2", units=1)
    seeded.move("pack_line", "line-1", "removed")
    seed_line(seeded, "line-2", units=12)
    manifest = pack_manifest(seeded, "exp-1")
    assert manifest["packs"][0]["line_units"] == 12  # type: ignore[index]
    assert manifest["unaccounted_grams"] == 4_000


def test_sealing_needs_seal_and_lines_freeze(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_lot(seeded)
    seed_pack(seeded)
    with refuses("export_pack_seal_missing"):
        seeded.move("export_pack", "pack-1", "sealed")
    seeded.update("export_pack", "pack-1", {"seal_number": "SEAL-9"}, MAKER)
    seeded.move("export_pack", "pack-1", "sealed")
    with refuses("export_pack_not_open"):
        seed_line(seeded)
    seeded.move("export_pack", "pack-1", "opened")
    seed_line(seeded, units=4)
    seeded.move("export_pack", "pack-1", "sealed")
    assert seeded.get("export_pack", "pack-1")["seal_number"] == "SEAL-9"


def test_shipping_gate_inspection_and_indicator(seeded: SeedStore) -> None:
    _sealed_pack(seeded)
    with refuses("export_pack_inspection_gate"):
        seeded.move("export_pack", "pack-1", "shipped")
    seed_inspection(seeded, result="fail", defect_count=2)
    with refuses("export_pack_inspection_gate"):
        seeded.move("export_pack", "pack-1", "shipped")
    seed_inspection(seeded, "insp-2", inspected_on="2026-06-12")
    seed_indicator(seeded, triggered=1, read_on="2026-06-12")
    seeded.move("temperature_indicator", "ind-1", "read")
    with refuses("export_pack_indicator_triggered"):
        seeded.move("export_pack", "pack-1", "shipped")
    assert seeded.get("export_pack", "pack-1")["status"] == "sealed"
    readiness = export_readiness(seeded, date(2026, 6, 12))
    assert readiness["consignments"][0]["blockers"] == [  # type: ignore[index]
        "pack P-001 has a triggered temperature indicator"
    ]


def test_inspection_verdict_consistency(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_pack(seeded)
    with refuses("pack_inspection_pass_with_defects"):
        seed_inspection(seeded, defect_count=1)
    with refuses("pack_inspection_fail_without_defects"):
        seed_inspection(seeded, result="fail")
    with refuses("pack_inspection_before_packing"):
        seed_inspection(seeded, inspected_on="2026-06-09")
    seed_inspection(seeded, result="fail", defect_count=3, notes="crushed corner")
    assert seeded.get("pack_inspection", "insp-1")["defect_count"] == 3


def test_pallet_position_load_and_wrap_gate(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_pallet(seeded, max_load_grams=15_000)
    with refuses("export_pallet_position_live"):
        seed_pallet(seeded, "pallet-2")
    with refuses("export_pallet_empty"):
        seeded.move("export_pallet", "pallet-1", "wrapped")
    seed_pack(seeded, pallet="pallet-1")
    with refuses("export_pallet_overloaded"):
        seed_pack(seeded, "pack-2", pack_number="P-002", pallet="pallet-1")
    with refuses("export_pallet_unsealed_packs"):
        seeded.move("export_pallet", "pallet-1", "wrapped")
    seeded.update("export_pack", "pack-1", {"seal_number": "SEAL-1"}, MAKER)
    seeded.move("export_pack", "pack-1", "sealed")
    seeded.move("export_pallet", "pallet-1", "wrapped")
    manifest = pack_manifest(seeded, "exp-1")
    assert manifest["pallets"][0]["headroom_grams"] == 4_500  # type: ignore[index]
    assert manifest["sealed_packs"] == 1


def test_indicator_read_once(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    seed_pack(seeded)
    with refuses("temperature_indicator_triggered_unread"):
        seed_indicator(seeded, triggered=1)
    seed_indicator(seeded)
    with refuses("temperature_indicator_read_on_missing"):
        seeded.move("temperature_indicator", "ind-1", "read")
    seeded.update("temperature_indicator", "ind-1", {"read_on": "2026-06-15"}, MAKER)
    seeded.move("temperature_indicator", "ind-1", "read")
    with refuses("temperature_indicator_already_read"):
        seeded.update("temperature_indicator", "ind-1", {"triggered": 1}, MAKER)


def test_readiness_and_register_reports(seeded: SeedStore) -> None:
    _sealed_pack(seeded)
    readiness = export_readiness(seeded, date(2026, 6, 12))
    assert readiness["ready_consignments"] == 0
    assert readiness["consignments"][0]["blockers"] == ["pack P-001 has no inspection"]  # type: ignore[index]
    seed_inspection(seeded)
    readiness = export_readiness(seeded, date(2026, 6, 12))
    assert readiness["ready_consignments"] == 1
    register = pack_register(seeded, "2026-06")
    assert register["packs"] == 1
    assert register["gross_grams"] == 10_500
    assert register["inspections_by_result"] == {"pass": 1}
    assert pack_register(seeded, "2026-07")["packs"] == 0


def test_export_pack_cli(cli_admin: Cli) -> None:
    cli_admin.group("sales").add("customer", "deli", name="Deli Co")
    visitors = cli_admin.group("visitors")
    visitors.add(
        "export-consignment",
        "exp-1",
        customer="deli",
        destination_country="FR",
        customs_reference="CUS-42",
    )
    visitors.add(
        "export-pack",
        "pack-1",
        consignment="exp-1",
        pack_number="P-001",
        packed_on="2026-06-10",
        gross_grams=10_500,
        tare_grams=500,
        net_grams=10_000,
        seal_number="SEAL-1",
    )
    manifest = visitors.json("pack-manifest", "exp-1")
    assert manifest["pack_count"] == 1
    assert manifest["total_net_grams"] == 10_000
    readiness = visitors.json("export-readiness")
    assert readiness["blocked_consignments"] == 1
    register = visitors.json("pack-register", "2026-06")
    assert register["packs"] == 1
