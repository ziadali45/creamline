"""Workshop flow: orders, parts, inspections, and tool loans.

Workshop reports state reliability, parts economics,
inspection due dates, and tool loans as separate registers.
This report states the workshop cycle as it moved in a
period: work orders opened and completed, parts issued
and received, inspections and defects, and tool loans,
each dated by its own recorded date. No labour minutes
or downtime link on a work order is recorded: those
figures are ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_workshop_flow_sections import (
    inspection_loan_cells,
    order_cells,
    part_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import period_bounds, previous_period

_WORKSHOP_FLOW_BASIS = {
    "orders": "opened in the period; lead days completed less opened, overdue open at period end",
    "parts": "issues and receipts dated in the period; issued value at current part unit cost",
    "inspections_loans": "inspected and loaned in the "
    "period; overdue loans still out at period end",
    "previous": "the same opened, issued, and inspected derivations over the previous period",
}

_WORKSHOP_FLOW_GAPS = {
    "labour_minutes": None,
    "work_order_downtime_minutes": None,
    "part_issue_returned_on": None,
}


def _workshop_headline(
    orders: list[Record], issues: list[Record], period: str
) -> dict[str, object]:
    """Opened and issued totals for one period."""
    return {
        "orders_opened": len(in_period(orders, "opened_on", period)),
        "part_issues": len(in_period(issues, "issued_on", period)),
        "issued_units": sum(
            int(row["units"] or 0) for row in in_period(issues, "issued_on", period)
        ),
    }


def workshop_flow_report(store: Store, period: str) -> dict[str, object]:
    """Work-order, part, inspection, and loan flow for a period."""
    _start, end = period_bounds(period)
    orders = store.all_records("work_order")
    issues = store.all_records("part_issue")
    receipts = store.all_records("part_receipt")
    parts = {str(row["code"]): row for row in store.all_records("spare_part")}
    inspections = store.all_records("equipment_inspection")
    loans = store.all_records("tool_loan")
    order_section = order_cells(in_period(orders, "opened_on", period), end)
    part_section = part_cells(
        in_period(issues, "issued_on", period),
        in_period(receipts, "received_on", period),
        parts,
    )
    headline = _workshop_headline(orders, issues, period)
    previous = _workshop_headline(orders, issues, previous_period(period))
    workshop_sections: dict[str, object] = {
        "orders": order_section,
        "parts": part_section,
        "inspections_loans": inspection_loan_cells(
            in_period(inspections, "inspected_on", period),
            in_period(loans, "loaned_on", period),
            end,
        ),
        "cycle": {
            "orders_opened": order_section["orders"],
            "orders_done": order_section["done"],
            "issued_units": part_section["issued_units"],
            "received_units": part_section["received_units"],
            "units_per_done_order_x100": (
                int(str(part_section["issued_units"])) * 100 // int(str(order_section["done"]))
                if int(str(order_section["done"]))
                else None
            ),
        },
        "previous": {
            "period": previous_period(period),
            **previous,
            "opened_delta": int(str(headline["orders_opened"]))
            - int(str(previous["orders_opened"])),
        },
    }
    return analytics_report(
        period, _WORKSHOP_FLOW_BASIS, workshop_sections, gaps=dict(_WORKSHOP_FLOW_GAPS)
    )
