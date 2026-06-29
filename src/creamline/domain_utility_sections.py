"""Cell builders for utility integrity reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field, per_of


def reading_cells(readings: list[Record]) -> dict[str, object]:
    """Metered quantity and cost stated per utility."""
    utility_cells: dict[str, object] = {}
    for utility, group in sorted(grouped_by(readings, "utility").items()):
        utility_quantity = total_of(group, "quantity")
        utility_cost = total_of(group, "cost_cents")
        reading_days = {str(row["reading_on"]) for row in group}
        utility_cells[utility] = {
            "readings": len(group),
            "days_covered": len(reading_days),
            "quantity": utility_quantity,
            "cost_cents": utility_cost,
            "cost_per_unit_milli_cents": per_of(utility_cost, utility_quantity, 1000),
            "quantity_per_reading": distribution(int_field(row, "quantity") for row in group),
            "zero_quantity_readings": sum(1 for row in group if int_field(row, "quantity") == 0),
            "cost_without_quantity_cents": sum(
                int_field(row, "cost_cents") for row in group if int_field(row, "quantity") == 0
            ),
        }
    return utility_cells


def contract_cells(contracts: list[Record], utility_end: date) -> dict[str, object]:
    """Supply contracts overlapping the period, priced and dated."""
    active_contracts = [row for row in contracts if row["status"] == "active"]
    expiring_soon = [
        row
        for row in active_contracts
        if (until := date_of(row.get("ends_on"))) is not None
        and utility_end <= until <= utility_end.fromordinal(utility_end.toordinal() + 90)
    ]
    renewable_weighted = sum(int_field(row, "renewable_bp") for row in active_contracts)
    return {
        "contracts": len(contracts),
        "contracts_by_status": count_by(contracts, "status"),
        "contracts_by_utility": count_by(contracts, "utility"),
        "suppliers": len({str(row["supplier_name"]) for row in contracts}),
        "meters": len({str(row["meter_reference"]) for row in contracts}),
        "unit_price_milli_cents": distribution(
            int_field(row, "unit_price_milli_cents") for row in contracts
        ),
        "standing_charge_cents_per_day": distribution(
            int_field(row, "standing_charge_cents_per_day") for row in contracts
        ),
        "standing_charge_total_cents_per_day": total_of(
            active_contracts, "standing_charge_cents_per_day"
        ),
        "renewable_bp": distribution(int_field(row, "renewable_bp") for row in contracts),
        "renewable_bp_mean_active": per_of(renewable_weighted, len(active_contracts)),
        "expiring_within_90d_codes": sorted(str(row["code"]) for row in expiring_soon),
        "utilities_without_contract": sorted(
            {"electricity_kwh", "water_litres", "steam_kg", "gas_m3"}
            - {str(row["utility"]) for row in active_contracts}
        ),
    }


def bill_cells(
    bills: list[Record], contracts: dict[str, Record], readings: list[Record]
) -> dict[str, dict[str, object]]:
    """Billed units and cents against metered readings, per utility."""
    reading_quantity: dict[str, int] = {}
    reading_cost: dict[str, int] = {}
    for row in readings:
        utility = str(row["utility"])
        reading_quantity[utility] = reading_quantity.get(utility, 0) + int_field(row, "quantity")
        reading_cost[utility] = reading_cost.get(utility, 0) + int_field(row, "cost_cents")
    utility_cells: dict[str, dict[str, object]] = {}
    for bill in sorted(bills, key=lambda row: str(row["code"])):
        contract = contracts.get(str(bill["contract"]), {})
        utility = str(contract.get("utility") or "unknown")
        billed_units = int_field(bill, "units")
        metered_units = reading_quantity.get(utility, 0)
        utility_cells[str(bill["code"])] = {
            "contract": str(bill["contract"]),
            "utility": utility,
            "status": str(bill["status"]),
            "billed_units": billed_units,
            "metered_units": metered_units,
            "units_variance": billed_units - metered_units,
            "units_variance_bp": ratio_bp_or_none(billed_units - metered_units, metered_units),
            "billed_cents": int_field(bill, "billed_cents"),
            "reading_cost_cents": reading_cost.get(utility, 0),
            "cents_variance": int_field(bill, "billed_cents") - reading_cost.get(utility, 0),
        }
    return utility_cells


def peak_cells(peaks: list[Record], readings: list[Record]) -> dict[str, object]:
    """Demand peaks against the same day's metered quantity."""
    daily_quantity: dict[tuple[str, str], int] = {}
    for row in readings:
        key = (str(row["utility"]), str(row["reading_on"]))
        daily_quantity[key] = daily_quantity.get(key, 0) + int_field(row, "quantity")
    peak_shares: list[int] = []
    unmatched: list[str] = []
    for peak in peaks:
        key = (str(peak["utility"]), str(peak["occurred_on"]))
        day_quantity = daily_quantity.get(key, 0)
        if day_quantity:
            peak_shares.append(int_field(peak, "peak_units") * 10_000 // day_quantity)
        else:
            unmatched.append(str(peak["code"]))
    utility_cells: dict[str, object] = {}
    for utility, group in sorted(grouped_by(peaks, "utility").items()):
        highest = max(group, key=lambda row: int_field(row, "peak_units"))
        utility_cells[utility] = {
            "peak_days": len(group),
            "highest_peak_units": int_field(highest, "peak_units"),
            "highest_on": str(highest["occurred_on"]),
            "peak_minutes": total_of(group, "duration_minutes"),
            "peak_units": distribution(int_field(row, "peak_units") for row in group),
            "duration_minutes": distribution(int_field(row, "duration_minutes") for row in group),
            "causes_stated": sum(1 for row in group if row.get("cause")),
        }
    return {
        "peaks": len(peaks),
        "by_utility": utility_cells,
        "peak_share_of_day_bp": distribution(peak_shares),
        "peaks_without_reading_codes": sorted(unmatched),
        "total_peak_minutes": total_of(peaks, "duration_minutes"),
    }


def refrigerant_cells(events: list[Record]) -> dict[str, object]:
    """Refrigerant service stated per system, repeat leaks named."""
    utility_cells: dict[str, dict[str, object]] = {}
    for system, group in sorted(grouped_by(events, "system_name").items()):
        system_added = total_of(group, "added_grams")
        system_recovered = total_of(group, "recovered_grams")
        utility_cells[system] = {
            "visits": len(group),
            "gases": sorted({str(row["refrigerant"]) for row in group}),
            "added_grams": system_added,
            "recovered_grams": system_recovered,
            "net_grams": system_added - system_recovered,
            "leaks_found": sum(1 for row in group if row.get("leak_found")),
            "engineers": len(
                {str(row.get("engineer") or "") for row in group if row.get("engineer")}
            ),
            "last_serviced_on": max(str(row["serviced_on"]) for row in group),
        }
    leak_systems = {
        system for system, cell in utility_cells.items() if int(str(cell["leaks_found"])) > 0
    }
    repeat_leak = {
        system for system, cell in utility_cells.items() if int(str(cell["leaks_found"])) > 1
    }
    return {
        "events": len(events),
        "systems": len(utility_cells),
        "by_system": utility_cells,
        "added_grams": total_of(events, "added_grams"),
        "recovered_grams": total_of(events, "recovered_grams"),
        "net_grams": total_of(events, "added_grams") - total_of(events, "recovered_grams"),
        "leak_systems": sorted(leak_systems),
        "repeat_leak_systems": sorted(repeat_leak),
        "events_by_gas": count_by(events, "refrigerant"),
    }


def spill_cells(spills: list[Record], utility_end: date) -> dict[str, object]:
    """Chemical spills: volume, drain reach, notification, cost."""
    drain_spills = [row for row in spills if row.get("reached_drain")]
    notified = [row for row in spills if row.get("authority_notified")]
    open_spills = [row for row in spills if row["status"] != "closed"]
    spill_volume = total_of(spills, "volume_ml")
    cleanup_total = total_of(spills, "cleanup_cost_cents")
    open_ages = [
        (utility_end - occurred).days
        for row in open_spills
        if (occurred := date_of(row.get("occurred_on"))) is not None
    ]
    return {
        "spills": len(spills),
        "spills_by_status": count_by(spills, "status"),
        "spills_by_substance": count_by(spills, "substance"),
        "spills_by_location": count_by(spills, "location"),
        "volume_ml": spill_volume,
        "volume_per_spill_ml": distribution(int_field(row, "volume_ml") for row in spills),
        "reached_drain": len(drain_spills),
        "drain_volume_ml": total_of(drain_spills, "volume_ml"),
        "authority_notified": len(notified),
        "drain_without_notification_codes": sorted(
            str(row["code"]) for row in drain_spills if not row.get("authority_notified")
        ),
        "cleanup_cost_cents": cleanup_total,
        "cleanup_cents_per_litre": per_of(cleanup_total, spill_volume, 1000),
        "open_spills": len(open_spills),
        "open_age_days_at_period_end": distribution(open_ages),
    }


def daily_reading_cells(readings: list[Record]) -> dict[str, object]:
    """Metered quantity stated per utility and day, peak day named."""
    utility_cells: dict[str, object] = {}
    for utility, group in sorted(grouped_by(readings, "utility").items()):
        by_day: dict[str, int] = {}
        for row in group:
            day = str(row["reading_on"])
            by_day[day] = by_day.get(day, 0) + int_field(row, "quantity")
        peak_day, peak_quantity = max(by_day.items(), key=lambda item: item[1])
        quiet_day, quiet_quantity = min(by_day.items(), key=lambda item: item[1])
        utility_cells[utility] = {
            "days": len(by_day),
            "peak_day": peak_day,
            "peak_day_quantity": peak_quantity,
            "quiet_day": quiet_day,
            "quiet_day_quantity": quiet_quantity,
            "daily_quantity": distribution(by_day.values()),
            "weekend_quantity": sum(
                quantity
                for day, quantity in by_day.items()
                if (parsed := date_of(day)) is not None and parsed.weekday() >= 5
            ),
        }
    return utility_cells


def supplier_cells(
    contracts: list[Record], bills: list[Record], contract_by_code: dict[str, Record]
) -> dict[str, object]:
    """Contracts and billed cents stated per supplier."""
    utility_cells: dict[str, object] = {}
    for supplier, group in sorted(grouped_by(contracts, "supplier_name").items()):
        supplier_codes = {str(row["code"]) for row in group}
        supplier_bills = [row for row in bills if str(row["contract"]) in supplier_codes]
        utility_cells[supplier] = {
            "contracts": len(group),
            "utilities": sorted({str(row["utility"]) for row in group}),
            "active_contracts": sum(1 for row in group if row["status"] == "active"),
            "standing_charge_cents_per_day": total_of(group, "standing_charge_cents_per_day"),
            "bills": len(supplier_bills),
            "billed_cents": total_of(supplier_bills, "billed_cents"),
            "billed_units": total_of(supplier_bills, "units"),
            "renewable_bp_max": max(
                (int_field(row, "renewable_bp") for row in group), default=None
            ),
        }
    known_suppliers = {str(row["supplier_name"]) for row in contracts}
    billed_suppliers = {
        str(contract_by_code.get(str(row["contract"]), {}).get("supplier_name") or "")
        for row in bills
    }
    return {
        "suppliers": len(utility_cells),
        "by_supplier": utility_cells,
        "billed_without_contract_suppliers": sorted(billed_suppliers - known_suppliers - {""}),
    }
