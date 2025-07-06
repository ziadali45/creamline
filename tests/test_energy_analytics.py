"""Energy analytics: native-unit intensity, boiler proxy, water variance."""

from __future__ import annotations

from conftest import Cli, SeedStore
from test_cip_validation import seed_reuse
from test_effluent import seed_balance, seed_peak
from test_environment_depth import seed_discharge, seed_reading
from test_operations import seed_energy_contract, seed_utility
from test_vats import seed_completed_batch

from creamline.domain_energy_analytics import energy_intensity_report

# code, utility, reading_on, quantity, cost_cents (June 2026: 1st is Monday)
READINGS = [
    ("elec-1", "electricity_kwh", "2026-06-01", 1200, 18_000),
    ("elec-2", "electricity_kwh", "2026-06-06", 800, 13_000),
    ("elec-3", "electricity_kwh", "2026-06-15", 1000, 15_000),
    ("gas-1", "gas_m3", "2026-06-10", 100, 9000),
    ("gas-2", "gas_m3", "2026-06-20", 50, 4500),
    ("steam-1", "steam_kg", "2026-06-12", 6000, 20_000),
    ("water-1", "water_litres", "2026-06-10", 50_000, 4500),
]
BOILER_LOGS = [
    ("blog-1", "2026-06-10", 800, 5500, 5, 250),
    ("blog-2", "2026-06-11", 1200, 2000, 15, 750),
]


def _energy_june(seeded: SeedStore) -> dict[str, object]:
    seed_energy_contract(seeded, "elec-june")
    seeded.move("energy_contract", "elec-june", "active")
    seed_energy_contract(
        seeded, "refr-2026", utility="refrigerant_kg", meter_reference="meter-refr-1"
    )
    seeded.move("energy_contract", "refr-2026", "active")
    for code, utility, day, qty, cost in READINGS:
        seed_utility(seeded, code, utility=utility, reading_on=day, quantity=qty, cost_cents=cost)
    seed_completed_batch(seeded, actual_cheese_grams=420_000, whey_ml=3_480_000)
    seeded.make("equipment", "boiler-1", name="Boiler 1", kind="boiler")
    for code, logged_on, pressure, level, blowdown, treatment in BOILER_LOGS:
        seeded.make(
            "boiler_log",
            code,
            equipment="boiler-1",
            logged_on=logged_on,
            pressure_kpa=pressure,
            water_level_bp=level,
            blowdown_minutes=blowdown,
            treatment_ml=treatment,
        )
    seed_balance(seeded, "wb-june")
    seed_discharge(seeded, "dis-energy", discharged_on="2026-06-18")
    seed_reuse(seeded, "reuse-june")
    seed_reading(seeded, "wm-opening")
    seed_reading(seeded, "wm-2", read_on="2026-06-30", reading_ml=13_400_000)
    seed_peak(seeded, "peak-june")
    seed_peak(seeded, "peak-2", occurred_on="2026-06-13", peak_units=390, duration_minutes=40)
    return energy_intensity_report(seeded, "2026-06")


def test_utility_intensity_and_pricing_exact(seeded: SeedStore) -> None:
    report = _energy_june(seeded)
    rows = {row["utility"]: row for row in report["utilities"]}  # type: ignore[union-attr]
    elec = rows["electricity_kwh"]
    assert elec["native_unit"] == "kwh" and elec["quantity"] == 3000
    assert elec["priced_quantity"] == 3000 and elec["unpriced_readings"] == []
    # 3000 kWh at 24.5c = 73500c usage + 30 days x 120c standing.
    assert elec["usage_cost_cents"] == 73_500 and elec["standing_charge_cents"] == 3600
    assert elec["total_cost_cents"] == 77_100 and elec["recorded_cost_cents"] == 46_000
    assert elec["cost_variance_cents"] == 31_100 and elec["renewable_bp_priced"] == 8000
    assert elec["peak_day"] == "2026-06-01" and elec["peak_day_quantity"] == 1200
    assert elec["weekend_quantity"] == 800 and elec["weekday_quantity"] == 2200
    assert elec["weekend_mean_per_calendar_day"] == 100
    assert elec["weekday_mean_per_calendar_day"] == 100
    assert elec["weekend_share_bp"] == 2667
    # Denominators: 4.0M ml milk and 400kg cheese from the completed batch.
    assert elec["quantity_per_1000l_milk"] == 750
    assert elec["quantity_per_kg_cheese"] == 7
    assert elec["cost_cents_per_1000l_milk"] == 19_275
    assert elec["cost_cents_per_kg_cheese"] == 183
    gas = rows["gas_m3"]
    assert gas["native_unit"] == "m3_gas" and gas["unpriced_quantity"] == 150
    assert gas["unpriced_readings"] == ["gas-1", "gas-2"]
    assert gas["total_cost_cents"] == 0 and gas["cost_variance_cents"] == -13_500
    assert gas["weekend_mean_per_calendar_day"] == 6
    assert gas["weekday_mean_per_calendar_day"] == 4
    assert gas["quantity_per_1000l_milk"] == 37 and gas["quantity_per_kg_cheese"] == 0
    refr = rows["refrigerant_kg"]
    assert refr["quantity"] == 0 and refr["standing_charge_cents"] == 3600
    assert report["contracts_without_readings"] == ["refr-2026"]
    assert report["total_cost_cents"] == 80_700
    assert report["recorded_cost_cents"] == 84_000
    assert report["standing_charge_cents"] == 7200
    assert report["production"]["milk_ml"] == 4_000_000  # type: ignore[index]
    assert report["production"]["cheese_grams"] == 420_000  # type: ignore[index]
    assert elec["reading_days"] == 3 and gas["peak_day"] == "2026-06-10"
    assert rows["steam_kg"]["quantity_per_1000l_milk"] == 1500
    assert rows["water_litres"]["native_unit"] == "litres"


