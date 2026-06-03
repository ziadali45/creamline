"""Utility integrity cells: distributions and per-utility detail."""

from __future__ import annotations

from conftest import SeedStore, section
from test_utility_integrity import _utility_scenario
from test_utility_integrity_edges import _august_scenario

from creamline.domain_utility_integrity import utility_integrity_report


def test_utility_integrity_june_distributions(seeded: SeedStore) -> None:
    _utility_scenario(seeded)
    june_cells_result = utility_integrity_report(seeded, "2026-06")
    by_utility = section(section(june_cells_result, "readings"), "by_utility")
    elec_quantity = section(section(by_utility, "electricity_kwh"), "quantity_per_reading")
    assert elec_quantity["count"] == 3
    assert elec_quantity["total"] == 1500
    assert elec_quantity["median"] == 500
    assert elec_quantity["min"] == 400
    assert elec_quantity["max"] == 600
    water_quantity = section(section(by_utility, "water_litres"), "quantity_per_reading")
    assert water_quantity["count"] == 2
    assert water_quantity["total"] == 50_000
    assert water_quantity["median"] == 25_000
    june_daily_cells = section(june_cells_result, "daily_readings")
    elec_daily_dist = section(section(june_daily_cells, "electricity_kwh"), "daily_quantity")
    assert elec_daily_dist["count"] == 3
    assert elec_daily_dist["mean"] == 500
    gas_daily = section(june_daily_cells, "gas_m3")
    assert gas_daily["days"] == 1
    assert gas_daily["peak_day"] == "2026-06-10"
    assert gas_daily["quiet_day"] == "2026-06-10"
    assert gas_daily["weekend_quantity"] == 0
    june_contract_cells = section(june_cells_result, "contracts")
    standing_dist = section(june_contract_cells, "standing_charge_cents_per_day")
    assert standing_dist["count"] == 2
    assert standing_dist["total"] == 170
    assert standing_dist["min"] == 50
    assert standing_dist["max"] == 120
    renewable_dist = section(june_contract_cells, "renewable_bp")
    assert renewable_dist["total"] == 8000
    assert renewable_dist["median"] == 4000
    june_peak_cells = section(june_cells_result, "peaks")
    elec_peak_dist = section(
        section(section(june_peak_cells, "by_utility"), "electricity_kwh"), "peak_units"
    )
    assert elec_peak_dist["count"] == 2
    assert elec_peak_dist["total"] == 330
    assert elec_peak_dist["max"] == 180
    elec_duration = section(
        section(section(june_peak_cells, "by_utility"), "electricity_kwh"), "duration_minutes"
    )
    assert elec_duration["total"] == 75
    assert elec_duration["median"] == 37
    june_spill_cells = section(june_cells_result, "spills")
    assert june_spill_cells["spills_by_location"] == {"cip-room": 2, "lab": 1}
    volume_dist = section(june_spill_cells, "volume_per_spill_ml")
    assert volume_dist["count"] == 3
    assert volume_dist["total"] == 26_000
    assert volume_dist["median"] == 5_000
    assert volume_dist["min"] == 1_000
    assert volume_dist["max"] == 20_000
    june_supplier_cells = section(june_cells_result, "suppliers")
    june_by_supplier = section(june_supplier_cells, "by_supplier")
    assert section(june_by_supplier, "VoltCo")["contracts"] == 1
    assert section(june_by_supplier, "VoltCo")["utilities"] == ["electricity_kwh"]
    assert section(june_by_supplier, "VoltCo")["active_contracts"] == 1
    assert section(june_by_supplier, "VoltCo")["standing_charge_cents_per_day"] == 120
    assert section(june_by_supplier, "AquaCo")["utilities"] == ["water_litres"]
    assert section(june_by_supplier, "AquaCo")["billed_units"] == 48_000
    assert section(june_by_supplier, "AquaCo")["renewable_bp_max"] == 0


