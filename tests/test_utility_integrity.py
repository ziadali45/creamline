"""Utility integrity: exact reading, bill, peak, and spill figures."""

from __future__ import annotations

from conftest import SeedStore, section

from creamline.domain_utility_integrity import utility_integrity_report

_CONTRACTS = (
    (
        "contract-elec",
        "VoltCo",
        "M-ELEC",
        "electricity_kwh",
        25_000,
        120,
        8000,
        "2026-01-01",
        "2026-12-31",
        "active",
    ),
    (
        "contract-water",
        "AquaCo",
        "M-WATER",
        "water_litres",
        300,
        50,
        0,
        "2026-01-01",
        "2026-08-31",
        "active",
    ),
    (
        "contract-gas",
        "GasCo",
        "M-GAS",
        "gas_m3",
        9_000,
        80,
        1000,
        "2025-01-01",
        "2026-05-31",
        "expired",
    ),
)
_READINGS = (
    ("read-may", "electricity_kwh", "2026-05-20", 1000, 24_000),
    ("read-e1", "electricity_kwh", "2026-06-01", 400, 10_000),
    ("read-e2", "electricity_kwh", "2026-06-02", 600, 15_000),
    ("read-e3", "electricity_kwh", "2026-06-15", 500, 12_500),
    ("read-w1", "water_litres", "2026-06-01", 20_000, 6_000),
    ("read-w2", "water_litres", "2026-06-20", 30_000, 9_000),
    ("read-g1", "gas_m3", "2026-06-10", 100, 9_000),
)
_BILLS = (
    ("bill-may", "contract-elec", "2026-05", 1000, 24_000, "received"),
    ("bill-elec", "contract-elec", "2026-06", 1600, 41_000, "received"),
    ("bill-water", "contract-water", "2026-06", 48_000, 15_000, "disputed"),
)
_PEAKS = (
    ("peak-e1", "electricity_kwh", "2026-06-02", 180, 45, "pasteuriser start"),
    ("peak-e2", "electricity_kwh", "2026-06-15", 150, 30, None),
    ("peak-w1", "water_litres", "2026-06-20", 9_000, 60, "cip rinse"),
    ("peak-s1", "steam_kg", "2026-06-05", 50, 20, None),
)
_REFRIGERANT = (
    ("ref-1", "chiller-1", "r448a", "2026-06-03", 5_000, 0, 1, "sam"),
    ("ref-2", "chiller-1", "r448a", "2026-06-24", 3_000, 0, 1, "sam"),
    ("ref-2b", "chiller-1", "r448a", "2026-06-25", 0, 1_500, 0, "sam"),
    ("ref-3", "cold-store-2", "co2", "2026-06-10", 2_000, 0, 0, "jo"),
    ("ref-3b", "cold-store-2", "co2", "2026-06-11", 0, 2_000, 0, "jo"),
)
_SPILLS = (
    ("spill-may", "2026-05-12", "caustic", 3_000, "cip-room", 0, 0, 4_000, "closed"),
    ("spill-1", "2026-06-04", "caustic", 20_000, "cip-room", 1, 1, 45_000, "contained"),
    ("spill-2", "2026-06-18", "acid", 5_000, "lab", 1, 0, 10_000, "reported"),
    ("spill-3", "2026-06-25", "caustic", 1_000, "cip-room", 0, 0, 2_000, "closed"),
)


def _utility_scenario(seeded: SeedStore) -> None:
    for (
        code,
        supplier,
        meter,
        utility,
        price,
        standing,
        renewable,
        first,
        last,
        status,
    ) in _CONTRACTS:
        seeded.make("energy_contract", code, supplier_name=supplier, meter_reference=meter,
            utility=utility, unit_price_milli_cents=price,
            standing_charge_cents_per_day=standing, renewable_bp=renewable,
            starts_on=first, ends_on=last)  # fmt: skip
        seeded.move("energy_contract", code, "active")
        if status == "expired":
            seeded.move("energy_contract", code, "expired")
    for code, utility, read_on, quantity, cost in _READINGS:
        seeded.make("utility_reading", code, utility=utility, reading_on=read_on,
            quantity=quantity, cost_cents=cost)  # fmt: skip
    for code, contract, period, units, billed, status in _BILLS:
        seeded.make("utility_bill", code, contract=contract, period=period, units=units,
            billed_cents=billed)  # fmt: skip
        if status != "received":
            seeded.move("utility_bill", code, status)
    for code, utility, occurred, peak, duration, cause in _PEAKS:
        seeded.make("demand_peak", code, utility=utility, occurred_on=occurred,
            peak_units=peak, duration_minutes=duration, cause=cause)  # fmt: skip
    for code, system, gas, serviced, added, recovered, leak, engineer in _REFRIGERANT:
        seeded.make("refrigerant_event", code, system_name=system, refrigerant=gas,
            serviced_on=serviced, added_grams=added, recovered_grams=recovered,
            leak_found=leak, engineer=engineer)  # fmt: skip
    for code, occurred, substance, volume, location, drain, notified, cleanup, status in _SPILLS:
        seeded.make("chemical_spill", code, occurred_on=occurred, substance=substance,
            volume_ml=volume, location=location, reached_drain=drain,
            authority_notified=notified, cleanup_cost_cents=cleanup)  # fmt: skip
        if status in ("contained", "closed"):
            seeded.move("chemical_spill", code, "contained")
        if status == "closed":
            seeded.move("chemical_spill", code, "closed")


