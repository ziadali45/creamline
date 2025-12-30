"""Weekly standing orders: due listing and generation.

Split from sales at the recurrence seam: a standing order is a
weekly promise, and generating one creates the draft sales
order and line that the sales rules then fulfil and invoice.
Generation is window-checked and refuses a second order for
the same week.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick, sorted_by
from creamline.units import WEEKDAYS, date_of

GENERATED_NOTE = "generated from standing order "


def _standing_order_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError(
            "standing_order_window", f"standing order ends {ends} before it starts {starts}"
        )
    if existing is None:
        customer = store.find("customer", str(values.get("customer")))
        if customer is not None and customer["status"] != "active":
            raise conflict(
                "customer_not_active",
                f"customer {values.get('customer')!r} is {customer['status']}",
            )


def _due_row(row: Record) -> dict[str, object]:
    return {
        **pick(row, "code", "customer", "product_name", "units", "unit_price_cents"),
        "value_cents": int(row["units"] or 0) * int(row["unit_price_cents"] or 0),
    }


def occurrence_dates(row: Record, start: date, end: date) -> list[date]:
    """The order's weekday dates in [start, end] inside its window.

    One home for the recurrence rule: the due listing asks for a
    single date, period analytics ask for a month of them, and the
    two cannot disagree about which weeks were promised.
    """
    first = max(start, date_of(row["starts_on"]) or start)
    last = min(end, date_of(row["ends_on"]) or end)
    wanted = WEEKDAYS.index(str(row["weekday"]))
    day = first + timedelta(days=(wanted - first.weekday()) % 7)
    dates = []
    while day <= last:
        dates.append(day)
        day += timedelta(days=7)
    return dates


def standing_orders_due(store: Store, on: date) -> list[dict[str, object]]:
    """Active standing orders whose weekday and window cover a date."""
    due = [
        row
        for row in store.all_records("standing_order", filters={"status": "active"})
        if occurrence_dates(row, on, on)
    ]
    return sorted_by([_due_row(row) for row in due], "code")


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
                "notes": f"{GENERATED_NOTE}{standing_code}",
            },
            actor,
        )
        store.create(
            "order_line",
            f"{order_code}-line-1",
            {"order": order_code, **pick(standing, "product_name", "units", "unit_price_cents")},
            actor,
        )
        return {
            "standing_order": standing_code,
            "order": order_code,
            "ordered_on": on.isoformat(),
            "value_cents": int(standing["units"] or 0) * int(standing["unit_price_cents"] or 0),
        }


register("standing_order", validate=_standing_order_validate)
