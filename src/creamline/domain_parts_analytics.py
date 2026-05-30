"""Spare-parts economics: consumption, cover, and stock exposure.

Issues and receipts cohort on their dates in the period; a return
is read from the issue cohort's status because part_issue stores
no return date, so a part issued in June and returned in July
nets against June. Consumption values at each part's current
unit cost -- an issue stores no price -- while receipts carry
their own delivery price, so receipt variance against current
cost is exact. Stock is the current count: cover divides it by
the period's net daily consumption and dead stock is active
stock no issue has ever drawn on. Opening stock history does
not exist, so a period stock movement reconciliation is None.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_workshop import reorder_report
from creamline.domain_workshop_depth import receipt_spend
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    code_list,
    distribution,
    grouped_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sorted_codes,
    sum_by,
)
from creamline.units import period_bounds

_PARTS_BASIS = {
    "cohort": "issues/receipts dated in period; returns read from issue status, no return date",
    "consumption_value": "net issued units at the part's current unit_cost_cents",
    "cover_days": "stock_count x period days // net issued units, net-positive parts only",
    "dead_stock": "active parts holding stock that no issue in any period has drawn on",
    "receipt_variance": "receipt unit price against the part's current unit cost",
    "gaps_none": "return date, opening stock history, issue price, holding cost rate",
}


def _units(row: Record) -> int:
    return int(str(row["units"] or 0))


def _part_row(
    part: Record,
    issued: list[Record],
    receipts: list[Record],
    days: int,
    ever_issued: set[str],
) -> dict[str, object]:
    stock, level, cost = (
        int(str(part[field] or 0))
        for field in (
            "stock_count",
            "reorder_level",
            "unit_cost_cents",
        )
    )
    gross = sum(_units(row) for row in issued)
    returned = sum(_units(row) for row in issued if row["status"] == "returned")
    net = gross - returned
    received = sum(_units(row) for row in receipts)
    spend = sum(receipt_spend(row) for row in receipts)
    return {
        "part": part["code"],
        "equipment": part["equipment"],
        "status": part["status"],
        "stock_count": stock,
        "reorder_level": level,
        "stock_value_cents": stock * cost,
        "issued_units": gross,
        "returned_units": returned,
        "net_units": net,
        "consumption_cents": net * cost,
        "received_units": received,
        "receipt_spend_cents": spend,
        "receipt_weighted_price_cents": spend // received if received else None,
        "cover_days": stock * days // net if net > 0 else None,
        "below_reorder": part["status"] == "active" and stock <= level,
        "dead_stock": part["status"] == "active" and stock > 0 and part["code"] not in ever_issued,
    }


def spare_parts_economics_report(store: Store, period: str) -> dict[str, object]:
    """Consumption cost, cover, dead stock, and receipt pricing."""
    parts_start, parts_end = period_bounds(period)
    days = (parts_end - parts_start).days + 1
    issues = period_rows(store, "part_issue", "issued_on", period)
    receipts = period_rows(
        store, "part_receipt", "received_on", period, only_statuses=("recorded",)
    )
    parts = store.all_records("spare_part")
    orders = records_by_code(store, "work_order")
    ever_issued = {str(row["part"]) for row in store.all_records("part_issue")}
    by_part_issues, by_part_receipts = grouped_by(issues, "part"), grouped_by(receipts, "part")
    part_rows = [
        _part_row(
            part,
            by_part_issues.get(str(part["code"]), []),
            by_part_receipts.get(str(part["code"]), []),
            days,
            ever_issued,
        )
        for part in sorted(parts, key=lambda row: str(row["code"]))
    ]
    active = [row for row in part_rows if row["status"] == "active"]
    stock_value = sum(int(str(row["stock_value_cents"])) for row in active)
    issued_units = sum(_units(row) for row in issues)
    returned_units = sum(_units(row) for row in issues if row["status"] == "returned")
    done_orders = {
        str(row["work_order"])
        for row in issues
        if str(row["work_order"]) in orders and orders[str(row["work_order"])]["status"] == "done"
    }
    cost_of = {str(part["code"]): int(str(part["unit_cost_cents"] or 0)) for part in parts}

    def equipment_of(row: Record) -> str:
        order = orders.get(str(row["work_order"]))
        return str(order["equipment"]) if order else "unknown"

    def net_cost(row: Record) -> int:
        # A returned issue nets to zero: it left stock and came back.
        if row["status"] == "returned":
            return 0
        return _units(row) * cost_of.get(str(row["part"]), 0)

    dearer = [
        row
        for row in receipts
        if int(str(row["unit_cost_cents"] or 0)) > cost_of.get(str(row["part"]), 0)
    ]
    covers = [int(str(row["cover_days"])) for row in part_rows if row["cover_days"] is not None]
    reorder = reorder_report(store)
    parts_sections: dict[str, object] = {
        "parts": part_rows,
        "issue_lines": len(issues),
        "issued_units": issued_units,
        "returned_units": returned_units,
        "net_units": issued_units - returned_units,
        "returns_bp": ratio_bp_or_none(returned_units, issued_units),
        "consumption_cents": sum(int(str(row["consumption_cents"])) for row in part_rows),
        "consumption_by_equipment": {
            name: sum(net_cost(row) for row in group)
            for name, group in sorted(grouped_by(issues, equipment_of).items())
        },
        "units_per_done_work_order_x100": (
            sum(_units(row) for row in issues if str(row["work_order"]) in done_orders)
            * 100
            // len(done_orders)
            if done_orders
            else None
        ),
        "done_work_orders_with_parts": len(done_orders),
        "receipt_lines": len(receipts),
        "received_units": sum(_units(row) for row in receipts),
        "receipt_spend_cents": sum(receipt_spend(row) for row in receipts),
        "receipt_spend_by_supplier": dict(
            sorted(sum_by(receipts, "supplier_name", receipt_spend).items())
        ),
        "receipts_above_current_cost": sorted_codes(dearer),
        "active_stock_value_cents": stock_value,
        "obsolete_stock_value_cents": sum(
            int(str(row["stock_value_cents"])) for row in part_rows if row["status"] != "active"
        ),
        "top_part_share_bp": ratio_bp_or_none(
            max((int(str(row["stock_value_cents"])) for row in active), default=0), stock_value
        ),
        "dead_stock": sorted(str(row["part"]) for row in part_rows if row["dead_stock"]),
        "dead_stock_value_cents": sum(
            int(str(row["stock_value_cents"])) for row in part_rows if row["dead_stock"]
        ),
        "cover_days": distribution(covers),
        "cover_under_30d": sorted(
            str(row["part"])
            for row in part_rows
            if row["cover_days"] is not None and int(str(row["cover_days"])) < 30
        ),
        "no_consumption": sorted(
            str(row["part"]) for row in active if int(str(row["net_units"])) <= 0
        ),
        "reorder_parts": code_list(reorder),
        "reorder_cost_cents": sum(
            max(0, int(str(row["shortfall"]))) * int(str(row["unit_cost_cents"])) for row in reorder
        ),
        "opening_stock_reconciliation": None,
        "holding_cost_cents": None,
    }
    return analytics_report(period, _PARTS_BASIS, parts_sections)