def test_utility_integrity_readings_and_contracts(seeded: SeedStore) -> None:
    _utility_scenario(seeded)
    june_utility_result = utility_integrity_report(seeded, "2026-06")
    readings = section(june_utility_result, "readings")
    assert readings["readings"] == 6
    assert readings["utilities"] == 3
    assert readings["total_cost_cents"] == 61_500
    by_utility = section(readings, "by_utility")
    elec = section(by_utility, "electricity_kwh")
    assert elec["readings"] == 3
    assert elec["days_covered"] == 3
    assert elec["quantity"] == 1500
    assert elec["cost_cents"] == 37_500
    assert elec["cost_per_unit_milli_cents"] == 25_000
    assert elec["zero_quantity_readings"] == 0
    water = section(by_utility, "water_litres")
    assert water["quantity"] == 50_000
    assert water["cost_per_unit_milli_cents"] == 300
    gas = section(by_utility, "gas_m3")
    assert gas["quantity"] == 100
    assert gas["cost_per_unit_milli_cents"] == 90_000
    daily = section(june_utility_result, "daily_readings")
    elec_daily = section(daily, "electricity_kwh")
    assert elec_daily["days"] == 3
    assert elec_daily["peak_day"] == "2026-06-02"
    assert elec_daily["peak_day_quantity"] == 600
    assert elec_daily["quiet_day"] == "2026-06-01"
    assert elec_daily["quiet_day_quantity"] == 400
    assert elec_daily["weekend_quantity"] == 0
    water_daily = section(daily, "water_litres")
    assert water_daily["peak_day"] == "2026-06-20"
    assert water_daily["weekend_quantity"] == 30_000
    contracts = section(june_utility_result, "contracts")
    assert contracts["contracts"] == 2
    assert contracts["contracts_by_status"] == {"active": 2}
    assert contracts["contracts_by_utility"] == {"electricity_kwh": 1, "water_litres": 1}
    assert contracts["suppliers"] == 2
    assert contracts["meters"] == 2
    assert contracts["standing_charge_total_cents_per_day"] == 170
    assert contracts["renewable_bp_mean_active"] == 4000
    assert contracts["expiring_within_90d_codes"] == ["contract-water"]
    assert contracts["utilities_without_contract"] == ["gas_m3", "steam_kg"]
    price_dist = section(contracts, "unit_price_milli_cents")
    assert price_dist["min"] == 300
    assert price_dist["max"] == 25_000
    suppliers = section(june_utility_result, "suppliers")
    assert suppliers["suppliers"] == 2
    by_supplier = section(suppliers, "by_supplier")
    assert section(by_supplier, "VoltCo")["billed_cents"] == 41_000
    assert section(by_supplier, "VoltCo")["billed_units"] == 1600
    assert section(by_supplier, "VoltCo")["renewable_bp_max"] == 8000
    assert section(by_supplier, "AquaCo")["billed_cents"] == 15_000
    assert suppliers["billed_without_contract_suppliers"] == []


