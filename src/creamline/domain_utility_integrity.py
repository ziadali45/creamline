"""Utility integrity: readings, contracts, bills, and peaks agreed.

Utility bills state billed against contract-expected cost; peak
demand states the highest peak. Neither agrees the bill with
the metered readings, nor the peak with the day it fell on, nor
refrigerant visits with the systems that keep leaking. This
report makes those agreements for a period, with spills priced
per litre. No meter identity on a reading, tariff band, or
spill cleanup hours are recorded: those figures are ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_utility_sections import (
    bill_cells,
    contract_cells,
    daily_reading_cells,
    peak_cells,
    reading_cells,
    refrigerant_cells,
    spill_cells,
    supplier_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import count_by, in_period, ratio_bp_or_none, total_of
from creamline.units import date_of, period_bounds, previous_period

_UTILITY_BASIS = {
    "cohort": "readings, peaks, refrigerant events, and spills dated in the period; "
    "contracts overlapping it; bills for it",
    "readings": "quantity and cost as recorded, voided readings apart",
    "contracts": "window overlap with the period; standing charge at period end state",
    "bills": "billed units and cents against the period's metered readings per utility",
    "peaks": "peak units against the same utility's metered quantity that day",
    "refrigerant": "net grams added less recovered, per system serviced",
    "spills": "volume, drain reach, notification, and cleanup cost per litre",
    "previous": "the same reading, bill, and spill derivations over the previous period",
}

_UTILITY_GAPS = {
    "reading_meter_reference": None,
    "tariff_band": None,
    "spill_cleanup_hours": None,
    "peak_capacity_charge_cents": None,
}


def _live(rows: list[Record]) -> list[Record]:
    """Rows still standing, voided records apart."""
    return [row for row in rows if row["status"] != "void"]


def _utility_headline(store: Store, period: str) -> dict[str, int]:
    """Reading cost, billed cents, and spill volume for one period."""
    headline_readings = _live(in_period(store.all_records("utility_reading"), "reading_on", period))
    headline_bills = [row for row in store.all_records("utility_bill") if row["period"] == period]
    headline_spills = in_period(store.all_records("chemical_spill"), "occurred_on", period)
    return {
        "reading_cost_cents": total_of(headline_readings, "cost_cents"),
        "billed_cents": total_of(headline_bills, "billed_cents"),
        "spill_volume_ml": total_of(headline_spills, "volume_ml"),
    }


def utility_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Reading, contract, bill, peak, refrigerant, and spill agreement."""
    utility_start, utility_end = period_bounds(period)
    readings = _live(in_period(store.all_records("utility_reading"), "reading_on", period))
    contracts = [
        row
        for row in store.all_records("energy_contract")
        if (starts := date_of(row.get("starts_on"))) is not None
        and (ends := date_of(row.get("ends_on"))) is not None
        and starts <= utility_end
        and ends >= utility_start
    ]
    bills = [row for row in store.all_records("utility_bill") if row["period"] == period]
    peaks = _live(in_period(store.all_records("demand_peak"), "occurred_on", period))
    refrigerant = _live(in_period(store.all_records("refrigerant_event"), "serviced_on", period))
    spills = in_period(store.all_records("chemical_spill"), "occurred_on", period)
    contracts_by_code = {str(row["code"]): row for row in store.all_records("energy_contract")}
    headline = _utility_headline(store, period)
    previous = _utility_headline(store, previous_period(period))
    reading_section = reading_cells(readings)
    bill_section = bill_cells(bills, contracts_by_code, readings)
    spill_section = spill_cells(spills, utility_end)
    utility_sections: dict[str, object] = {
        "readings": {
            "readings": len(readings),
            "utilities": len(reading_section),
            "total_cost_cents": headline["reading_cost_cents"],
            "by_utility": reading_section,
        },
        "contracts": contract_cells(contracts, utility_end),
        "daily_readings": daily_reading_cells(readings),
        "suppliers": supplier_cells(contracts, bills, contracts_by_code),
        "bills": {
            "bills": len(bills),
            "bills_by_status": count_by(bills, "status"),
            "billed_cents": headline["billed_cents"],
            "by_bill": bill_section,
            "bills_over_metered": sum(
                1 for cell in bill_section.values() if int(str(cell["units_variance"])) > 0
            ),
            "bills_under_metered": sum(
                1 for cell in bill_section.values() if int(str(cell["units_variance"])) < 0
            ),
        },
        "peaks": peak_cells(peaks, readings),
        "refrigerant": refrigerant_cells(refrigerant),
        "spills": spill_section,
        "cycle": {
            "reading_cost_cents": headline["reading_cost_cents"],
            "billed_cents": headline["billed_cents"],
            "billed_minus_reading_cents": headline["billed_cents"] - headline["reading_cost_cents"],
            "billed_over_reading_bp": ratio_bp_or_none(
                headline["billed_cents"], headline["reading_cost_cents"]
            ),
            "spill_volume_ml": headline["spill_volume_ml"],
            "cleanup_cents": spill_section["cleanup_cost_cents"],
            "peak_minutes": total_of(peaks, "duration_minutes"),
            "refrigerant_net_grams": total_of(refrigerant, "added_grams")
            - total_of(refrigerant, "recovered_grams"),
        },
        "previous": previous_section(
            period,
            previous,
            reading_cost_delta=headline["reading_cost_cents"] - previous["reading_cost_cents"],
            billed_delta=headline["billed_cents"] - previous["billed_cents"],
        ),
    }
    return analytics_report(period, _UTILITY_BASIS, utility_sections, gaps=dict(_UTILITY_GAPS))
