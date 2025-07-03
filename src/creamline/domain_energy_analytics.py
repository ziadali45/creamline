"""Energy analytics: native-unit intensity, boiler proxy, water balance.

``utility_reading`` is a consumption record (utility, reading_on,
quantity, cost_cents), not a cumulative meter: consumption is the sum
of recorded quantities, so there is no rollover or negative delta to
derive, and no meter field exists to split by meter. Quantities stay
in native units (kWh, litres, kg steam, m3 gas, kg refrigerant) and
are never summed across utilities; no conversion constants are
declared anywhere in the registry, so no kWh-equivalent is invented.
Cost reuses ``price_readings``/``standing_charge_rows`` so this report
and ``energy_cost`` price identically. Intensity denominators are
completed vat batches started in the period. ``boiler_log`` carries
pressure, water level, blowdown and treatment only — no fuel or
steam output — so boiler efficiency is a site steam-per-gas proxy
beside log-band compliance, never a per-boiler figure.
"""

from __future__ import annotations

from datetime import timedelta

from creamline.declarations import Record
from creamline.domain_effluent_reports import peak_demand_report
from creamline.domain_energy import (
    PriceBucket,
    live_contracts,
    price_readings,
    standing_charge_rows,
)
from creamline.domain_environment_depth import water_usage
from creamline.domain_operations_plant import boiler_flags
from creamline.domain_vats import completed_batch_totals
from creamline.store_api import Store
from creamline.summaries import (
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    sum_by,
)
from creamline.units import date_of, period_bounds, ratio_bp, weighted_average_bp

NATIVE_UNITS = {
    "electricity_kwh": "kwh",
    "water_litres": "litres",
    "steam_kg": "kg_steam",
    "gas_m3": "m3_gas",
    "refrigerant_kg": "kg_refrigerant",
}


