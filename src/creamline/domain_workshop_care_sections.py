"""Inspection and tool-loan cells for workshop integrity."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_workshop_sections import workshop_day
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of


def _in_period(row: Record, field: str, start: date, end: date) -> bool:
    day = workshop_day(row, field)
    return day is not None and start <= day <= end


def inspection_cells(
    equipment: list[Record], inspections: list[Record], start: date, end: date
) -> dict[str, object]:
    period_rows = [row for row in inspections if _in_period(row, "inspected_on", start, end)]
    verified = [
        row
        for row in inspections
        if row["status"] == "verified" and (workshop_day(row, "inspected_on") or end) <= end
    ]
    verified_by_equipment = grouped_by(verified, "equipment")
    equipment_rows: dict[str, dict[str, object]] = {}
    for item in sorted(equipment, key=lambda row: str(row["code"])):
        code = str(item["code"])
        rows = sorted(
            verified_by_equipment.get(code, []),
            key=lambda row: (str(row["inspected_on"]), str(row["code"])),
        )
        latest = rows[-1] if rows else None
        equipment_rows[code] = {
            "status": str(item["status"]), "verified_inspections": len(rows),
            "latest_code": str(latest["code"]) if latest is not None else None,
            "latest_result": str(latest["result"]) if latest is not None else None,
            "latest_on": str(latest["inspected_on"]) if latest is not None else None,
            "next_due_on": str(latest["next_due_on"]) if latest is not None else None,
            "inspection_overdue": bool(latest is not None and item["status"] != "retired"
                                       and (workshop_day(latest, "next_due_on") or end) < end),
            "defect_count": total_of(rows, "defect_count"),
        }  # fmt: skip
    live_equipment = [row for row in equipment if row["status"] != "retired"]
    covered = [
        str(row["code"])
        for row in live_equipment
        if equipment_rows[str(row["code"])]["latest_result"] is not None
        and not equipment_rows[str(row["code"])]["inspection_overdue"]
    ]
    return {
        "inspections": len(period_rows), "by_status": count_by(period_rows, "status"),
        "by_result": count_by(period_rows, "result"),
        "verified_in_period": sum(1 for row in period_rows if row["status"] == "verified"),
        "defect_count": total_of(period_rows, "defect_count"),
        "unsafe_codes": sorted(str(row["code"]) for row in period_rows
                               if row["result"] == "unsafe"),
        "checklists": sorted({str(row["checklist"]) for row in period_rows}),
        "interval_days": distribution(
            ((workshop_day(row, "next_due_on") or end)
             - (workshop_day(row, "inspected_on") or start)).days for row in period_rows),
        "covered_equipment": sorted(covered),
        "cover_bp": ratio_bp_or_none(len(covered), len(live_equipment)),
        "overdue_equipment": sorted(code for code, row in equipment_rows.items()
                                    if row["inspection_overdue"]),
        "never_verified": sorted(str(row["code"]) for row in live_equipment
                                 if equipment_rows[str(row["code"])]["latest_result"] is None),
        "latest_unsafe_equipment": sorted(
            code for code, row in equipment_rows.items() if row["latest_result"] == "unsafe"),
        "by_equipment": equipment_rows,
    }  # fmt: skip


def loan_cells(loans: list[Record], start: date, end: date) -> dict[str, object]:
    period_loans = [row for row in loans if _in_period(row, "loaned_on", start, end)]
    out = [
        row
        for row in loans
        if row["status"] == "loaned" and (workshop_day(row, "loaned_on") or end) <= end
    ]
    by_borrower: dict[str, object] = {}
    for borrower, rows in sorted(grouped_by(period_loans, "borrower").items()):
        by_borrower[borrower] = {
            "loans": len(rows), "by_status": count_by(rows, "status"),
            "tools": sorted({str(row["tool_name"]) for row in rows}),
            "overdue_out": sorted(str(row["code"]) for row in rows
                                  if row["status"] == "loaned"
                                  and (workshop_day(row, "due_on") or end) < end),
        }  # fmt: skip
    return {
        "loans": len(period_loans), "by_status": count_by(period_loans, "status"),
        "tools": sorted({str(row["tool_name"]) for row in period_loans}),
        "borrowers": sorted(by_borrower), "by_borrower": by_borrower,
        "loan_days": distribution(((workshop_day(row, "due_on") or end)
                                   - (workshop_day(row, "loaned_on") or start)).days
                                  for row in period_loans),
        "out_at_period_end": sorted(str(row["code"]) for row in out),
        "overdue_out": sorted(str(row["code"]) for row in out
                              if (workshop_day(row, "due_on") or end) < end),
        "lost_codes": sorted(str(row["code"]) for row in period_loans
                             if row["status"] == "lost"),
        "returned_codes": sorted(str(row["code"]) for row in period_loans
                                 if row["status"] == "returned"),
    }  # fmt: skip
