"""Shelf-price integrity: labels, price entries, promotions agreed.

The shop floor states labels expiring and transfers stuck; the
promotion report states discount windows. Neither agrees the
price on the shelf with the price list, the promotion, or what
the market stall actually charged. This report makes that
agreement for a period, with transfers netted by location and
refunds and wastage priced against the shelf. No shelf stock
count, label printing cost, or competitor price is recorded:
those figures are ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_shelf_sections import (
    active_label_prices,
    agreement_cells,
    label_cells,
    promotion_cells,
    promotion_product_cells,
    route_transfer_cells,
    till_side_cells,
    transfer_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import count_by, grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field, period_bounds, previous_period

_SHELF_BASIS = {
    "cohort": "labels and promotions overlapping the period; transfers, sales, returns, "
    "and wastage dated in it",
    "labels": "window overlap with the period; stale means active past its effective_to",
    "agreement": "active label against the latest retail price entry at period end",
    "promotions": "overlap clipped to the period; effective price off the active label",
    "transfers": "dispatched in the period; cancelled moves net to nothing",
    "till_side": "market sale unit price against the active label for the product",
    "previous": "the same label, transfer, and sales derivations over the previous period",
}

_SHELF_GAPS = {
    "shelf_units_on_hand": None,
    "label_printing_cost_cents": None,
    "competitor_price_cents": None,
    "footfall": None,
}


def _overlapping(rows: list[Record], first: str, last: str, period: str) -> list[Record]:
    """Rows whose stated window overlaps the period."""
    shelf_start, shelf_end = period_bounds(period)
    kept: list[Record] = []
    for row in rows:
        row_start, row_end = date_of(row.get(first)), date_of(row.get(last))
        if (
            row_start is not None
            and row_end is not None
            and row_start <= shelf_end
            and row_end >= shelf_start
        ):
            kept.append(row)
    return kept


def _shelf_headline(store: Store, period: str) -> dict[str, int]:
    """Labels starting, units transferred, and sales for one period."""
    headline_labels = in_period(store.all_records("price_label"), "effective_from", period)
    headline_transfers = in_period(store.all_records("stock_transfer"), "transferred_on", period)
    headline_sales = in_period(store.all_records("market_sale"), "sold_on", period)
    return {
        "labels_starting": len(headline_labels),
        "units_transferred": total_of(headline_transfers, "units"),
        "sales_units": total_of(headline_sales, "units"),
    }


def _product_cells(
    labels: list[Record], transfers: list[Record], sales: list[Record]
) -> dict[str, object]:
    """One row per product: shelf price, movement, and stall sales."""
    label_price = active_label_prices(labels)
    transfers_by_product = grouped_by(transfers, "product_name")
    sales_by_product = grouped_by(sales, "product_name")
    products = sorted(set(label_price) | set(transfers_by_product) | set(sales_by_product))
    shelf_cells: dict[str, object] = {}
    for product in products:
        product_sales = sales_by_product.get(product, [])
        product_units = total_of(product_sales, "units")
        product_value = sum(
            int_field(row, "units") * int_field(row, "unit_price_cents") for row in product_sales
        )
        shelf_cells[product] = {
            "label_price_cents": label_price.get(product),
            "units_transferred": total_of(transfers_by_product.get(product, []), "units"),
            "sales_units": product_units,
            "sales_value_cents": product_value,
            "average_sale_price_cents": product_value // product_units if product_units else None,
            "average_minus_label_cents": (
                product_value // product_units - label_price[product]
                if product_units and product in label_price
                else None
            ),
        }
    return shelf_cells


def shelf_price_report(store: Store, period: str) -> dict[str, object]:
    """Shelf, list, promotion, and stall price agreement for a period."""
    shelf_start, shelf_end = period_bounds(period)
    labels = _overlapping(
        store.all_records("price_label"), "effective_from", "effective_to", period
    )
    entries = [
        row
        for row in store.all_records("price_entry")
        if row["channel"] == "retail"
        and row["status"] != "retired"
        and str(row["effective_from"]) <= shelf_end.isoformat()
    ]
    promotions = _overlapping(store.all_records("shop_promotion"), "starts_on", "ends_on", period)
    transfers = in_period(store.all_records("stock_transfer"), "transferred_on", period)
    sales = in_period(store.all_records("market_sale"), "sold_on", period)
    returns = in_period(store.all_records("customer_return"), "returned_on", period)
    wastage = in_period(store.all_records("shop_wastage"), "wasted_on", period)
    headline = _shelf_headline(store, period)
    previous = _shelf_headline(store, previous_period(period))
    label_section = label_cells(labels, shelf_end)
    agreement_section = agreement_cells(labels, entries)
    till_section = till_side_cells(sales, returns, wastage, labels)
    shelf_sections: dict[str, object] = {
        "labels": label_section,
        "agreement": agreement_section,
        "promotions": promotion_cells(promotions, labels, shelf_start, shelf_end),
        "transfers": transfer_cells(transfers, shelf_end),
        "transfer_routes": route_transfer_cells(transfers),
        "promotion_products": promotion_product_cells(promotions, labels),
        "till_side": till_section,
        "products": _product_cells(labels, transfers, sales),
        "cycle": {
            "active_products": label_section["active_products"],
            "compared_products": agreement_section["compared_products"],
            "matched_bp": agreement_section["matched_bp"],
            "sales_units": headline["sales_units"],
            "units_transferred": headline["units_transferred"],
            "sales_per_active_product_x100": (
                headline["sales_units"] * 100 // int(str(label_section["active_products"]))
                if int(str(label_section["active_products"]))
                else None
            ),
            "refund_bp_of_sales_value": ratio_bp_or_none(
                int(str(till_section["refund_cents"])),
                int(str(till_section["sales_value_cents"])),
            ),
            "entry_channels": count_by(store.all_records("price_entry"), "channel"),
        },
        "previous": previous_section(
            period,
            previous,
            labels_delta=headline["labels_starting"] - previous["labels_starting"],
            sales_delta=headline["sales_units"] - previous["sales_units"],
        ),
    }
    return analytics_report(period, _SHELF_BASIS, shelf_sections, gaps=dict(_SHELF_GAPS))
