"""Commercial domain rules: one current price, quotation lifecycle.

Activating a price entry retires the previous active entry for
the same product and channel atomically. Quotation lines change
only while draft, sending needs lines and an open validity
window, and conversion creates one draft order with the quoted
lines, refusing a second conversion.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store


def current_price(store: Store, product_name: str, channel: str) -> int | None:
    rows = store.all_records(
        "price_entry",
        filters={
            "product_name": product_name,
            "channel": channel,
            "status": "active",
        },
    )
    if not rows:
        return None
    return int(rows[0]["price_cents"] or 0)


def _price_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "active":
        return
    for row in store.all_records(
        "price_entry",
        filters={
            "product_name": record["product_name"],
            "channel": record["channel"],
            "status": "active",
        },
    ):
        if row["code"] != record["code"]:
            store.transition("price_entry", str(row["code"]), "retired", actor)


def quotation_lines(store: Store, quotation_code: str) -> list[Record]:
    return [
        row
        for row in store.all_records("quotation_line", filters={"quotation": quotation_code})
        if row["status"] == "quoted"
    ]


def quotation_total_cents(store: Store, quotation_code: str) -> int:
    return sum(
        int(row["units"] or 0) * int(row["unit_price_cents"] or 0)
        for row in quotation_lines(store, quotation_code)
    )


def _quotation_validate(store: Store, values: Record, existing: Record | None) -> None:
    quoted, valid = date_of(values.get("quoted_on")), date_of(values.get("valid_until"))
    if quoted and valid and valid < quoted:
        raise ValidationError(
            "quotation_window", f"quotation valid until {valid} before quoted {quoted}"
        )


def _quotation_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "sent":
        return
    if not quotation_lines(store, str(record["code"])):
        raise conflict(
            "quotation_has_no_lines",
            f"quotation {record['code']!r} has no live lines to send",
        )
    valid = date_of(record["valid_until"])
    if valid is not None and valid < date.today():
        raise conflict(
            "quotation_expired",
            f"quotation {record['code']!r} validity closed {valid}",
        )


def _line_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    quotation = store.find("quotation", str(values.get("quotation")))
    if quotation is not None and quotation["status"] != "draft":
        raise conflict(
            "quotation_not_draft",
            f"quotation {quotation['code']!r} is {quotation['status']}; "
            "lines are added while draft",
        )


def convert_quotation(
    store: Store, quotation_code: str, order_code: str, actor: str
) -> dict[str, object]:
    """Create one draft sales order from an accepted quotation."""
    with store.transaction():
        quotation = store.get("quotation", quotation_code)
        if quotation["status"] != "accepted":
            raise conflict(
                "quotation_not_accepted",
                f"quotation {quotation_code!r} is {quotation['status']}; "
                "only accepted quotations convert",
            )
        if store.find("sales_order", order_code) is not None:
            raise conflict("order_code_taken", f"sales order {order_code!r} already exists")
        lines = quotation_lines(store, quotation_code)
        store.create(
            "sales_order",
            order_code,
            {
                "customer": quotation["customer"],
                "ordered_on": date.today().isoformat(),
                "notes": f"converted from quotation {quotation_code}",
            },
            actor,
        )
        for index, line in enumerate(lines, start=1):
            store.create(
                "order_line",
                f"{order_code}-line-{index}",
                {
                    "order": order_code,
                    "product_name": line["product_name"],
                    "units": line["units"],
                    "unit_price_cents": line["unit_price_cents"],
                },
                actor,
            )
        return {
            "quotation": quotation_code,
            "order": order_code,
            "lines": len(lines),
            "total_cents": quotation_total_cents(store, quotation_code),
        }


def commercial_summary(store: Store, today: date) -> dict[str, object]:
    active_prices = store.all_records("price_entry", filters={"status": "active"})
    sent = store.all_records("quotation", filters={"status": "sent"})
    return merged_summary(
        store,
        {
            "active_prices": len(active_prices),
            "open_quotation_value_cents": sum(
                quotation_total_cents(store, str(row["code"])) for row in sent
            ),
        },
        prices="price_entry",
        quotations="quotation",
        lines="quotation_line",
    )


register("price_entry", Hooks(before_transition=_price_before_transition))
register(
    "quotation",
    Hooks(
        validate=_quotation_validate,
        before_transition=_quotation_before_transition,
    ),
)
register("quotation_line", Hooks(validate=_line_validate))
