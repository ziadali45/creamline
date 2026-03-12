"""Sales margin analytics: price realisation and discount leakage.

The cohort is orders ordered in the period and fulfilled; draft,
confirmed, and cancelled orders are counted apart, the confirmed
ones as pipeline value. Each live line is priced against the list
in force on the order date -- the latest non-draft price entry for
the product on the customer's channel effective on or before that
date (a retired entry with no successor is still the last list
stated). Leakage is list value minus realised revenue; a discount
agreement covering the customer, product (blank covers the range),
window, and minimum units states the expected discount, and the
signed excess beyond it is reported per line and in total.

Gross margin is None: fulfilment allocations are not persisted, a
finished lot's unit price is a selling price rather than a cost,
and recipe costing is per style and 100 litres, not per product,
so no honest cost of goods exists to subtract. The contribution
section instead sets period invoicing (invoice amounts already
net of issued credit notes, which are shown beside, never
subtracted twice) against approved period expenses.
"""

from __future__ import annotations

from collections.abc import Mapping

from creamline.declarations import Record
from creamline.domain_commercial_pricing import (
    customer_channels,
    list_prices,
    margin_cells,
    margin_totals,
    priced_rows,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    line_totals,
    period_rows,
    ratio_bp_or_none,
    sorted_codes,
    sorted_counts,
    sum_by,
)
from creamline.units import previous_period

_SALES_MARGIN_BASIS = {
    "cohort": "orders ordered in period, fulfilled; confirmed is pipeline, apart",
    "list_price": "latest non-draft price entry for product+channel effective <= ordered_on",
    "leakage": "list value minus realised revenue on priced lines; unpriced named apart",
    "agreement": "active/ended agreement covering date+product+minimum units; product-specific "
    "beats range-wide, then deepest discount; excess is signed leakage minus expected",
    "invoicing": "invoice amounts as they stand, already net of issued credits; credits beside",
    "gaps_none": "gross margin (no persisted allocation or product cost), salesperson, territory",
}


def _category(row: Mapping[str, object]) -> str:
    leakage, agreement = int(str(row["leakage_cents"])), int(str(row["agreement_bp"] or 0))
    expected = int(str(row["expected_discount_cents"] or 0))
    if leakage < 0:
        return "above_list"
    if not agreement:
        return "no_agreement_discounted" if leakage else "at_list"
    return "beyond_agreement" if leakage > expected else "within_agreement"


def _order_rows(
    store: Store,
    period: str,
    channels: dict[str, str],
    prices: list[Record],
    agreements: list[Record],
) -> tuple[list[Record], list[dict[str, object]]]:
    orders = period_rows(store, "sales_order", "ordered_on", period)
    fulfilled = [row for row in orders if row["status"] == "fulfilled"]
    order_parents = {
        str(row["code"]): (str(row["customer"]), str(row["ordered_on"]), str(row["status"]))
        for row in fulfilled
    }
    cohort_lines = [
        row
        for row in store.all_records("order_line")
        if str(row["order"]) in order_parents and row["status"] != "cancelled"
    ]
    return orders, priced_rows(cohort_lines, order_parents, channels, prices, agreements)


