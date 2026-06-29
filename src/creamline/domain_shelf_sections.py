"""Cell builders for shelf-price integrity reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import apply_bp, date_of, int_field, per_of


def _window_days(row: Record, first: str, last: str) -> int | None:
    """Inclusive days between two date fields, when both are stated."""
    start_day, end_day = date_of(row.get(first)), date_of(row.get(last))
    return (end_day - start_day).days + 1 if start_day and end_day else None


def active_label_prices(labels: list[Record]) -> dict[str, int]:
    """Shelf price by product for the labels still active."""
    return {
        str(row["product_name"]): int_field(row, "price_cents")
        for row in labels
        if row["status"] == "active"
    }


def label_cells(labels: list[Record], shelf_end: date) -> dict[str, object]:
    """Shelf labels whose window overlaps the period."""
    active_labels = [row for row in labels if row["status"] == "active"]
    stale_active = [
        row
        for row in active_labels
        if (until := date_of(row.get("effective_to"))) is not None and until < shelf_end
    ]
    expiring = [
        row
        for row in labels
        if (until := date_of(row.get("effective_to"))) is not None
        and shelf_end.replace(day=1) <= until <= shelf_end
    ]
    return {
        "labels": len(labels),
        "labels_by_status": count_by(labels, "status"),
        "products_labelled": len({str(row["product_name"]) for row in labels}),
        "active_products": len({str(row["product_name"]) for row in active_labels}),
        "price_cents": distribution(int_field(row, "price_cents") for row in labels),
        "active_price_cents": distribution(int_field(row, "price_cents") for row in active_labels),
        "window_days": distribution(
            days
            for row in labels
            if (days := _window_days(row, "effective_from", "effective_to")) is not None
        ),
        "stale_active_codes": sorted(str(row["code"]) for row in stale_active),
        "expiring_in_period_codes": sorted(str(row["code"]) for row in expiring),
        "zero_price_codes": sorted(
            str(row["code"]) for row in labels if int_field(row, "price_cents") == 0
        ),
        "labels_per_product": distribution(
            len(group) for group in grouped_by(labels, "product_name").values()
        ),
    }


def agreement_cells(labels: list[Record], entries: list[Record]) -> dict[str, object]:
    """Active shelf labels against the latest retail price entry."""
    latest_entry: dict[str, Record] = {}
    for entry in entries:
        product = str(entry["product_name"])
        current = latest_entry.get(product)
        if current is None or str(entry["effective_from"]) > str(current["effective_from"]):
            latest_entry[product] = entry
    active_labels = [row for row in labels if row["status"] == "active"]
    label_price = {str(row["product_name"]): int_field(row, "price_cents") for row in active_labels}
    compared = sorted(set(label_price) & set(latest_entry))
    deltas = {
        product: label_price[product] - int_field(latest_entry[product], "price_cents")
        for product in compared
    }
    return {
        "retail_entries": len(entries),
        "products_with_entry": len(latest_entry),
        "compared_products": len(compared),
        "matched_products": sorted(p for p in compared if deltas[p] == 0),
        "label_above_entry_products": sorted(p for p in compared if deltas[p] > 0),
        "label_below_entry_products": sorted(p for p in compared if deltas[p] < 0),
        "label_minus_entry_cents": distribution(deltas.values()),
        "absolute_delta_cents": sum(abs(delta) for delta in deltas.values()),
        "label_without_entry_products": sorted(set(label_price) - set(latest_entry)),
        "entry_without_label_products": sorted(set(latest_entry) - set(label_price)),
        "matched_bp": ratio_bp_or_none(sum(1 for p in compared if deltas[p] == 0), len(compared)),
        "delta_by_product_cents": {p: deltas[p] for p in compared},
    }


def promotion_cells(
    promotions: list[Record], labels: list[Record], shelf_start: date, shelf_end: date
) -> dict[str, object]:
    """Promotions overlapping the period, priced against the shelf."""
    label_price = active_label_prices(labels)
    overlap_days: list[int] = []
    effective_prices: list[int] = []
    unlabelled: list[str] = []
    for promo in promotions:
        promo_start = max(date_of(promo.get("starts_on")) or shelf_start, shelf_start)
        promo_end = min(date_of(promo.get("ends_on")) or shelf_end, shelf_end)
        overlap_days.append(max(0, (promo_end - promo_start).days + 1))
        product = str(promo.get("product_name") or "")
        if product and product in label_price:
            discount = apply_bp(label_price[product], int_field(promo, "discount_bp"))
            effective_prices.append(label_price[product] - discount)
        elif product:
            unlabelled.append(str(promo["code"]))
    return {
        "promotions": len(promotions),
        "promotions_by_status": count_by(promotions, "status"),
        "whole_shop_promotions": sum(1 for p in promotions if not p.get("product_name")),
        "product_promotions": sum(1 for p in promotions if p.get("product_name")),
        "discount_bp": distribution(int_field(p, "discount_bp") for p in promotions),
        "overlap_days_in_period": distribution(overlap_days),
        "minimum_spend_cents": distribution(
            int_field(p, "minimum_spend_cents") for p in promotions
        ),
        "effective_price_cents": distribution(effective_prices),
        "promotion_without_label_codes": sorted(unlabelled),
        "deepest_discount_bp": max((int_field(p, "discount_bp") for p in promotions), default=None),
    }


def transfer_cells(transfers: list[Record], shelf_end: date) -> dict[str, object]:
    """Stock movements dispatched in the period, netted by location."""
    received = [row for row in transfers if row["status"] == "received"]
    dispatched = [row for row in transfers if row["status"] == "dispatched"]
    cancelled = [row for row in transfers if row["status"] == "cancelled"]
    net_by_location: dict[str, int] = {}
    for row in transfers:
        if row["status"] == "cancelled":
            continue
        units = int_field(row, "units")
        net_by_location[str(row["from_location"])] = (
            net_by_location.get(str(row["from_location"]), 0) - units
        )
        net_by_location[str(row["to_location"])] = (
            net_by_location.get(str(row["to_location"]), 0) + units
        )
    transit_ages = [
        (shelf_end - sent).days
        for row in dispatched
        if (sent := date_of(row.get("transferred_on"))) is not None
    ]
    return {
        "transfers": len(transfers),
        "transfers_by_status": count_by(transfers, "status"),
        "units_moved": total_of(received, "units") + total_of(dispatched, "units"),
        "units_received": total_of(received, "units"),
        "units_in_transit": total_of(dispatched, "units"),
        "units_cancelled": total_of(cancelled, "units"),
        "cancelled_bp": ratio_bp_or_none(len(cancelled), len(transfers)),
        "net_units_by_location": dict(sorted(net_by_location.items())),
        "units_by_product": {
            product: total_of(group, "units")
            for product, group in sorted(grouped_by(transfers, "product_name").items())
        },
        "routes": count_by(transfers, lambda row: f"{row['from_location']}>{row['to_location']}"),
        "in_transit_age_days": distribution(transit_ages),
        "stuck_transfer_codes": sorted(
            str(row["code"])
            for row in dispatched
            if (sent := date_of(row.get("transferred_on"))) is not None
            and (shelf_end - sent).days > 7
        ),
        "units_per_transfer": distribution(int_field(row, "units") for row in transfers),
    }


def till_side_cells(
    sales: list[Record], returns: list[Record], wastage: list[Record], labels: list[Record]
) -> dict[str, object]:
    """Market sales, refunds, and wastage priced against the shelf."""
    label_price = active_label_prices(labels)
    priced_sales = [row for row in sales if str(row["product_name"]) in label_price]
    at_label = [
        row
        for row in priced_sales
        if int_field(row, "unit_price_cents") == label_price[str(row["product_name"])]
    ]
    above_label = [
        row
        for row in priced_sales
        if int_field(row, "unit_price_cents") > label_price[str(row["product_name"])]
    ]
    below_label = [
        row
        for row in priced_sales
        if int_field(row, "unit_price_cents") < label_price[str(row["product_name"])]
    ]
    sales_value = sum(int_field(r, "units") * int_field(r, "unit_price_cents") for r in sales)
    label_value = sum(
        int_field(r, "units") * label_price[str(r["product_name"])] for r in priced_sales
    )
    refund_total = total_of(returns, "refund_cents")
    returned_units = total_of(returns, "units")
    wastage_units = total_of(wastage, "units")
    return {
        "market_sales": len(sales),
        "sales_units": total_of(sales, "units"),
        "sales_value_cents": sales_value,
        "sales_at_label": len(at_label),
        "sales_above_label": len(above_label),
        "sales_below_label": len(below_label),
        "sales_without_label_products": sorted(
            {str(r["product_name"]) for r in sales} - set(label_price)
        ),
        "label_value_of_priced_sales_cents": label_value,
        "sales_minus_label_value_cents": sum(
            int_field(r, "units") * int_field(r, "unit_price_cents") for r in priced_sales
        )
        - label_value,
        "returns": len(returns),
        "returned_units": returned_units,
        "refund_cents": refund_total,
        "refund_per_returned_unit_cents": per_of(refund_total, returned_units),
        "returns_by_reason": count_by(returns, "reason"),
        "returns_by_condition": count_by(returns, "condition"),
        "wastage_units": wastage_units,
        "wastage_cost_cents": sum(
            int_field(r, "units") * int_field(r, "unit_cost_cents") for r in wastage
        ),
        "wastage_at_label_cents": sum(
            int_field(r, "units") * label_price.get(str(r["product_name"]), 0) for r in wastage
        ),
        "wastage_by_reason": count_by(wastage, "reason"),
    }


def route_transfer_cells(transfers: list[Record]) -> dict[str, object]:
    """Units and outcomes stated per transfer route."""
    shelf_cells: dict[str, object] = {}
    routes = grouped_by(transfers, lambda row: f"{row['from_location']}>{row['to_location']}")
    for route, group in sorted(routes.items()):
        route_received = [row for row in group if row["status"] == "received"]
        route_dispatched = [row for row in group if row["status"] == "dispatched"]
        route_cancelled = [row for row in group if row["status"] == "cancelled"]
        shelf_cells[route] = {
            "transfers": len(group),
            "products": len({str(row["product_name"]) for row in group}),
            "units": total_of(group, "units"),
            "units_received": total_of(route_received, "units"),
            "units_in_transit": total_of(route_dispatched, "units"),
            "units_cancelled": total_of(route_cancelled, "units"),
            "received_bp": ratio_bp_or_none(len(route_received), len(group)),
            "largest_transfer_units": max((int_field(row, "units") for row in group), default=None),
        }
    return shelf_cells


def promotion_product_cells(promotions: list[Record], labels: list[Record]) -> dict[str, object]:
    """Discount depth and effective price stated per promoted product."""
    label_price = active_label_prices(labels)
    shelf_cells: dict[str, object] = {}
    product_promos = [row for row in promotions if row.get("product_name")]
    for product, group in sorted(grouped_by(product_promos, "product_name").items()):
        deepest = max(int_field(row, "discount_bp") for row in group)
        shelf_price = label_price.get(product)
        shelf_cells[product] = {
            "promotions": len(group),
            "deepest_discount_bp": deepest,
            "label_price_cents": shelf_price,
            "effective_price_cents": (
                shelf_price - apply_bp(shelf_price, deepest) if shelf_price is not None else None
            ),
            "minimum_spend_cents": max(int_field(row, "minimum_spend_cents") for row in group),
            "statuses": count_by(group, "status"),
        }
    return shelf_cells
