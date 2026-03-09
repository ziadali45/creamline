"""Quotation economics: funnel, win rate, and quoted discount depth.

The cohort is quotations quoted in the period, whatever their
status now stands; withdrawn lines are counted apart from the live
lines every value is summed over. Quoted prices are judged against
the same list in force on the quoted date as order lines, so the
discount depth of accepted quotes can be set beside declined and
expired ones. Decided means accepted, declined, or expired; a sent
quote past its validity at period end is named as awaiting a
decision nobody recorded.

Conversion itself is None: converting creates an order with no
back-reference to the quotation (only a notes string, which this
report does not parse). What is stated instead is candidate
orders -- same customer, ordered on or after the quote, with an
identical live-line multiset -- which is evidence, not proof, and
accepted quotes with no candidate are named.
"""

from __future__ import annotations

from datetime import date, timedelta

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
    distribution,
    grouped_by,
    line_totals,
    line_value_cents,
    period_rows,
    ratio_bp_or_none,
    share_of,
    sorted_codes,
    sorted_counts,
)
from creamline.units import period_bounds

_QUOTATION_BASIS = {
    "cohort": "quotations quoted in period, status as it stands; withdrawn lines apart",
    "list_price": "latest non-draft price entry for product+channel effective <= quoted_on",
    "decided": "accepted, declined, or expired; draft and sent are undecided",
    "candidate_order": "same customer, ordered >= quoted_on, identical live-line multiset; "
    "evidence of conversion, not proof -- no back-reference is stored",
    "gaps_none": "converted order, decision date, loss reason, salesperson",
}

_DECIDED = ("accepted", "declined", "expired")


def _signature(lines: list[Record]) -> tuple[tuple[str, int, int], ...]:
    return tuple(
        sorted(
            (
                str(row["product_name"]),
                int(str(row["units"] or 0)),
                int(str(row["unit_price_cents"] or 0)),
            )
            for row in lines
        )
    )


def _funnel(
    quotes: list[Record], totals: dict[str, int], live: dict[str, list[Record]]
) -> list[dict[str, object]]:
    grouped = grouped_by(quotes, "status")
    total_value = sum(totals.get(str(row["code"]), 0) for row in quotes)

    def funnel_cell(status: str) -> dict[str, object]:
        group = grouped[status]
        values = [totals.get(str(row["code"]), 0) for row in group]
        return {
            "status": status,
            "quotations": len(group),
            "value_cents": sum(values),
            "share_of_value_bp": ratio_bp_or_none(sum(values), total_value),
            "mean_value_cents": sum(values) // len(values),
            "median_value_cents": distribution(values)["median"],
            "lines": sum(len(live.get(str(row["code"]), [])) for row in group),
            "units": sum(
                int(str(line["units"] or 0))
                for row in group
                for line in live.get(str(row["code"]), [])
            ),
        }

    cells = [funnel_cell(status) for status in sorted(grouped)]
    return sorted(cells, key=lambda cell: -int(str(cell["value_cents"])))


def _customer_rows(quotes: list[Record], totals: dict[str, int]) -> list[dict[str, object]]:
    def customer_row(customer: str, group: list[Record]) -> dict[str, object]:
        decided = [row for row in group if row["status"] in _DECIDED]
        accepted = [row for row in group if row["status"] == "accepted"]
        return {
            "customer": customer,
            "quotations": len(group),
            "value_cents": sum(totals.get(str(row["code"]), 0) for row in group),
            "accepted": len(accepted),
            "decided": len(decided),
            "win_bp": share_of(accepted, decided),
            "accepted_value_cents": sum(totals.get(str(row["code"]), 0) for row in accepted),
        }

    grouped = grouped_by(quotes, "customer")
    rows = [customer_row(customer, grouped[customer]) for customer in sorted(grouped)]
    return sorted(rows, key=lambda row: -int(str(row["value_cents"])))