def sales_margin_report(store: Store, period: str) -> dict[str, object]:
    """Realised margin against list, agreement leakage, and contribution."""
    channels, prices = customer_channels(store), list_prices(store)
    live_agreements = [
        row
        for row in store.all_records("discount_agreement")
        if row["status"] in ("active", "ended")
    ]
    orders, rows = _order_rows(store, period, channels, prices, live_agreements)
    _, prior_rows = _order_rows(store, previous_period(period), channels, prices, live_agreements)
    totals, prior = margin_totals(rows), margin_totals(prior_rows)
    all_lines = [row for row in store.all_records("order_line") if row["status"] != "cancelled"]
    order_totals = line_totals(all_lines, "order")
    by_status = grouped_by(orders, "status")
    pipeline = sum(order_totals.get(str(row["code"]), 0) for row in by_status.get("confirmed", []))
    list_priced = [row for row in rows if row["list_cents"] is not None]
    categories = count_by(list_priced, _category)
    worst = sorted(list_priced, key=lambda row: -int(str(row["leakage_cents"])))[:5]
    invoices = period_rows(store, "invoice", "issued_on", period, exclude_statuses=("void",))
    linked = [row for row in invoices if row["order"]]
    invoice_variances = [
        int(str(row["amount_cents"] or 0)) - order_totals.get(str(row["order"]), 0)
        for row in linked
    ]
    invoiced_orders = {
        str(row["order"])
        for row in store.all_records("invoice")
        if row["order"] and row["status"] != "void"
    }
    credits = period_rows(store, "credit_note", "issued_on", period, only_statuses=("issued",))
    expenses = period_rows(store, "expense", "incurred_on", period)
    approved = [row for row in expenses if row["status"] == "approved"]
    invoiced = sum(int(str(row["amount_cents"] or 0)) for row in invoices)
    expense_cents = sum(int(str(row["amount_cents"] or 0)) for row in approved)
    realisation, prior_realisation = totals["realisation_bp"], prior["realisation_bp"]
    sales_margin_sections: dict[str, object] = {
        "orders": len(by_status.get("fulfilled", [])),
        "orders_by_status": sorted_counts(orders, "status"),
        "pipeline_cents": pipeline,
        "cancelled_cents": sum(
            order_totals.get(str(row["code"]), 0) for row in by_status.get("cancelled", [])
        ),
        "unpriced_lines": sorted_codes(rows, lambda row: row["list_cents"] is None),
        "zero_price_lines": sorted_codes(rows, lambda row: not row["unit_price_cents"]),
        "line_categories": {
            name: categories.get(name, 0)
            for name in (
                "within_agreement",
                "beyond_agreement",
                "no_agreement_discounted",
                "above_list",
                "at_list",
            )
        },
        "discount_bp_distribution": distribution(
            int(str(row["discount_bp"])) for row in list_priced if row["discount_bp"] is not None
        ),
        "worst_leakage_lines": [
            {
                field: row[field]
                for field in (
                    "code",
                    "parent",
                    "product_name",
                    "leakage_cents",
                    "discount_bp",
                    "excess_leakage_cents",
                )
            }
            for row in worst
            if int(str(row["leakage_cents"])) > 0
        ],
        "by_product": margin_cells(rows, "product_name", "product_name"),
        "by_channel": margin_cells(rows, "channel", "channel"),
        "by_customer": margin_cells(rows, "customer", "customer"),
        "previous_period": previous_period(period),
        "previous_revenue_cents": prior["revenue_cents"],
        "revenue_delta_cents": int(str(totals["revenue_cents"])) - int(str(prior["revenue_cents"])),
        "previous_realisation_bp": prior_realisation,
        "realisation_delta_bp": (
            int(str(realisation)) - int(str(prior_realisation))
            if realisation is not None and prior_realisation is not None
            else None
        ),
        "invoices_issued": len(invoices),
        "invoiced_cents": invoiced,
        "invoice_variance_cents": sum(invoice_variances),
        "invoices_exact": sum(1 for value in invoice_variances if value == 0),
        "invoices_over_order": sum(1 for value in invoice_variances if value > 0),
        "invoices_under_order": sum(1 for value in invoice_variances if value < 0),
        "unlinked_invoices": sorted_codes(invoices, lambda row: not row["order"]),
        "unlinked_invoice_cents": sum(
            int(str(row["amount_cents"] or 0)) for row in invoices if not row["order"]
        ),
        "fulfilled_without_invoice": sorted(
            str(row["code"])
            for row in by_status.get("fulfilled", [])
            if str(row["code"]) not in invoiced_orders
        ),
        "credits_issued": len(credits),
        "credits_cents": sum(int(str(row["amount_cents"] or 0)) for row in credits),
        "credits_by_reason_cents": dict(sorted(sum_by(credits, "reason", "amount_cents").items())),
        "approved_expenses_cents": expense_cents,
        "expenses_by_category_cents": dict(
            sorted(sum_by(approved, "category", "amount_cents").items())
        ),
        "unapproved_expenses_cents": sum(
            int(str(row["amount_cents"] or 0)) for row in expenses if row["status"] == "recorded"
        ),
        "contribution_cents": invoiced - expense_cents,
        "contribution_bp": ratio_bp_or_none(invoiced - expense_cents, invoiced),
        "gross_margin_cents": None,
    }
    return analytics_report(period, _SALES_MARGIN_BASIS, totals, sales_margin_sections)