def test_utility_integrity_august_cells(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    august_cells_result = utility_integrity_report(seeded, "2026-08")
    by_utility = section(section(august_cells_result, "readings"), "by_utility")
    steam_quantity = section(section(by_utility, "steam_kg"), "quantity_per_reading")
    assert steam_quantity["count"] == 2
    assert steam_quantity["total"] == 2_000
    assert steam_quantity["median"] == 1_000
    assert steam_quantity["min"] == 0
    june_daily_cells = section(section(august_cells_result, "daily_readings"), "steam_kg")
    daily_dist = section(june_daily_cells, "daily_quantity")
    assert daily_dist["count"] == 2
    assert daily_dist["mean"] == 1_000
    assert june_daily_cells["weekend_quantity"] == 0
    june_contract_cells = section(august_cells_result, "contracts")
    assert june_contract_cells["contracts_by_utility"] == {"steam_kg": 1}
    assert june_contract_cells["suppliers"] == 1
    assert june_contract_cells["meters"] == 1
    assert june_contract_cells["utilities_without_contract"] == [
        "electricity_kwh",
        "gas_m3",
        "water_litres",
    ]
    june_supplier_cells = section(august_cells_result, "suppliers")
    assert june_supplier_cells["suppliers"] == 1
    steam_supplier = section(section(june_supplier_cells, "by_supplier"), "SteamCo")
    assert steam_supplier["contracts"] == 1
    assert steam_supplier["bills"] == 1
    assert steam_supplier["billed_cents"] == 8_200
    assert steam_supplier["renewable_bp_max"] == 5000
    june_peak_cells = section(august_cells_result, "peaks")
    steam_peaks = section(section(june_peak_cells, "by_utility"), "steam_kg")
    assert steam_peaks["highest_peak_units"] == 400
    assert steam_peaks["highest_on"] == "2026-08-03"
    assert steam_peaks["causes_stated"] == 1
    june_spill_cells = section(august_cells_result, "spills")
    assert june_spill_cells["spills_by_substance"] == {"sanitiser": 1}
    assert june_spill_cells["spills_by_location"] == {"packaging": 1}
    assert june_spill_cells["reached_drain"] == 0
    assert june_spill_cells["authority_notified"] == 0
    assert june_spill_cells["drain_without_notification_codes"] == []
    refrigerant = section(august_cells_result, "refrigerant")
    assert refrigerant["systems"] == 1
    assert refrigerant["events_by_gas"] == {"ammonia": 1}
    assert refrigerant["repeat_leak_systems"] == []


def test_utility_integrity_june_cycle_detail(seeded: SeedStore) -> None:
    _utility_scenario(seeded)
    june_cells_result = utility_integrity_report(seeded, "2026-06")
    cycle = section(june_cells_result, "cycle")
    assert cycle["cleanup_cents"] == 57_000
    assert cycle["reading_cost_cents"] == 61_500
    assert cycle["billed_cents"] == 56_000
    bills = section(june_cells_result, "bills")
    by_bill = section(bills, "by_bill")
    assert section(by_bill, "bill-elec")["contract"] == "contract-elec"
    assert section(by_bill, "bill-elec")["status"] == "received"
    assert section(by_bill, "bill-water")["contract"] == "contract-water"
    assert section(by_bill, "bill-water")["status"] == "disputed"
    assert section(by_bill, "bill-water")["billed_units"] == 48_000
    assert section(by_bill, "bill-water")["metered_units"] == 50_000
    refrigerant = section(june_cells_result, "refrigerant")
    by_system = section(refrigerant, "by_system")
    assert section(by_system, "chiller-1")["gases"] == ["r448a"]
    assert section(by_system, "chiller-1")["added_grams"] == 8_000
    assert section(by_system, "chiller-1")["recovered_grams"] == 1_500
    assert section(by_system, "cold-store-2")["visits"] == 2
    assert section(by_system, "cold-store-2")["added_grams"] == 2_000
    assert section(by_system, "cold-store-2")["recovered_grams"] == 2_000
    assert section(by_system, "cold-store-2")["engineers"] == 1
    assert section(by_system, "cold-store-2")["last_serviced_on"] == "2026-06-11"
    readings = section(june_cells_result, "readings")
    by_utility = section(readings, "by_utility")
    assert section(by_utility, "gas_m3")["days_covered"] == 1
    assert section(by_utility, "gas_m3")["cost_cents"] == 9_000
    assert section(by_utility, "water_litres")["days_covered"] == 2
    assert section(by_utility, "water_litres")["cost_cents"] == 15_000
    assert section(by_utility, "electricity_kwh")["cost_without_quantity_cents"] == 0
    june_peak_cells = section(june_cells_result, "peaks")
    by_peak_utility = section(june_peak_cells, "by_utility")
    assert section(by_peak_utility, "water_litres")["causes_stated"] == 1
    assert section(by_peak_utility, "steam_kg")["highest_peak_units"] == 50
    assert section(by_peak_utility, "steam_kg")["peak_minutes"] == 20
    previous = section(june_cells_result, "previous")
    assert previous["spill_volume_ml"] == 3_000


def test_utility_integrity_august_cycle_detail(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    august_detail = utility_integrity_report(seeded, "2026-08")
    august_cycle = section(august_detail, "cycle")
    assert august_cycle["reading_cost_cents"] == 8_200
    assert august_cycle["billed_cents"] == 8_200
    assert august_cycle["spill_volume_ml"] == 2_500
    assert august_cycle["cleanup_cents"] == 5_000
    assert august_cycle["peak_minutes"] == 90
    assert august_cycle["refrigerant_net_grams"] == -1_000
    august_bills = section(august_detail, "bills")
    assert august_bills["bills"] == 1
    assert august_bills["bills_by_status"] == {"received": 1}
    assert august_bills["bills_over_metered"] == 0
    assert august_bills["bills_under_metered"] == 0
    august_previous = section(august_detail, "previous")
    assert august_previous["billed_cents"] == 0
    assert august_previous["spill_volume_ml"] == 0
    assert august_previous["billed_delta"] == 8_200
    august_gaps = section(august_detail, "gaps")
    assert august_gaps["reading_meter_reference"] is None
    assert august_gaps["tariff_band"] is None
    august_basis = section(august_detail, "basis")
    assert "bills" in august_basis
    assert "peaks" in august_basis
    assert "refrigerant" in august_basis
    assert "spills" in august_basis
