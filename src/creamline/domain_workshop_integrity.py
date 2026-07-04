"""Workshop integrity: equipment, parts, inspections, and tools agreed.

Reliability states work-order completion, parts economics states
consumption and cover, and workshop flow states period movement.
None agrees the whole period: whether service and inspection cover
still stand per machine, whether open urgent work matches parts
issued and received, whether stock sits at reorder, and whether
tools out are overdue or lost. Labour, downtime, and tool value
are not recorded.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_workshop_care_sections import inspection_cells, loan_cells
from creamline.domain_workshop_sections import equipment_cells, part_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import int_field, period_bounds, previous_period

_WORKSHOP_BASIS = {
    "cohort": "work orders opened, maintenance due, part issues and receipts, "
    "inspections, and tool loans dated in the period",
    "equipment": "service due is last serviced plus service interval; "
    "overdue before period end on non-retired equipment",
    "work_orders": "completion days opened to completed; open overdue by due date",
    "maintenance": "done lateness against due date; cost on done tasks",
    "parts": "issued units still issued, returned units restored, recorded "
    "receipts received; stock value at part unit cost",
    "inspections": "latest verified inspection on/before period end per "
    "equipment decides cover, overdue, and unsafe state",
    "loans": "loaned on/before period end still out; overdue by due date",
    "previous": "work orders, maintenance, issues, receipts, inspections, "
    "and loans derived the same way over the previous period",
    "gaps": "labour minutes, downtime minutes, tool value, and contractor cost None",
}

_WORKSHOP_GAPS = {
    "labour_minutes": None,
    "downtime_minutes": None,
    "tool_value_cents": None,
    "contractor_cost_cents": None,
}


def _workshop_headline(
    orders: list[Record],
    maintenance: list[Record],
    issues: list[Record],
    receipts: list[Record],
    inspections: list[Record],
    loans: list[Record],
    period: str,
) -> dict[str, int]:
    period_orders = in_period(orders, "opened_on", period)
    return {
        "work_orders_opened": len(period_orders),
        "work_orders_done": sum(1 for row in period_orders if row["status"] == "done"),
        "maintenance_due": len(in_period(maintenance, "due_on", period)),
        "part_issues": len(in_period(issues, "issued_on", period)),
        "issued_units": sum(int_field(row, "units")
                            for row in in_period(issues, "issued_on", period)
                            if row["status"] == "issued"),
        "part_receipts": len(in_period(receipts, "received_on", period)),
        "inspections": len(in_period(inspections, "inspected_on", period)),
        "unsafe_inspections": sum(1 for row in in_period(inspections, "inspected_on", period)
                                  if row["result"] == "unsafe"),
        "tool_loans": len(in_period(loans, "loaned_on", period)),
    }  # fmt: skip


def workshop_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Equipment, work, parts, inspection, and tool agreement."""
    workshop_start, workshop_end = period_bounds(period)
    equipment = store.all_records("equipment")
    orders = store.all_records("work_order")
    maintenance = store.all_records("maintenance_task")
    parts = store.all_records("spare_part")
    issues = store.all_records("part_issue")
    receipts = store.all_records("part_receipt")
    inspections = store.all_records("equipment_inspection")
    loans = store.all_records("tool_loan")
    headline = _workshop_headline(orders, maintenance, issues, receipts, inspections, loans, period)
    previous = _workshop_headline(
        orders, maintenance, issues, receipts, inspections, loans, previous_period(period)
    )
    equipment_section = equipment_cells(
        equipment, orders, maintenance, workshop_start, workshop_end
    )
    part_section = part_cells(parts, issues, receipts, orders, workshop_start, workshop_end)
    inspection_section = inspection_cells(equipment, inspections, workshop_start, workshop_end)
    loan_section = loan_cells(loans, workshop_start, workshop_end)
    workshop_sections: dict[str, object] = {
        "equipment": equipment_section,
        "parts": part_section,
        "inspections": inspection_section,
        "loans": loan_section,
        "cycle": {
            "work_orders_opened": equipment_section["work_orders_opened"],
            "completion_bp": equipment_section["completion_bp"],
            "overdue_open": equipment_section["overdue_open"],
            "service_overdue": equipment_section["service_overdue"],
            "at_or_below_reorder": part_section["at_or_below_reorder"],
            "stock_value_cents": part_section["stock_value_cents"],
            "inspection_cover_bp": inspection_section["cover_bp"],
            "latest_unsafe_equipment": inspection_section["latest_unsafe_equipment"],
            "overdue_loans": loan_section["overdue_out"],
        },
        "previous": previous_section(
            period,
            previous,
            work_orders_delta=headline["work_orders_opened"] - previous["work_orders_opened"],
            issued_units_delta=headline["issued_units"] - previous["issued_units"],
        ),
    }
    return analytics_report(period, _WORKSHOP_BASIS, workshop_sections, gaps=dict(_WORKSHOP_GAPS))