def _n(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _per(amount: int, milk_ml: int, cheese_grams: int) -> tuple[int | None, int | None]:
    """Amount per 1000L milk and per kg cheese, integer floor, None if no base."""
    return (
        amount * 1_000_000 // milk_ml if milk_ml else None,
        amount * 1000 // cheese_grams if cheese_grams else None,
    )


def _utility_row(
    utility: str,
    rows: list[Record],
    bucket: PriceBucket,
    standing_cents: int,
    weekend_days: int,
    weekday_days: int,
    milk_ml: int,
    cheese_grams: int,
) -> dict[str, object]:
    daily = sum_by(rows, "reading_on", "quantity")
    peak_day, peak_quantity = max(
        daily.items(), key=lambda item: (item[1], item[0]), default=("", 0)
    )
    weekend = sum(
        _n(row, "quantity")
        for row in rows
        if (day := date_of(row["reading_on"])) is not None and day.weekday() >= 5
    )
    total_cost = bucket.usage_cost_cents + standing_cents
    qty_milk, qty_cheese = _per(bucket.quantity, milk_ml, cheese_grams)
    cost_milk, cost_cheese = _per(total_cost, milk_ml, cheese_grams)
    row: dict[str, object] = {"utility": utility, "native_unit": NATIVE_UNITS.get(utility, utility)}
    row.update(readings=len(rows), quantity=bucket.quantity)
    row.update(priced_quantity=bucket.priced_quantity, unpriced_quantity=bucket.unpriced_quantity)
    row.update(ambiguous_quantity=bucket.ambiguous_quantity)
    row.update(unpriced_readings=sorted(bucket.unpriced_readings))
    row.update(recorded_cost_cents=bucket.recorded_cost_cents)
    row.update(usage_cost_cents=bucket.usage_cost_cents, standing_charge_cents=standing_cents)
    row.update(
        total_cost_cents=total_cost, cost_variance_cents=total_cost - bucket.recorded_cost_cents
    )
    row["renewable_bp_priced"] = (
        weighted_average_bp(bucket.renewable_pairs) if bucket.renewable_pairs else None
    )
    row.update(reading_days=len(daily), peak_day=peak_day or None, peak_day_quantity=peak_quantity)
    row.update(weekend_quantity=weekend, weekday_quantity=bucket.quantity - weekend)
    row["weekend_mean_per_calendar_day"] = weekend // weekend_days if weekend_days else None
    weekday = bucket.quantity - weekend
    row["weekday_mean_per_calendar_day"] = weekday // weekday_days if weekday_days else None
    row["weekend_share_bp"] = ratio_bp_or_none(weekend, bucket.quantity)
    row.update(quantity_per_1000l_milk=qty_milk, quantity_per_kg_cheese=qty_cheese)
    row.update(cost_cents_per_1000l_milk=cost_milk, cost_cents_per_kg_cheese=cost_cheese)
    return row


def _boiler_section(
    store: Store, period: str, buckets: dict[str, PriceBucket]
) -> dict[str, object]:
    logs = period_rows(store, "boiler_log", "logged_on", period, only_statuses=("recorded",))
    by_equipment = grouped_by(logs, "equipment")
    equipment = []
    for code, rows in sorted(by_equipment.items()):
        pressure = distribution(_n(row, "pressure_kpa") for row in rows)
        level = distribution(_n(row, "water_level_bp") for row in rows)
        entry: dict[str, object] = {"equipment": code, "logs": len(rows)}
        entry.update(mean_pressure_kpa=pressure["mean"], min_pressure_kpa=pressure["min"])
        entry.update(max_pressure_kpa=pressure["max"], mean_water_level_bp=level["mean"])
        entry.update(blowdown_minutes=sum(_n(row, "blowdown_minutes") for row in rows))
        entry.update(treatment_ml=sum(_n(row, "treatment_ml") for row in rows))
        entry["flagged_logs"] = sorted(str(row["code"]) for row in rows if boiler_flags(row))
        equipment.append(entry)
    steam = buckets["steam_kg"].quantity if "steam_kg" in buckets else 0
    gas = buckets["gas_m3"].quantity if "gas_m3" in buckets else 0
    section: dict[str, object] = {"logs": len(logs), "equipment": equipment}
    section.update(steam_kg=steam, gas_m3=gas)
    section["steam_kg_per_gas_m3_x1000"] = steam * 1000 // gas if gas else None
    section["efficiency_basis"] = (
        "site steam_kg per gas_m3 from utility readings; boiler_log has no fuel "
        "or steam-output field and utility_reading names no equipment, so a "
        "per-boiler efficiency cannot be derived and is not stated"
    )
    return section


def _water_section(store: Store, period: str) -> dict[str, object]:
    balances = [
        row
        for row in store.all_records("water_balance", filters={"status": "recorded"})
        if str(row["period"]) == period
    ]
    balance = balances[0] if balances else None
    metered = int(str(water_usage(store, period)["total_usage_ml"]))
    intake = _n(balance, "intake_ml") if balance else metered
    source = "water_balance.intake_ml" if balance else "water_meter_reading usage"
    reuse = period_rows(
        store, "rinse_water_reuse", "recorded_on", period, exclude_statuses=("void",)
    )
    recovered = sum(_n(row, "recovered_ml") for row in reuse)
    reused = sum(_n(row, "reused_ml") for row in reuse)
    discharge = sum(
        _n(row, "volume_ml")
        for row in period_rows(
            store, "effluent_discharge", "discharged_on", period, only_statuses=("recorded",)
        )
    )
    variance = intake - discharge - reused
    section: dict[str, object] = {"intake_ml": intake, "intake_source": source}
    section.update(metered_usage_ml=metered, effluent_discharge_ml=discharge)
    section.update(reuse_records=len(reuse), recovered_ml=recovered, reused_ml=reused)
    section.update(reuse_discharged_ml=sum(_n(row, "discharged_ml") for row in reuse))
    section["reuse_share_of_recovered_bp"] = ratio_bp_or_none(reused, recovered)
    section["effluent_share_of_intake_bp"] = ratio_bp_or_none(discharge, intake)
    section["reused_share_of_intake_bp"] = ratio_bp_or_none(reused, intake)
    section.update(variance_ml=variance, variance_bp=ratio_bp(variance, intake) if intake else None)
    section["balance_unaccounted_ml"] = _n(balance, "unaccounted_ml") if balance else None
    section["basis"] = (
        "variance = intake - effluent discharge - reused rinse, a comparison "
        "only: reuse is internal recirculation, so the water_balance "
        "unaccounted figure beside it is the balance identity"
    )
    return section


def energy_intensity_report(store: Store, period: str) -> dict[str, object]:
    """Utility intensity per 1000L milk and per kg cheese, native units.

    Per utility: recorded consumption, contract-priced usage plus
    standing charge against recorded cost, peak reading day, weekend
    versus weekday mean per calendar day, and quantity/cost intensity
    on completed-batch denominators. Boiler log bands and the site
    steam-per-gas proxy, water intake/reuse/effluent variance, and
    demand peaks ride in the same report; every absent field that
    blocks a derivation is named in ``gaps``.
    """
    start, end = period_bounds(period)
    calendar = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
    weekend_days = sum(1 for day in calendar if day.weekday() >= 5)
    readings = period_rows(
        store, "utility_reading", "reading_on", period, only_statuses=("recorded",)
    )
    contracts = live_contracts(store)
    buckets = price_readings(readings, contracts)
    standing_rows, standing_total = standing_charge_rows(contracts, period)
    standing_by_utility = sum_by(standing_rows, "utility", "standing_charge_cents")
    production = completed_batch_totals(store, period)
    milk_ml = int(str(production["milk_ml"]))
    cheese_grams = int(str(production["cheese_grams"]))
    by_utility = grouped_by(readings, "utility")
    utilities = [
        _utility_row(
            utility,
            by_utility.get(utility, []),
            buckets.get(utility, PriceBucket()),
            standing_by_utility.get(utility, 0),
            weekend_days,
            len(calendar) - weekend_days,
            milk_ml,
            cheese_grams,
        )
        for utility in sorted(set(by_utility) | set(standing_by_utility))
    ]
    figures: dict[str, object] = {"utilities": utilities, "production": production}
    figures["total_cost_cents"] = sum(int(str(row["total_cost_cents"])) for row in utilities)
    figures["recorded_cost_cents"] = sum(int(str(row["recorded_cost_cents"])) for row in utilities)
    figures["standing_charge_cents"] = standing_total
    figures["contracts_without_readings"] = sorted(
        str(row["code"]) for row in standing_rows if str(row["utility"]) not in by_utility
    )
    figures.update(boiler=_boiler_section(store, period, buckets))
    figures.update(water=_water_section(store, period))
    figures["demand_peaks"] = peak_demand_report(store, period)["utilities"]
    figures["gaps"] = [
        "utility_reading has no meter or equipment field; consumption cannot "
        "split by meter or boiler, and ambiguous multi-contract readings stay unpriced",
        "utility_reading quantity is consumption, not a cumulative register; "
        "rollovers and negative deltas cannot occur and none are derived",
        "no kWh conversion constants are declared for gas, steam, water or "
        "refrigerant; native units are reported separately and never summed",
        "boiler_log has no fuel, steam-output or feedwater field; efficiency "
        "is the site steam-per-gas proxy only",
        "vat_batch has no completed_on; intensity uses completed batches "
        "started in the period for both milk and cheese denominators",
    ]
    return period_report(period, **figures)
