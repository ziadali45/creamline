"""Equipment, work-order, maintenance, and spare-part cells."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field


def workshop_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))


def _in_period(row: Record, field: str, start: date, end: date) -> bool:
    day = workshop_day(row, field)
    return day is not None and start <= day <= end


def equipment_cells(
    equipment: list[Record], orders: list[Record], maintenance: list[Record], start: date, end: date
) -> dict[str, object]:
    period_orders = [row for row in orders if _in_period(row, "opened_on", start, end)]
    open_orders = [
        row
        for row in orders
        if row["status"] in ("open", "in_progress")
        and (workshop_day(row, "opened_on") or end) <= end
    ]
    period_maintenance = [row for row in maintenance if _in_period(row, "due_on", start, end)]
    orders_by_equipment = grouped_by(period_orders, "equipment")
    maintenance_by_equipment = grouped_by(period_maintenance, "equipment")
    equipment_rows: dict[str, dict[str, object]] = {}
    for item in sorted(equipment, key=lambda row: str(row["code"])):
        code = str(item["code"])
        own_orders = orders_by_equipment.get(code, [])
        own_maintenance = maintenance_by_equipment.get(code, [])
        last_serviced = workshop_day(item, "last_serviced_on")
        interval = int_field(item, "service_interval_days")
        service_due = (
            last_serviced + timedelta(days=interval) if last_serviced and interval else None
        )
        equipment_rows[code] = {
            "name": str(item["name"]), "kind": str(item["kind"]), "status": str(item["status"]),
            "location": item.get("location"), "installed_on": item.get("installed_on"),
            "service_interval_days": interval, "last_serviced_on": item.get("last_serviced_on"),
            "service_due_on": service_due.isoformat() if service_due else None,
            "service_overdue": bool(service_due and service_due < end
                                    and item["status"] != "retired"),
            "work_orders_opened": len(own_orders),
            "work_orders_by_status": count_by(own_orders, "status"),
            "maintenance_due": len(own_maintenance),
            "maintenance_by_status": count_by(own_maintenance, "status"),
        }  # fmt: skip
    done_orders = [
        row for row in period_orders if row["status"] == "done" and row.get("completed_on")
    ]
    done_maintenance = [
        row for row in period_maintenance if row["status"] == "done" and row.get("done_on")
    ]
    by_priority: dict[str, object] = {}
    for priority, rows in sorted(grouped_by(period_orders, "priority").items()):
        by_priority[priority] = {
            "opened": len(rows), "by_status": count_by(rows, "status"),
            "done": sum(1 for row in rows if row["status"] == "done"),
            "completion_bp": ratio_bp_or_none(
                sum(1 for row in rows if row["status"] == "done"), len(rows)),
            "equipment": sorted({str(row["equipment"]) for row in rows}),
        }  # fmt: skip
    return {
        "equipment": len(equipment), "equipment_by_status": count_by(equipment, "status"),
        "equipment_by_kind": count_by(equipment, "kind"),
        "service_overdue": sorted(code for code, row in equipment_rows.items()
                                  if row["service_overdue"]),
        "work_orders_opened": len(period_orders),
        "work_orders_by_status": count_by(period_orders, "status"),
        "work_orders_by_priority": by_priority,
        "completion_bp": ratio_bp_or_none(
            sum(1 for row in period_orders if row["status"] == "done"), len(period_orders)),
        "completion_days": distribution(
            ((workshop_day(row, "completed_on") or end)
             - (workshop_day(row, "opened_on") or start)).days for row in done_orders),
        "open_at_period_end": sorted(str(row["code"]) for row in open_orders),
        "overdue_open": sorted(str(row["code"]) for row in open_orders
                               if row.get("due_on")
                               and (workshop_day(row, "due_on") or end) < end),
        "urgent_open": sorted(str(row["code"]) for row in open_orders
                              if row["priority"] == "urgent"),
        "maintenance_due": len(period_maintenance),
        "maintenance_by_status": count_by(period_maintenance, "status"),
        "maintenance_by_type": count_by(period_maintenance, "task_type"),
        "maintenance_completion_bp": ratio_bp_or_none(len(done_maintenance),
                                                      len(period_maintenance)),
        "maintenance_lateness_days": distribution(
            ((workshop_day(row, "done_on") or end)
             - (workshop_day(row, "due_on") or start)).days for row in done_maintenance),
        "maintenance_cost_cents": total_of(done_maintenance, "cost_cents"),
        "maintenance_overdue": sorted(
            str(row["code"]) for row in period_maintenance if row["status"] == "pending"
            and (workshop_day(row, "due_on") or end) < end),
        "by_equipment": equipment_rows,
    }  # fmt: skip


def part_cells(
    parts: list[Record],
    issues: list[Record],
    receipts: list[Record],
    orders: list[Record],
    start: date,
    end: date,
) -> dict[str, object]:
    period_issues = [row for row in issues if _in_period(row, "issued_on", start, end)]
    period_receipts = [row for row in receipts if _in_period(row, "received_on", start, end)]
    live_receipts = [row for row in period_receipts if row["status"] == "recorded"]
    issues_by_part = grouped_by(period_issues, "part")
    receipts_by_part = grouped_by(live_receipts, "part")
    part_rows: dict[str, dict[str, object]] = {}
    for part in sorted(parts, key=lambda row: str(row["code"])):
        code = str(part["code"])
        own_issues = issues_by_part.get(code, [])
        own_receipts = receipts_by_part.get(code, [])
        issued = sum(int_field(row, "units") for row in own_issues if row["status"] == "issued")
        returned = sum(int_field(row, "units") for row in own_issues if row["status"] == "returned")
        received = total_of(own_receipts, "units")
        stock = int_field(part, "stock_count")
        reorder = int_field(part, "reorder_level")
        part_rows[code] = {
            "name": str(part["name"]), "equipment": part.get("equipment"),
            "status": str(part["status"]), "stock_count": stock, "reorder_level": reorder,
            "unit_cost_cents": int_field(part, "unit_cost_cents"),
            "stock_value_cents": stock * int_field(part, "unit_cost_cents"),
            "at_or_below_reorder": part["status"] == "active" and stock <= reorder,
            "shortfall": max(0, reorder - stock),
            "issued_units": issued, "returned_units": returned, "received_units": received,
            "net_movement_units": received - issued,
            "issue_value_cents": issued * int_field(part, "unit_cost_cents"),
            "receipt_value_cents": sum(int_field(row, "units")
                                       * int_field(row, "unit_cost_cents")
                                       for row in own_receipts),
            "work_orders": sorted({str(row["work_order"]) for row in own_issues}),
            "suppliers": sorted({str(row["supplier_name"]) for row in own_receipts
                                 if row.get("supplier_name")}),
        }  # fmt: skip
    order_status = {str(row["code"]): str(row["status"]) for row in orders}
    active_parts = [row for row in parts if row["status"] == "active"]
    return {
        "parts": len(parts), "parts_by_status": count_by(parts, "status"),
        "stock_units": total_of(active_parts, "stock_count"),
        "stock_value_cents": sum(int(str(row["stock_value_cents"]))
                                 for row in part_rows.values() if row["status"] == "active"),
        "at_or_below_reorder": sorted(code for code, row in part_rows.items()
                                      if row["at_or_below_reorder"]),
        "reorder_shortfall_units": sum(int(str(row["shortfall"]))
                                       for row in part_rows.values()),
        "issues": len(period_issues), "issues_by_status": count_by(period_issues, "status"),
        "issued_units": sum(int(str(row["issued_units"])) for row in part_rows.values()),
        "returned_units": sum(int(str(row["returned_units"])) for row in part_rows.values()),
        "issue_value_cents": sum(int(str(row["issue_value_cents"]))
                                 for row in part_rows.values()),
        "issues_to_closed_orders": sorted(
            str(row["code"]) for row in period_issues
            if order_status.get(str(row["work_order"])) in ("done", "cancelled")),
        "receipts": len(period_receipts),
        "receipts_by_status": count_by(period_receipts, "status"),
        "received_units": total_of(live_receipts, "units"),
        "receipt_value_cents": sum(int(str(row["receipt_value_cents"]))
                                   for row in part_rows.values()),
        "suppliers": sorted({str(row["supplier_name"]) for row in live_receipts
                             if row.get("supplier_name")}),
        "by_part": part_rows,
    }  # fmt: skip