def test_utility_integrity_bills_and_peaks(seeded: SeedStore) -> None:
    _utility_scenario(seeded)
    june_utility_result = utility_integrity_report(seeded, "2026-06")
    bills = section(june_utility_result, "bills")
    assert bills["bills"] == 2
    assert bills["bills_by_status"] == {"disputed": 1, "received": 1}
    assert bills["billed_cents"] == 56_000
    assert bills["bills_over_metered"] == 1
    assert bills["bills_under_metered"] == 1
    by_bill = section(bills, "by_bill")
    elec_bill = section(by_bill, "bill-elec")
    assert elec_bill["utility"] == "electricity_kwh"
    assert elec_bill["billed_units"] == 1600
    assert elec_bill["metered_units"] == 1500
    assert elec_bill["units_variance"] == 100
    assert elec_bill["units_variance_bp"] == 667
    assert elec_bill["billed_cents"] == 41_000
    assert elec_bill["reading_cost_cents"] == 37_500
    assert elec_bill["cents_variance"] == 3_500
    water_bill = section(by_bill, "bill-water")
    assert water_bill["units_variance"] == -2_000
    assert water_bill["units_variance_bp"] == -400
    assert water_bill["cents_variance"] == 0
    peaks = section(june_utility_result, "peaks")
    assert peaks["peaks"] == 4
    assert peaks["total_peak_minutes"] == 155
    assert peaks["peaks_without_reading_codes"] == ["peak-s1"]
    share_dist = section(peaks, "peak_share_of_day_bp")
    assert share_dist["count"] == 3
    assert share_dist["total"] == 9_000
    assert share_dist["median"] == 3_000
    peak_by_utility = section(peaks, "by_utility")
    elec_peaks = section(peak_by_utility, "electricity_kwh")
    assert elec_peaks["peak_days"] == 2
    assert elec_peaks["highest_peak_units"] == 180
    assert elec_peaks["highest_on"] == "2026-06-02"
    assert elec_peaks["peak_minutes"] == 75
    assert elec_peaks["causes_stated"] == 1
    water_peaks = section(peak_by_utility, "water_litres")
    assert water_peaks["highest_peak_units"] == 9_000
    assert water_peaks["peak_minutes"] == 60
    steam_peaks = section(peak_by_utility, "steam_kg")
    assert steam_peaks["peak_days"] == 1
    assert steam_peaks["causes_stated"] == 0


def test_utility_integrity_refrigerant_spills_cycle(seeded: SeedStore) -> None:
    _utility_scenario(seeded)
    june_utility_result = utility_integrity_report(seeded, "2026-06")
    refrigerant = section(june_utility_result, "refrigerant")
    assert refrigerant["events"] == 5
    assert refrigerant["systems"] == 2
    assert refrigerant["added_grams"] == 10_000
    assert refrigerant["recovered_grams"] == 3_500
    assert refrigerant["net_grams"] == 6_500
    assert refrigerant["leak_systems"] == ["chiller-1"]
    assert refrigerant["repeat_leak_systems"] == ["chiller-1"]
    assert refrigerant["events_by_gas"] == {"co2": 2, "r448a": 3}
    by_system = section(refrigerant, "by_system")
    chiller = section(by_system, "chiller-1")
    assert chiller["visits"] == 3
    assert chiller["net_grams"] == 6_500
    assert chiller["leaks_found"] == 2
    assert chiller["engineers"] == 1
    assert chiller["last_serviced_on"] == "2026-06-25"
    cold_store = section(by_system, "cold-store-2")
    assert cold_store["net_grams"] == 0
    assert cold_store["leaks_found"] == 0
    spills = section(june_utility_result, "spills")
    assert spills["spills"] == 3
    assert spills["spills_by_status"] == {"closed": 1, "contained": 1, "reported": 1}
    assert spills["spills_by_substance"] == {"acid": 1, "caustic": 2}
    assert spills["volume_ml"] == 26_000
    assert spills["reached_drain"] == 2
    assert spills["drain_volume_ml"] == 25_000
    assert spills["authority_notified"] == 1
    assert spills["drain_without_notification_codes"] == ["spill-2"]
    assert spills["cleanup_cost_cents"] == 57_000
    assert spills["cleanup_cents_per_litre"] == 2_192
    assert spills["open_spills"] == 2
    open_age = section(spills, "open_age_days_at_period_end")
    assert open_age["count"] == 2
    assert open_age["min"] == 12
    assert open_age["max"] == 26
    cycle = section(june_utility_result, "cycle")
    assert cycle["reading_cost_cents"] == 61_500
    assert cycle["billed_cents"] == 56_000
    assert cycle["billed_minus_reading_cents"] == -5_500
    assert cycle["billed_over_reading_bp"] == 9_106
    assert cycle["spill_volume_ml"] == 26_000
    assert cycle["peak_minutes"] == 155
    assert cycle["refrigerant_net_grams"] == 6_500
    previous = section(june_utility_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["reading_cost_cents"] == 24_000
    assert previous["billed_cents"] == 24_000
    assert previous["spill_volume_ml"] == 3_000
    assert previous["reading_cost_delta"] == 37_500
    assert previous["billed_delta"] == 32_000
    gaps = section(june_utility_result, "gaps")
    assert gaps["reading_meter_reference"] is None
    assert gaps["tariff_band"] is None
    basis = section(june_utility_result, "basis")
    assert set(basis) == {
        "cohort",
        "readings",
        "contracts",
        "bills",
        "peaks",
        "refrigerant",
        "spills",
        "previous",
    }
