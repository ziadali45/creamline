"""Shared priced-line core: list prices, agreements, realisation cells.

Order and quotation lines share one shape (product, units, unit
price) and one list to be judged against: the latest non-draft
price entry for the product on the customer's channel effective on
or before the cohort date -- a retired entry with no successor is
still the last list stated. Leakage is list value minus realised
revenue. A discount agreement covering customer, product (blank
covers the range), window, and minimum units states the expected
discount; ``agreements=None`` leaves a line unjudged (quotations),
a list, even empty, judges it (orders), with signed excess.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import line_value_cents, ratio_bp_or_none
from creamline.units import apply_bp

# parent code -> (customer, cohort date, parent status)
ParentInfo = dict[str, tuple[str, str, str]]


def customer_channels(store: Store) -> dict[str, str]:
    """Each customer's sales channel, for list-price lookup by line."""
    return {str(c["code"]): str(c["channel"]) for c in store.all_records("customer")}


def list_prices(store: Store) -> list[Record]:
    """Every stated list price: active and retired entries, never drafts."""
    return [row for row in store.all_records("price_entry") if row["status"] != "draft"]


def list_price_at(prices: list[Record], product: str, channel: str, on: str) -> int | None:
    """List price in force for a product/channel on a date, if stated."""
    eligible = [
        row
        for row in prices
        if row["product_name"] == product
        and row["channel"] == channel
        and str(row["effective_from"]) <= on
    ]
    if not eligible:
        return None
    latest = max(eligible, key=lambda row: (str(row["effective_from"]), str(row["code"])))
    return int(str(latest["price_cents"] or 0))


def _agreement_bp(
    agreements: list[Record], customer: str, product: str, units: int, on: str
) -> int:
    covering_agreements = [
        row
        for row in agreements
        if row["customer"] == customer
        and str(row["starts_on"]) <= on <= str(row["ends_on"])
        and units >= int(str(row["minimum_units"] or 1))
        and row["product_name"] in (None, "", product)
    ]
    if not covering_agreements:
        return 0
    chosen = max(
        covering_agreements,
        key=lambda row: (bool(row["product_name"]), int(str(row["discount_bp"] or 0))),
    )
    return int(str(chosen["discount_bp"] or 0))


def priced_rows(
    lines: list[Record],
    parents: ParentInfo,
    channels: dict[str, str],
    prices: list[Record],
    agreements: list[Record] | None,
) -> list[dict[str, object]]:
    """Live priced lines enriched with list, leakage, and agreement figures.

    ``agreements=None`` leaves expected/excess unjudged (quotations);
    a list, even empty, judges every line against it (orders).
    """
    rows: list[dict[str, object]] = []
    for line in lines:
        parent = str(line["order"]) if "order" in line else str(line["quotation"])
        customer, on, status = parents[parent]
        product, units = str(line["product_name"]), int(str(line["units"] or 0))
        unit_price = int(str(line["unit_price_cents"] or 0))
        channel = channels.get(customer, "unknown")
        list_unit = list_price_at(prices, product, channel, on)
        revenue = line_value_cents(line)
        list_cents = units * list_unit if list_unit is not None else None
        leakage = list_cents - revenue if list_cents is not None else None
        judged = agreements is not None and list_cents is not None
        agreement_bp = (
            _agreement_bp(agreements, customer, product, units, on)
            if agreements is not None
            else None
        )
        expected = apply_bp(list_cents or 0, agreement_bp or 0) if judged else None
        rows.append(
            {
                "code": line["code"],
                "parent": parent,
                "customer": customer,
                "channel": channel,
                "status": status,
                "product_name": product,
                "units": units,
                "unit_price_cents": unit_price,
                "revenue_cents": revenue,
                "list_unit_cents": list_unit,
                "list_cents": list_cents,
                "leakage_cents": leakage,
                "discount_bp": ratio_bp_or_none(leakage or 0, list_cents or 0)
                if list_cents
                else None,
                "agreement_bp": agreement_bp,
                "expected_discount_cents": expected,
                "excess_leakage_cents": (leakage or 0) - (expected or 0) if judged else None,
            }
        )
    return rows


def row_sum(rows: list[dict[str, object]], field: str) -> int:
    return sum(int(str(row[field])) for row in rows if row[field] is not None)


def margin_totals(rows: list[dict[str, object]]) -> dict[str, object]:
    """Headline realisation figures over enriched priced rows."""
    priced = [row for row in rows if row["list_cents"] is not None]
    revenue, priced_revenue = row_sum(rows, "revenue_cents"), row_sum(priced, "revenue_cents")
    list_cents, leakage = row_sum(priced, "list_cents"), row_sum(priced, "leakage_cents")
    judged = [row for row in rows if row["excess_leakage_cents"] is not None]
    units = row_sum(rows, "units")
    expected = row_sum(judged, "expected_discount_cents") if judged else None
    excess = row_sum(judged, "excess_leakage_cents") if judged else None
    return {
        "lines": len(rows),
        "units": units,
        "revenue_cents": revenue,
        "priced_lines": len(priced),
        "priced_units": row_sum(priced, "units"),
        "priced_revenue_cents": priced_revenue,
        "list_cents": list_cents,
        "leakage_cents": leakage,
        "realisation_bp": ratio_bp_or_none(priced_revenue, list_cents),
        "discount_bp": ratio_bp_or_none(leakage, list_cents),
        "priced_revenue_share_bp": ratio_bp_or_none(priced_revenue, revenue),
        "expected_discount_cents": expected,
        "excess_leakage_cents": excess,
        "avg_unit_price_cents": revenue // units if units else None,
    }


def margin_cells(rows: list[dict[str, object]], field: str, label: str) -> list[dict[str, object]]:
    """Realisation cells grouped by one enriched-row field, revenue-ranked."""
    total_revenue = row_sum(rows, "revenue_cents")
    grouped: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        grouped.setdefault(str(row[field]), []).append(row)
    commercial_cells = [
        {
            label: key,
            **margin_totals(group),
            "share_of_revenue_bp": ratio_bp_or_none(row_sum(group, "revenue_cents"), total_revenue),
        }
        for key, group in grouped.items()
    ]
    return sorted(
        commercial_cells, key=lambda cell: (-int(str(cell["revenue_cents"])), str(cell[label]))
    )
