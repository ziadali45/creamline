"""Supplier integrity: contracts, schedules, slots, and pay agreed.

Supplier scorecards state intake quality, statement reports
reconcile statements to lines, and the price-schedule report
states the current schedule. None agrees the whole chain for a
period: whether active suppliers were contract- and schedule-
covered on the days they delivered, whether weekly slots could
hold the loads that arrived, whether renewals produced successor
contracts, and whether payment lines cover the accepted volume
after deductions, bonuses, levies, and advices. This report
makes those agreements. Tanker arrival minute, farm collection
cost, supplier satisfaction, and negotiation reasons are not
recorded: those figures are ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_supplier_coverage import contract_cells, schedule_cells
from creamline.domain_supplier_sections import payment_cells, renewal_cells
from creamline.domain_supplier_slots import slot_cells
from creamline.domain_suppliers import covering_contract, paid_loads
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import period_bounds, previous_period

_SUPPLIER_BASIS = {
    "cohort": "loads received in the period; contracts and schedules "
    "overlapping it; charges, bonuses, levies, and runs for it",
    "contracts": "approved/active contract days clipped to the period per "
    "active supplier; accepted volume against the whole-term committed "
    "window, stated not pro-rated",
    "schedules": "approved schedule days clipped to the period; base and "
    "seasonally adjusted price against the contract covering the overlap",
    "slots": "active weekly slot capacity times weekday occurrences in "
    "the period; accepted volume on slot weekdays against that capacity",
    "renewals": "proposals on contracts overlapping the period; successor "
    "means a contract for the supplier starting on the proposed start",
    "payments": "live payment lines against accepted/processed loads, "
    "applied deductions, paid bonuses, assessed/applied levies, advices",
    "previous": "accepted volume, contract-covered volume, and payment "
    "net derived the same way over the previous period",
    "gaps": "arrival minute, collection cost, satisfaction, and "
    "negotiation reason are unrecorded, stated None",
}

_SUPPLIER_GAPS = {
    "tanker_arrival_minute": None,
    "farm_collection_cost_cents": None,
    "supplier_satisfaction_bp": None,
    "contract_negotiation_reason": None,
    "milk_solids_bp": None,
}


def _supplier_headline(contracts: list[Record], loads: list[Record], runs: list[Record],
                       lines: list[Record], period: str) -> dict[str, int]:  # fmt: skip
    """Accepted, contract-covered, and paid figures for a period."""
    period_loads = in_period(loads, "received_on", period)
    accepted = paid_loads(period_loads)
    contracts_by_supplier = grouped_by(contracts, "supplier")
    covered = [
        row
        for row in accepted
        if covering_contract(
            contracts_by_supplier.get(str(row["supplier"]), []), str(row["received_on"])
        )
        is not None
    ]
    run_codes = {str(row["code"]) for row in runs if str(row["period"]) == period}
    period_lines = [
        row for row in lines if str(row["run"]) in run_codes and row["status"] != "void"
    ]
    rejected = [row for row in period_loads if row["status"] in ("rejected", "archived")]
    return {
        "accepted_loads": len(accepted),
        "accepted_volume_ml": total_of(accepted, "volume_ml"),
        "contract_covered_volume_ml": total_of(covered, "volume_ml"),
        "rejected_loads": len(rejected),
        "rejected_volume_ml": total_of(rejected, "volume_ml"),
        "payment_net_cents": total_of(period_lines, "net_cents"),
    }


def supplier_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Contract, schedule, slot, renewal, and payment agreement."""
    supplier_start, supplier_end = period_bounds(period)
    suppliers = store.all_records("supplier")
    contracts = store.all_records("contract")
    schedules = store.all_records("price_schedule")
    slots = store.all_records("delivery_slot")
    all_loads = store.all_records("milk_intake")
    loads = in_period(all_loads, "received_on", period)
    overlapping_contract_codes = {
        str(row["code"])
        for row in contracts
        if str(row["starts_on"]) <= supplier_end.isoformat()
        and supplier_start.isoformat() <= str(row["ends_on"])
    }
    renewals = [
        row
        for row in store.all_records("contract_renewal")
        if str(row["contract"]) in overlapping_contract_codes
    ]
    all_runs = store.all_records("milk_payment_run")
    runs = [row for row in all_runs if str(row["period"]) == period]
    all_lines = store.all_records("supplier_payment_line")
    run_codes = {str(row["code"]) for row in runs}
    lines = [row for row in all_lines if str(row["run"]) in run_codes]
    line_codes = {str(row["code"]) for row in lines}
    deductions = [
        row for row in store.all_records("quality_deduction") if str(row["period"]) == period
    ]
    bonuses = [row for row in store.all_records("volume_bonus") if str(row["period"]) == period]
    levies = [row for row in store.all_records("transport_levy") if str(row["period"]) == period]
    advices = [row for row in store.all_records("payment_advice") if str(row["line"]) in line_codes]
    headline = _supplier_headline(contracts, all_loads, all_runs, all_lines, period)
    previous = _supplier_headline(
        contracts, all_loads, all_runs, all_lines, previous_period(period)
    )
    contract_section = contract_cells(suppliers, contracts, loads, supplier_start, supplier_end)
    schedule_section = schedule_cells(
        suppliers, schedules, contracts, loads, supplier_start, supplier_end
    )
    slot_section = slot_cells(slots, loads, supplier_start, supplier_end)
    payment_section = payment_cells(runs, lines, deductions, bonuses, levies, advices, loads)
    accepted_ml = headline["accepted_volume_ml"]
    supplier_sections: dict[str, object] = {
        "contracts": contract_section,
        "schedules": schedule_section,
        "slots": slot_section,
        "renewals": renewal_cells(renewals, contracts),
        "payments": payment_section,
        "cycle": {
            "accepted_loads": headline["accepted_loads"],
            "accepted_volume_ml": accepted_ml,
            "contract_covered_volume_ml": contract_section["covered_volume_ml"],
            "contract_covered_bp": contract_section["covered_volume_bp"],
            "schedule_covered_volume_ml": schedule_section["covered_volume_ml"],
            "schedule_covered_bp": schedule_section["covered_volume_bp"],
            "slot_covered_volume_ml": slot_section["covered_volume_ml"],
            "slot_covered_bp": slot_section["covered_volume_bp"],
            "uncovered_load_codes": contract_section["uncovered_load_codes"],
            "rejected_loads": headline["rejected_loads"],
            "rejected_volume_ml": headline["rejected_volume_ml"],
            "payment_net_cents": payment_section["net_cents"],
            "paid_volume_bp": ratio_bp_or_none(
                int(str(payment_section["paid_volume_ml"])), accepted_ml
            ),
            "levy_share_bp": ratio_bp_or_none(
                int(str(payment_section["levy_cents"])), int(str(payment_section["net_cents"]))
            ),
        },
        "previous": previous_section(
            period,
            previous,
            accepted_volume_delta_ml=accepted_ml - previous["accepted_volume_ml"],
            payment_net_delta_cents=headline["payment_net_cents"] - previous["payment_net_cents"],
        ),
    }
    return analytics_report(period, _SUPPLIER_BASIS, supplier_sections, gaps=dict(_SUPPLIER_GAPS))
