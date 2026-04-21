"""Cell builders for workshop flow reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of


def _workshop_int(row: Record, field: str) -> int:
    return int(row[field] or 0)


def order_cells(orders: list[Record], end: date) -> dict[str, object]:
    """Work orders opened in the period and their outcome."""
    done = [row for row in orders if row["status"] == "done"]
    lead_days = [
        (completed - opened).days
        for row in done
        if (opened := date_of(row.get("opened_on"))) is not None
        and (completed := date_of(row.get("completed_on"))) is not None
    ]
    return {
        "orders": len(orders),
        "by_status": count_by(orders, "status"),
        "by_priority": count_by(orders, "priority"),
        "by_equipment": count_by(orders, "equipment"),
        "done": len(done),
        "done_bp": ratio_bp_or_none(len(done), len(orders)),
        "lead_days": distribution(lead_days),
        "overdue_open_codes": sorted(
            str(row["code"])
            for row in orders
            if row["status"] in ("open", "in_progress")
            and (due := date_of(row.get("due_on"))) is not None
            and due < end
        ),
        "window_days": distribution(
            (due - opened).days
            for row in orders
            if (opened := date_of(row.get("opened_on"))) is not None
            and (due := date_of(row.get("due_on"))) is not None
        ),
    }


def part_cells(
    issues: list[Record],
    receipts: list[Record],
    parts: dict[str, Record],
) -> dict[str, object]:
    """Part issues and receipts dated in the period."""
    issued_units = sum(_workshop_int(row, "units") for row in issues)
    received_units = sum(_workshop_int(row, "units") for row in receipts)
    return {
        "issues": len(issues),
        "issues_by_status": count_by(issues, "status"),
        "issued_units": issued_units,
        "issued_value_cents": sum(
            _workshop_int(row, "units")
            * _workshop_int(parts.get(str(row["part"]), {}), "unit_cost_cents")
            for row in issues
        ),
        "orders_with_parts": len({str(row["work_order"]) for row in issues}),
        "receipts": len(receipts),
        "received_units": received_units,
        "received_value_cents": sum(
            _workshop_int(row, "units") * _workshop_int(row, "unit_cost_cents") for row in receipts
        ),
        "net_units": received_units - issued_units,
        "by_part": {
            part: {
                "issues": len(group),
                "units": sum(_workshop_int(row, "units") for row in group),
            }
            for part, group in sorted(grouped_by(issues, "part").items())
        },
    }


def inspection_loan_cells(
    inspections: list[Record], loans: list[Record], end: date
) -> dict[str, object]:
    """Equipment inspections and tool loans dated in the period."""
    return {
        "inspections": len(inspections),
        "inspections_by_status": count_by(inspections, "status"),
        "inspections_by_result": count_by(inspections, "result"),
        "defects": sum(_workshop_int(row, "defect_count") for row in inspections),
        "defect_codes": sorted(
            str(row["code"]) for row in inspections if _workshop_int(row, "defect_count") > 0
        ),
        "loans": len(loans),
        "loans_by_status": count_by(loans, "status"),
        "by_borrower": count_by(loans, "borrower"),
        "overdue_loan_codes": sorted(
            str(row["code"])
            for row in loans
            if row["status"] == "loaned"
            and (due := date_of(row.get("due_on"))) is not None
            and due < end
        ),
        "loan_days": distribution(
            (due - loaned).days
            for row in loans
            if (loaned := date_of(row.get("loaned_on"))) is not None
            and (due := date_of(row.get("due_on"))) is not None
        ),
    }
