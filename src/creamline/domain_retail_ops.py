"""Retail operations rules and reports: labels, returns, wastage.

One active price label per product. A quality return is never
resalable. Transfers move between different locations and stuck
in-transit stock is named. Click-and-collect promises collection
no earlier than ordering, and no-show value is stated in cents.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.errors import ValidationError
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import date_of, int_field, ratio_bp

STUCK_TRANSFER_DAYS = 7


def wastage_value_cents(row: Record) -> int:
    """One wastage line valued at cost: units times unit cost."""
    return int_field(row, "units") * int_field(row, "unit_cost_cents")


def _label_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("effective_to")) < str(values.get("effective_from")):
        raise ValidationError(
            "price_label_window",
            f"label effective to {values.get('effective_to')} before "
            f"from {values.get('effective_from')}",
        )
    if values.get("status") in (None, "active"):
        _require_label_free(store, values.get("product_name"), existing)


def _transfer_validate(store: Store, values: Record, existing: Record | None) -> None:
    source = str(values.get("from_location") or "").strip().lower()
    destination = str(values.get("to_location") or "").strip().lower()
    if source == destination:
        raise ValidationError(
            "stock_transfer_same_location",
            f"transfer from {values.get('from_location')!r} to itself moves nothing",
        )


def _return_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("reason") == "quality" and values.get("condition") == "resalable":
        raise ValidationError(
            "customer_return_quality_resalable",
            "a quality return is quarantined or disposed, never resalable",
        )


def _collect_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("collect_on")) < str(values.get("ordered_on")):
        raise ValidationError(
            "click_collect_before_order",
            f"collection promised {values.get('collect_on')} before "
            f"ordering {values.get('ordered_on')}",
        )


def _require_label_free(store: Store, product: Value, existing: Record | None) -> None:
    store.require_unique(
        "price_label",
        {"product_name": product, "status": "active"},
        "price_label_already_active",
        f"an active price label for {product!r}",
        existing=existing,
    )


def _label_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "active":
        _require_label_free(store, record["product_name"], record)


def _product_row(name: str, returns: list[Record], wastage: list[Record]) -> dict[str, object]:
    return {
        "product_name": name,
        "refund_cents": sum(int_field(r, "refund_cents") for r in returns),
        "wastage_cents": sum(wastage_value_cents(r) for r in wastage),
        "units": sum(int_field(r, "units") for r in returns + wastage),
    }


def returns_wastage_report(store: Store, period: str) -> dict[str, object]:
    """Refunds and wastage value by reason and product."""
    returns = period_rows(
        store, "customer_return", "returned_on", period, only_statuses=("recorded",)
    )
    wastage = period_rows(store, "shop_wastage", "wasted_on", period, only_statuses=("recorded",))
    wastage_value = sum(wastage_value_cents(row) for row in wastage)
    returned = grouped_by(returns, "product_name")
    wasted = grouped_by(wastage, "product_name")
    names = list(returned) + [name for name in wasted if name not in returned]
    products = sorted(
        (_product_row(name, returned.get(name, []), wasted.get(name, [])) for name in names),
        key=lambda row: -(int(str(row["refund_cents"])) + int(str(row["wastage_cents"]))),
    )
    returns_wastage_report_figures: dict[str, object] = {
        "returns": len(returns),
        "refund_cents": sum(int_field(row, "refund_cents") for row in returns),
        "returns_by_reason": count_by(returns, "reason"),
        "refund_by_reason": sum_by(returns, "reason", "refund_cents"),
        "quarantined": count_where(returns, "condition", "quarantine"),
        "wastage_lines": len(wastage),
        "wastage_cents": wastage_value,
        "wastage_by_reason": count_by(wastage, "reason"),
        "products": products,
    }
    return period_report(period, **returns_wastage_report_figures)


def _lead_days(row: Record) -> int | None:
    ordered, collect = date_of(row["ordered_on"]), date_of(row["collect_on"])
    return (collect - ordered).days if ordered and collect else None


def click_collect_report(store: Store, period: str) -> dict[str, object]:
    """Click-and-collect fulfilment, no-shows, and lead time."""
    orders = period_rows(store, "click_collect_order", "ordered_on", period)

    def total_cents(rows: list[Record]) -> int:
        return sum(int_field(row, "total_cents") for row in rows)

    collected = [row for row in orders if row["status"] == "collected"]
    no_show = [row for row in orders if row["status"] == "no_show"]
    decided = len(collected) + len(no_show)
    lead_days = [days for row in orders if (days := _lead_days(row)) is not None]
    click_collect_report_figures: dict[str, object] = {
        "orders": len(orders),
        "orders_by_status": count_by(orders, "status"),
        "collected_cents": total_cents(collected),
        "no_show_cents": total_cents(no_show),
        "no_show_bp": ratio_bp(len(no_show), decided) if decided else 0,
        "average_lead_days": sum(lead_days) // len(lead_days) if lead_days else 0,
        "open_value_cents": total_cents(
            [row for row in orders if row["status"] in ("placed", "ready")]
        ),
    }
    return period_report(period, **click_collect_report_figures)


def _days_left(row: Record, today: date) -> int:
    return ((date_of(row["effective_to"]) or today) - today).days


def _label_row(row: Record, today: date) -> dict[str, object]:
    retail_out: dict[str, object] = {
        "label": row["code"],
        "price_cents": int_field(row, "price_cents"),
        "days_left": _days_left(row, today),
    }
    retail_out.update(pick(row, "product_name", "effective_to"))
    return retail_out


def _days_in_transit(row: Record, today: date) -> int:
    return (today - (date_of(row["transferred_on"]) or today)).days


def _transfer_row(row: Record, today: date) -> dict[str, object]:
    retail_out: dict[str, object] = {
        "transfer": row["code"],
        "units": int_field(row, "units"),
        "days_in_transit": _days_in_transit(row, today),
    }
    retail_out.update(pick(row, "product_name", "from_location", "to_location"))
    return retail_out


def shop_floor_report(store: Store, today: date) -> dict[str, object]:
    """Active labels expiring soon and stuck stock transfers."""
    labels = [row for row in store.all_records("price_label") if row["status"] == "active"]
    expiring = [_label_row(row, today) for row in labels if _days_left(row, today) <= 7]
    transfers = [
        row for row in store.all_records("stock_transfer") if row["status"] == "dispatched"
    ]
    stuck = [
        _transfer_row(row, today)
        for row in transfers
        if _days_in_transit(row, today) > STUCK_TRANSFER_DAYS
    ]
    shop_floor_report_figures: dict[str, object] = {
        "active_labels": len(labels),
        "labels_expiring_soon": sorted(expiring, key=lambda row: int(str(row["days_left"]))),
        "in_transit": len(transfers),
        "stuck_transfers": stuck,
    }
    return as_of_report(today, **shop_floor_report_figures)


register("price_label", validate=_label_validate, before_transition=_label_before_transition)
register("stock_transfer", validate=_transfer_validate)
register("customer_return", validate=_return_validate)
register("click_collect_order", validate=_collect_validate)