def test_boiler_water_and_peak_sections_exact(seeded: SeedStore) -> None:
    june = _energy_june(seeded)
    boiler = june["boiler"]  # type: ignore[assignment]
    assert boiler["logs"] == 2 and boiler["steam_kg"] == 6000 and boiler["gas_m3"] == 150
    assert boiler["steam_kg_per_gas_m3_x1000"] == 40_000
    entry = boiler["equipment"][0]
    assert entry["mean_pressure_kpa"] == 1000
    assert entry["min_pressure_kpa"] == 800 and entry["max_pressure_kpa"] == 1200
    assert entry["mean_water_level_bp"] == 3750
    assert entry["blowdown_minutes"] == 20 and entry["treatment_ml"] == 1000
    assert entry["flagged_logs"] == ["blog-2"]
    water = june["water"]  # type: ignore[assignment]
    assert water["intake_ml"] == 10_000_000 and water["intake_source"] == "water_balance.intake_ml"
    assert water["metered_usage_ml"] == 3_400_000
    assert water["effluent_discharge_ml"] == 2_000_000
    assert water["recovered_ml"] == 900_000 and water["reused_ml"] == 700_000
    assert water["reuse_share_of_recovered_bp"] == 7778
    assert water["effluent_share_of_intake_bp"] == 2000
    assert water["reused_share_of_intake_bp"] == 700
    assert water["variance_ml"] == 7_300_000 and water["variance_bp"] == 7300
    assert water["balance_unaccounted_ml"] == 400_000
    assert water["reuse_discharged_ml"] == 150_000 and water["reuse_records"] == 1
    peaks = june["demand_peaks"]  # type: ignore[assignment]
    assert peaks[0]["utility"] == "electricity_kwh"
    assert peaks[0]["highest_peak_units"] == 420 and peaks[0]["highest_on"] == "2026-06-12"
    assert peaks[0]["peak_minutes"] == 85 and peaks[0]["average_peak_units"] == 405
    assert any("no meter" in gap for gap in june["gaps"])  # type: ignore[union-attr]
    assert any("kWh conversion" in gap for gap in june["gaps"])  # type: ignore[union-attr]


def test_empty_period_states_absent_bases(seeded: SeedStore) -> None:
    report = energy_intensity_report(seeded, "2026-06")
    assert report["utilities"] == [] and report["total_cost_cents"] == 0
    assert report["boiler"]["steam_kg_per_gas_m3_x1000"] is None  # type: ignore[index]
    assert report["water"]["variance_bp"] is None  # type: ignore[index]


def test_energy_intensity_cli(cli_admin: Cli) -> None:
    ops = cli_admin.group("operations")
    ops.add(
        "utility-reading",
        "elec-cli",
        utility="electricity_kwh",
        reading_on="2026-06-03",
        quantity=250,
        cost_cents=4000,
    )
    cli_report = cli_admin.group("environment").json("energy-intensity", "2026-06")
    assert cli_report["utilities"][0]["quantity"] == 250
    assert cli_report["utilities"][0]["unpriced_readings"] == ["elec-cli"]
    assert cli_report["utilities"][0]["quantity_per_1000l_milk"] is None
