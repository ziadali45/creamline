"""Utility integrity edges: empty period, August variance, command."""

from __future__ import annotations

from conftest import Cli, SeedStore, section

from creamline.domain_utility_integrity import utility_integrity_report


def test_utility_integrity_empty_period(seeded: SeedStore) -> None:
    empty_utility_result = utility_integrity_report(seeded, "2026-06")
    readings = section(empty_utility_result, "readings")
    assert readings["readings"] == 0
    assert readings["total_cost_cents"] == 0
    assert readings["by_utility"] == {}
    contracts = section(empty_utility_result, "contracts")
    assert contracts["contracts"] == 0
    assert contracts["renewable_bp_mean_active"] is None
    assert contracts["utilities_without_contract"] == [
        "electricity_kwh",
        "gas_m3",
        "steam_kg",
        "water_litres",
    ]
    bills = section(empty_utility_result, "bills")
    assert bills["bills"] == 0
    assert bills["bills_over_metered"] == 0
    peaks = section(empty_utility_result, "peaks")
    assert peaks["peaks"] == 0
    assert section(peaks, "peak_share_of_day_bp")["mean"] is None
    refrigerant = section(empty_utility_result, "refrigerant")
    assert refrigerant["events"] == 0
    assert refrigerant["net_grams"] == 0
    spills = section(empty_utility_result, "spills")
    assert spills["spills"] == 0
    assert spills["cleanup_cents_per_litre"] is None
    cycle = section(empty_utility_result, "cycle")
    assert cycle["billed_over_reading_bp"] is None
    assert cycle["billed_minus_reading_cents"] == 0
    previous = section(empty_utility_result, "previous")
    assert previous["reading_cost_cents"] == 0
    assert previous["billed_delta"] == 0
    gaps = section(empty_utility_result, "gaps")
    assert gaps["spill_cleanup_hours"] is None
    assert gaps["peak_capacity_charge_cents"] is None


def _august_scenario(seeded: SeedStore) -> None:
    seeded.make("energy_contract", "contract-steam", supplier_name="SteamCo",
        meter_reference="M-STEAM", utility="steam_kg", unit_price_milli_cents=4_000,
        standing_charge_cents_per_day=200, renewable_bp=5000, starts_on="2026-08-01",
        ends_on="2027-07-31")  # fmt: skip
    seeded.move("energy_contract", "contract-steam", "active")
    seeded.make("utility_reading", "read-s1", utility="steam_kg", reading_on="2026-08-03",
        quantity=2_000, cost_cents=8_000)  # fmt: skip
    seeded.make("utility_reading", "read-s2", utility="steam_kg", reading_on="2026-08-04",
        quantity=0, cost_cents=200)  # fmt: skip
    seeded.make("utility_reading", "read-s3", utility="steam_kg", reading_on="2026-08-05",
        quantity=500, cost_cents=9_999)  # fmt: skip
    seeded.move("utility_reading", "read-s3", "void")
    seeded.make("utility_bill", "bill-steam", contract="contract-steam", period="2026-08",
        units=2_000, billed_cents=8_200)  # fmt: skip
    seeded.make("demand_peak", "peak-steam", utility="steam_kg", occurred_on="2026-08-03",
        peak_units=400, duration_minutes=90, cause="boiler restart")  # fmt: skip
    seeded.make("refrigerant_event", "ref-aug", system_name="blast-chiller",
        refrigerant="ammonia", serviced_on="2026-08-12", added_grams=0,
        recovered_grams=1_000, leak_found=0, engineer="sam")  # fmt: skip
    seeded.make("chemical_spill", "spill-aug", occurred_on="2026-08-30", substance="sanitiser",
        volume_ml=2_500, location="packaging", reached_drain=0, authority_notified=0,
        cleanup_cost_cents=5_000)  # fmt: skip


def test_utility_integrity_august_void_and_zero_readings(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    august_utility_result = utility_integrity_report(seeded, "2026-08")
    readings = section(august_utility_result, "readings")
    assert readings["readings"] == 2
    assert readings["total_cost_cents"] == 8_200
    steam = section(section(readings, "by_utility"), "steam_kg")
    assert steam["quantity"] == 2_000
    assert steam["cost_per_unit_milli_cents"] == 4_100
    assert steam["zero_quantity_readings"] == 1
    assert steam["cost_without_quantity_cents"] == 200
    daily = section(section(august_utility_result, "daily_readings"), "steam_kg")
    assert daily["days"] == 2
    assert daily["peak_day"] == "2026-08-03"
    assert daily["quiet_day_quantity"] == 0
    contracts = section(august_utility_result, "contracts")
    assert contracts["contracts"] == 1
    assert contracts["standing_charge_total_cents_per_day"] == 200
    assert contracts["renewable_bp_mean_active"] == 5000
    assert contracts["expiring_within_90d_codes"] == []
    bills = section(august_utility_result, "bills")
    steam_bill = section(section(bills, "by_bill"), "bill-steam")
    assert steam_bill["units_variance"] == 0
    assert steam_bill["units_variance_bp"] == 0
    assert steam_bill["cents_variance"] == 0
    peaks = section(august_utility_result, "peaks")
    share_dist = section(peaks, "peak_share_of_day_bp")
    assert share_dist["total"] == 2_000
    assert peaks["peaks_without_reading_codes"] == []
    refrigerant = section(august_utility_result, "refrigerant")
    assert refrigerant["net_grams"] == -1_000
    assert refrigerant["leak_systems"] == []
    blast = section(section(refrigerant, "by_system"), "blast-chiller")
    assert blast["gases"] == ["ammonia"]
    assert blast["net_grams"] == -1_000
    spills = section(august_utility_result, "spills")
    assert spills["volume_ml"] == 2_500
    assert spills["cleanup_cents_per_litre"] == 2_000
    assert spills["open_spills"] == 1
    open_age = section(spills, "open_age_days_at_period_end")
    assert open_age["max"] == 1
    cycle = section(august_utility_result, "cycle")
    assert cycle["billed_over_reading_bp"] == 10_000
    assert cycle["billed_minus_reading_cents"] == 0
    previous = section(august_utility_result, "previous")
    assert previous["period"] == "2026-07"
    assert previous["reading_cost_delta"] == 8_200


def test_utility_integrity_cli(cli_admin: Cli) -> None:
    environment = cli_admin.group("environment")
    report = environment.json("utility-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["readings"]["readings"] == 0
    assert report["bills"]["bills"] == 0
    assert report["gaps"]["tariff_band"] is None
    text = environment.ok("utility-integrity", "2026-06").out
    assert "tariff_band" in text
