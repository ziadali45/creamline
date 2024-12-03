"""Environment depth: refrigerant CO2e, meter arithmetic, spill closure."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_environment_depth import (
    discharge_compliance,
    refrigerant_report,
    spill_register,
    water_usage,
)

seed_refrigerant = seeder(
    "refrigerant_event",
    {
        "system_name": "Cold store 1",
        "refrigerant": "r404a",
        "serviced_on": "2026-06-10",
        "added_grams": 2000,
        "leak_found": 1,
        "engineer": "CoolCo",
    },
    code="ref-1",
)
seed_reading = seeder(
    "water_meter_reading",
    {"meter": "main", "read_on": "2026-05-31", "reading_ml": 10_000_000},
    code="wm-1",
)
seed_spill = seeder(
    "chemical_spill",
    {
        "occurred_on": "2026-06-11",
        "substance": "caustic soda",
        "volume_ml": 5000,
        "location": "CIP room",
        "reached_drain": 1,
        "cleanup_cost_cents": 12_000,
    },
    code="spill-1",
)
seed_discharge = seeder(
    "effluent_discharge",
    {
        "discharged_on": "2026-06-12",
        "volume_ml": 2_000_000,
        "bod_mg_per_litre": 200,
        "cod_mg_per_litre": 400,
        "suspended_solids_mg_per_litre": 300,
        "ph_centi": 720,
    },
    code="dis-1",
)


def test_refrigerant_net_co2e_and_visit_rules(seeded: SeedStore) -> None:
    seed_refrigerant(seeded)
    seed_refrigerant(
        seeded,
        "ref-2",
        system_name="Chiller",
        refrigerant="r449a",
        serviced_on="2026-06-18",
        added_grams=0,
        recovered_grams=1000,
        leak_found=0,
    )
    with refuses("refrigerant_both_ways"):
        seed_refrigerant(seeded, "ref-3", recovered_grams=500)
    with refuses("refrigerant_large_charge"):
        seed_refrigerant(seeded, "ref-4", added_grams=9000, leak_found=0)
    report = refrigerant_report(seeded, "2026-06")
    assert report["visits"] == 2
    assert report["total_net_grams"] == 1000
    # 2000g R404A at GWP 3922 = 7844kg; minus 1000g R449A at 1397 = 1397kg
    assert report["total_co2e_kg"] == 7844 - 1397
    by_gas = {row["refrigerant"]: row for row in report["by_refrigerant"]}  # type: ignore[union-attr]
    assert by_gas["r404a"]["leaks_found"] == 1
    assert by_gas["r449a"]["net_grams"] == -1000
    assert report["systems_serviced"] == 2


def test_water_meter_monotonic_and_usage(seeded: SeedStore) -> None:
    seed_reading(seeded)
    seed_reading(seeded, "wm-2", read_on="2026-06-30", reading_ml=13_500_000)
    seed_reading(
        seeded, "wm-boiler", meter="boiler", read_on="2026-06-15", reading_ml=800_000, estimated=1
    )
    with refuses("water_reading_backwards"):
        seed_reading(seeded, "wm-3", read_on="2026-07-15", reading_ml=13_000_000)
    with refuses("water_reading_duplicate"):
        seed_reading(seeded, "wm-4", read_on="2026-06-30", reading_ml=13_600_000)
    usage = water_usage(seeded, "2026-06")
    meters = {row["meter"]: row for row in usage["meters"]}  # type: ignore[union-attr]
    assert meters["main"]["usage_ml"] == 3_500_000
    assert meters["main"]["opening_is_first_reading"] is False
    assert meters["boiler"]["usage_ml"] == 0
    assert meters["boiler"]["opening_is_first_reading"] is True
    assert meters["boiler"]["estimated_readings"] == 1
    assert usage["total_usage_ml"] == 3_500_000
    assert usage["water_per_milk_bp"] == 0  # no intake recorded in period


def test_spill_drain_notification_gates_closure(seeded: SeedStore) -> None:
    seed_spill(seeded)
    seeded.move("chemical_spill", "spill-1", "contained")
    with refuses("spill_authority_not_notified"):
        seeded.move("chemical_spill", "spill-1", "closed")
    register = spill_register(seeded, date(2026, 6, 20))
    assert register["open_count"] == 1
    assert register["awaiting_authority_notification"] == 1
    assert register["volume_by_substance_ml"] == {"caustic soda": 5000}
    seeded.update("chemical_spill", "spill-1", {"authority_notified": 1}, "mia")
    assert seeded.move("chemical_spill", "spill-1", "closed")["status"] == "closed"
    seed_spill(
        seeded,
        "spill-2",
        substance="peracetic acid",
        volume_ml=750,
        location="vat room",
        reached_drain=0,
        cleanup_cost_cents=900,
    )
    register = spill_register(seeded, date(2026, 6, 20))
    assert register["closed_count"] == 1
    assert register["cleanup_cost_cents"] == 12_900
    assert register["total_volume_ml"] == 5750


def test_discharge_loads_and_breach_days(seeded: SeedStore) -> None:
    seed_discharge(seeded)
    seed_discharge(
        seeded,
        "dis-2",
        discharged_on="2026-06-13",
        volume_ml=1_000_000,
        bod_mg_per_litre=300,
        cod_mg_per_litre=450,
        suspended_solids_mg_per_litre=500,
        ph_centi=950,
    )
    report = discharge_compliance(seeded, "2026-06")
    assert report["discharge_days"] == 2
    assert report["total_volume_ml"] == 3_000_000
    assert report["average_daily_ml"] == 1_500_000
    # BOD load: 2,000,000ml x 200mg/L = 400g; plus 1,000,000 x 300 = 300g
    assert report["bod_load_grams"] == 700
    assert report["cod_load_grams"] == 800 + 450
    assert report["solids_load_grams"] == 600 + 500
    assert report["peak_bod_mg_per_litre"] == 300
    assert report["compliant_share_bp"] == 5000
    breach = report["breach_days"][0]  # type: ignore[index]
    assert breach["code"] == "dis-2"
    assert len(breach["breaches"]) == 3  # BOD, solids, pH; COD inside consent


def test_environment_depth_cli(cli_admin: Cli) -> None:
    environment = cli_admin.group("environment")
    environment.ok(
        "refrigerant-event",
        "add",
        "--code",
        "ref-cli",
        "--system-name",
        "Cold store 2",
        "--refrigerant",
        "co2",
        "--serviced-on",
        "2026-06-10",
        "--added-grams",
        "3000",
        "--leak-found",
        "true",
    )
    report = environment.json("refrigerant", "2026-06")
    assert report["total_net_grams"] == 3000
    assert report["total_co2e_kg"] == 3  # CO2 GWP is 1 by definition
    assert environment.json("water-usage", "2026-06")["total_usage_ml"] == 0
    assert environment.json("discharge", "2026-06")["discharge_days"] == 0
    assert environment.json("spills", "--on", "2026-06-20")["open_count"] == 0
