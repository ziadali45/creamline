"""Workshop domain rules: stock-bound part issues, work orders.

Issuing parts decrements spare-part stock in the same
transaction and refuses beyond stock on hand; returning restores
it. Work orders open only on live equipment, due dates follow
opening, and completion stamps the equipment service date.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import merged_summary, pick, ranked_by
from creamline.units import date_of


def _work_order_validate(store: Store, values: Record, existing: Record | None) -> None:
    opened, due = date_of(values.get("opened_on")), date_of(values.get("due_on"))
    if opened and due and due < opened:
        raise ValidationError("work_order_window", f"work order due {due} before opened {opened}")
    if existing is None:
        equipment = store.find("equipment", str(values.get("equipment")))
        if equipment is not None and equipment["status"] == "retired":
            raise conflict(
                "equipment_retired",
                f"equipment {equipment['code']!r} is retired; work orders open on live machines",
            )


def _work_order_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "done":
        return
    today = date.today().isoformat()
    store.adjust(
        "work_order",
        str(record["code"]),
        {"completed_on": today},
        actor,
        "work_order_completed",
        str(record["title"]),
    )
    store.adjust(
        "equipment",
        str(record["equipment"]),
        {"last_serviced_on": today},
        actor,
        "equipment_serviced",
        f"work order {record['code']}",
    )


def _part_issue_validate(store: Store, values: Record) -> None:
    order = store.find("work_order", str(values.get("work_order")))
    if order is not None and order["status"] in ("done", "cancelled"):
        raise conflict(
            "work_order_closed",
            f"work order {order['code']!r} is {order['status']}; parts issue to open jobs",
        )
    part = store.find("spare_part", str(values.get("part")))
    if part is not None and int(values.get("units") or 0) > int(part["stock_count"] or 0):
        raise conflict(
            "insufficient_stock",
            f"part {part['code']!r} holds {part['stock_count']} in stock, "
            f"issue of {values.get('units')} refused",
        )


# Each part movement's stock direction and audit wording: issue and
# return records name the work order, receipt records the date.
PART_MOVES = {
    "part_issued": (-1, "for", "work_order"),
    "part_returned": (1, "from", "work_order"),
    "part_received": (1, "received", "received_on"),
    "part_receipt_voided": (-1, "from", "received_on"),
}


def move_part_stock(store: Store, record: Record, actor: str, action: str) -> None:
    """Move spare-part stock for one part movement in its transaction.

    The action is explicit at the call site; direction and audit
    detail derive from PART_MOVES so issue, return, receipt, and
    receipt-void cannot drift apart. Changes stay empty: stock is
    an exact integer increment, never a status write.
    """
    sign, wording, field = PART_MOVES[action]
    units = int(record["units"] or 0)
    store.adjust(
        "spare_part",
        str(record["part"]),
        {},
        actor,
        action,
        f"{record['units']} {wording} {record[field]}",
        increments={"stock_count": sign * units},
    )


def _part_issue_after_create(store: Store, record: Record, actor: str) -> None:
    move_part_stock(store, record, actor, "part_issued")


def _part_issue_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "returned":
        move_part_stock(store, record, actor, "part_returned")


def _reorder_row(row: Record) -> dict[str, object]:
    return {
        **pick(row, "code", "name", "stock_count", "reorder_level"),
        "shortfall": int(row["reorder_level"] or 0) - int(row["stock_count"] or 0),
        "unit_cost_cents": row["unit_cost_cents"],
    }


def reorder_report(store: Store) -> list[dict[str, object]]:
    """Active parts at or below reorder level, shortest cover first."""
    parts = [
        row
        for row in store.all_records("spare_part", filters={"status": "active"})
        if int(row["stock_count"] or 0) <= int(row["reorder_level"] or 0)
    ]
    rows = [_reorder_row(row) for row in parts]
    return ranked_by(rows, "shortfall")


def workshop_summary(store: Store, today: date) -> dict[str, object]:
    overdue = [
        row
        for row in store.all_records("work_order")
        if row["status"] in ("open", "in_progress")
        and row["due_on"]
        and str(row["due_on"]) < today.isoformat()
    ]
    parts = store.all_records("spare_part", filters={"status": "active"})
    return merged_summary(
        store,
        {
            "overdue_work_orders": len(overdue),
            "parts_to_reorder": len(reorder_report(store)),
            "stock_value_cents": sum(
                int(row["stock_count"] or 0) * int(row["unit_cost_cents"] or 0) for row in parts
            ),
        },
        parts="spare_part",
        work_orders="work_order",
        issues="part_issue",
    )


register(
    "work_order", validate=_work_order_validate, before_transition=_work_order_before_transition
)
register(
    "part_issue",
    validate_create=_part_issue_validate,
    after_create=_part_issue_after_create,
    after_transition=_part_issue_after_transition,
)
