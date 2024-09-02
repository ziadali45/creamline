"""Procurement domain rules: receipt ceilings and order completion.

A goods receipt increments its purchase line atomically and may
not push cumulative receipts past the ordered quantity. A line
completes exactly at its ordered quantity; an order may move to
received only when every line is complete. Lines cannot be added
to an order that has left draft.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary

if TYPE_CHECKING:
    from creamline.store import Store


def _line_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    order = store.find("purchase_order", str(values.get("purchase_order")))
    if order is not None and order["status"] != "draft":
        raise conflict(
            "order_not_draft",
            f"purchase order {order['code']!r} is {order['status']}; lines change only in draft",
        )


def _receipt_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    line = store.find("purchase_line", str(values.get("purchase_line")))
    if line is None:
        return
    order = store.find("purchase_order", str(line["purchase_order"]))
    if order is not None and order["status"] != "approved":
        raise conflict(
            "order_not_approved",
            f"purchase order {order['code']!r} is {order['status']}; "
            "goods receipt needs an approved order",
        )
    already = int(line["received_units"] or 0)
    incoming = int(values.get("units") or 0)
    if already + incoming > int(line["units"] or 0):
        raise conflict(
            "receipt_exceeds_order",
            f"line {line['code']!r} ordered {line['units']} units, "
            f"{already} received, receipt of {incoming} exceeds the order",
        )


def _receipt_after_create(store: Store, record: Record, actor: str) -> None:
    line = store.get("purchase_line", str(record["purchase_line"]))
    received = int(line["received_units"] or 0) + int(record["units"] or 0)
    changes: dict[str, object] = {"received_units": received}
    if received == int(line["units"] or 0):
        changes["status"] = "complete"
    store.adjust(
        "purchase_line",
        str(record["purchase_line"]),
        changes,  # type: ignore[arg-type]
        actor,
        action="goods_received",
        detail=str(record["code"]),
    )


def _order_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "received":
        return
    lines = store.all_records("purchase_line", filters={"purchase_order": str(record["code"])})
    open_lines = [row["code"] for row in lines if row["status"] != "complete"]
    if not lines or open_lines:
        raise conflict(
            "order_incomplete",
            f"purchase order {record['code']!r} cannot receive: "
            f"incomplete lines {open_lines or 'none ordered'}",
        )


def order_total_cents(store: Store, code: str) -> dict[str, object]:
    order = store.get("purchase_order", code)
    lines = store.all_records("purchase_line", filters={"purchase_order": code})
    return {
        "order": code,
        "vendor": order["vendor"],
        "status": order["status"],
        "lines": [
            {
                "code": row["code"],
                "description": row["description"],
                "units": row["units"],
                "received_units": row["received_units"],
                "unit_price_cents": row["unit_price_cents"],
                "line_total_cents": int(row["units"] or 0) * int(row["unit_price_cents"] or 0),
                "status": row["status"],
            }
            for row in lines
        ],
        "total_cents": sum(
            int(row["units"] or 0) * int(row["unit_price_cents"] or 0) for row in lines
        ),
    }


def procurement_summary(store: Store, today: date) -> dict[str, object]:
    overdue = [
        {
            "code": row["code"],
            "vendor": row["vendor"],
            "expected_on": row["expected_on"],
        }
        for row in store.all_records("purchase_order", filters={"status": "approved"})
        if row["expected_on"] and str(row["expected_on"]) < today.isoformat()
    ]
    return merged_summary(
        store,
        {
            "overdue_orders": overdue,
            "overdue_count": len(overdue),
            "open_order_value_cents": sum(
                int(row["units"] or 0) * int(row["unit_price_cents"] or 0)
                for row in store.all_records("purchase_line", filters={"status": "open"})
            ),
        },
        vendors="vendor",
        orders="purchase_order",
        lines="purchase_line",
    )


register("purchase_line", Hooks(validate=_line_validate))
register(
    "goods_receipt",
    Hooks(validate=_receipt_validate, after_create=_receipt_after_create),
)
register("purchase_order", Hooks(before_transition=_order_before_transition))