def quotation_economics_report(store: Store, period: str) -> dict[str, object]:
    """Funnel and win rate with quoted discount depth against list."""
    _, period_end = period_bounds(period)
    quotes = period_rows(store, "quotation", "quoted_on", period)
    channels, prices = customer_channels(store), list_prices(store)
    quote_codes = {str(row["code"]) for row in quotes}
    all_lines = [
        row for row in store.all_records("quotation_line") if str(row["quotation"]) in quote_codes
    ]
    live_lines = [row for row in all_lines if row["status"] == "quoted"]
    withdrawn = [row for row in all_lines if row["status"] != "quoted"]
    live = grouped_by(live_lines, "quotation")
    totals = line_totals(live_lines, "quotation")
    quote_parents = {
        str(row["code"]): (str(row["customer"]), str(row["quoted_on"]), str(row["status"]))
        for row in quotes
    }
    rows = priced_rows(live_lines, quote_parents, channels, prices, None)
    decided = [row for row in quotes if row["status"] in _DECIDED]
    accepted = [row for row in quotes if row["status"] == "accepted"]
    sent = [row for row in quotes if row["status"] == "sent"]

    def value(group: list[Record]) -> int:
        return sum(totals.get(str(row["code"]), 0) for row in group)

    validity = [
        (
            date.fromisoformat(str(row["valid_until"])) - date.fromisoformat(str(row["quoted_on"]))
        ).days
        for row in quotes
    ]
    accepted_products = {str(row["product_name"]) for row in rows if row["status"] == "accepted"}
    quoted_products = {str(row["product_name"]) for row in rows}
    customers = _customer_rows(quotes, totals)
    # Candidate conversion orders: identical line multiset, same customer.
    order_lines = grouped_by(
        [row for row in store.all_records("order_line") if row["status"] != "cancelled"], "order"
    )
    candidates: dict[tuple[str, tuple[tuple[str, int, int], ...]], list[Record]] = {}
    for order in store.all_records("sales_order"):
        if order["status"] == "cancelled":
            continue
        key = (str(order["customer"]), _signature(order_lines.get(str(order["code"]), [])))
        candidates.setdefault(key, []).append(order)
    candidate_rows = []
    for quote in accepted:
        key = (str(quote["customer"]), _signature(live.get(str(quote["code"]), [])))
        matches = [
            str(order["code"])
            for order in candidates.get(key, [])
            if str(order["ordered_on"]) >= str(quote["quoted_on"])
        ]
        candidate_rows.append({"quotation": quote["code"], "candidate_orders": sorted(matches)})
    quotation_sections: dict[str, object] = {
        "quotations": len(quotes),
        "quotations_by_status": sorted_counts(quotes, "status"),
        "quoted_value_cents": value(quotes),
        "withdrawn_lines": len(withdrawn),
        "withdrawn_value_cents": sum(line_value_cents(row) for row in withdrawn),
        "funnel": _funnel(quotes, totals, live),
        "decided": len(decided),
        "accepted": len(accepted),
        "win_bp": share_of(accepted, decided),
        "win_value_bp": ratio_bp_or_none(value(accepted), value(decided)),
        "decided_value_cents": value(decided),
        "accepted_value_cents": value(accepted),
        "sent_value_cents": value(sent),
        "sent_past_validity": sorted(
            str(row["code"]) for row in sent if str(row["valid_until"]) < period_end.isoformat()
        ),
        "sent_expiring_within_7d": sorted(
            str(row["code"])
            for row in sent
            if period_end.isoformat()
            <= str(row["valid_until"])
            <= (period_end + timedelta(days=7)).isoformat()
        ),
        "validity_days": distribution(validity),
        "lines_per_quotation": distribution(len(live.get(str(row["code"]), [])) for row in quotes),
        "quotation_value_cents": distribution(totals.get(str(row["code"]), 0) for row in quotes),
        "quotations_without_lines": sorted(
            str(row["code"]) for row in quotes if not live.get(str(row["code"]))
        ),
        "unpriced_lines": sorted_codes(rows, lambda row: row["list_cents"] is None),
        "by_status": margin_cells(rows, "status", "status"),
        "by_product": margin_cells(rows, "product_name", "product_name"),
        "by_channel": margin_cells(rows, "channel", "channel"),
        "by_customer": customers,
        "repeat_customers": [row for row in customers if int(str(row["quotations"])) >= 2],
        "customers_never_accepted": sorted(
            str(row["customer"]) for row in customers if not row["accepted"]
        ),
        "products_never_accepted": sorted(quoted_products - accepted_products),
        "product_line_counts": sorted_counts(rows, "product_name"),
        "candidate_orders": candidate_rows,
        "accepted_without_candidate": sorted(
            str(row["quotation"]) for row in candidate_rows if not row["candidate_orders"]
        ),
        "converted_orders": None,
    }
    return analytics_report(period, _QUOTATION_BASIS, margin_totals(rows), quotation_sections)
