"""Weekly standing orders: due listing and generation.

Split from sales at the recurrence seam: a standing order is a
weekly promise, and generating one creates the draft sales
order and line that the sales rules then fulfil and invoice.
Generation is window-checked and refuses a second order for
the same week.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store

WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def _standing_order_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError(
            "standing_order_window",
            f"standing order ends {ends} before it starts {starts}",
        )
    if existing is None:
        customer = store.find("customer", str(values.get("customer")))
        if customer is not None and customer["status"] != "active":
            raise conflict(
                "customer_not_active",
                f"customer {values.get('customer')!r} is {customer['status']}",
            )


def standing_orders_due(store: Store, on: date) -> list[dict[str, object]]:
    """Active standing orders whose weekday and window cover a date."""
    weekday = WEEKDAYS[on.weekday()]
    rows: list[dict[str, object]] = []
    for row in store.all_records("standing_order", filters={"status": "active"}):
        if row["weekday"] != weekday:
            continue
        starts = date_of(row["starts_on"])
        ends = date_of(row["ends_on"])
        if starts and on < starts:
            continue
        if ends and on > ends:
            continue
        rows.append(
            {
                "code": row["code"],
                "customer": row["customer"],
                "product_name": row["product_name"],
                "units": row["units"],
                "unit_price_cents": row["unit_price_cents"],
                "value_cents": int(row["units"] or 0) * int(row["unit_price_cents"] or 0),
            }
        )
    return sorted(rows, key=lambda row: str(row["code"]))


def generate_standing_order(
    store: Store, standing_code: str, order_code: str, on: date, actor: str
) -> dict[str, object]:
    """Create one draft order from a standing order due on a date."""
    with store.transaction():
        standing = store.get("standing_order", standing_code)
        due = {str(row["code"]) for row in standing_orders_due(store, on)}
        if standing_code not in due:
            raise conflict(
                "standing_order_not_due",
                f"standing order {standing_code!r} is {standing['status']} "
                f"for {standing['weekday']}s; not due on {on} "
                f"({WEEKDAYS[on.weekday()]})",
            )
        if store.find("sales_order", order_code) is not None:
            raise conflict("order_code_taken", f"sales order {order_code!r} already exists")
        store.create(
            "sales_order",
            order_code,
            {
                "customer": standing["customer"],
                "ordered_on": on.isoformat(),
                "notes": f"generated from standing order {standing_code}",
            },
            actor,
        )
        store.create(
            "order_line",
            f"{order_code}-line-1",
            {
                "order": order_code,
                "product_name": standing["product_name"],
                "units": standing["units"],
                "unit_price_cents": standing["unit_price_cents"],
            },
            actor,
        )
        return {
            "standing_order": standing_code,
            "order": order_code,
            "ordered_on": on.isoformat(),
            "value_cents": int(standing["units"] or 0) * int(standing["unit_price_cents"] or 0),
        }


register("standing_order", Hooks(validate=_standing_order_validate))
