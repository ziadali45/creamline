"""Commercial flow: quotations, prices, discounts, terms, targets.

Commercial reports state discount registers, price changes,
target attainment, and credit exposure as separate
registers. This report states the commercial cycle as it
moved in a period: quotations quoted and accepted, prices
effective, discounts starting, terms effective, and targets
set for the period, each dated by its own recorded date.
No quotation decision date is recorded: decision lag is
``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_commercial_flow_sections import (
    price_discount_cells,
    quotation_cells,
    terms_target_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import period_bounds, previous_period

_COMMERCIAL_FLOW_BASIS = {
    "quotations": "quoted in the period; value over quoted "
    "lines, acceptance over decided quotations",
    "prices_discounts": "prices effective and discounts starting in the period",
    "terms_targets": "terms effective in the period and targets whose period matches",
    "previous": "the same quoted and priced derivations over the previous period",
}

_COMMERCIAL_FLOW_GAPS = {
    "quotation_decided_on": None,
    "discount_redemption_cents": None,
    "price_change_approved_on": None,
}


def _commercial_headline(
    quotations: list[Record], prices: list[Record], period: str
) -> dict[str, int]:
    """Quoted and priced totals for one period."""
    return {
        "quotations": len(in_period(quotations, "quoted_on", period)),
        "prices_effective": len(in_period(prices, "effective_from", period)),
    }


def commercial_flow_report(store: Store, period: str) -> dict[str, object]:
    """Quotation, price, discount, terms, and target flow."""
    _commercial_flow_start, commercial_flow_end = period_bounds(period)
    quotations = store.all_records("quotation")
    lines = store.all_records("quotation_line")
    prices = store.all_records("price_entry")
    discounts = store.all_records("discount_agreement")
    terms = store.all_records("customer_terms")
    targets = [row for row in store.all_records("sales_target") if row["period"] == period]
    period_quotations = in_period(quotations, "quoted_on", period)
    quotation_codes = {str(row["code"]) for row in period_quotations}
    quotation_section = quotation_cells(
        period_quotations,
        [row for row in lines if str(row["quotation"]) in quotation_codes],
        commercial_flow_end,
    )
    price_section = price_discount_cells(
        in_period(prices, "effective_from", period),
        in_period(discounts, "starts_on", period),
        commercial_flow_end,
    )
    headline = _commercial_headline(quotations, prices, period)
    previous = _commercial_headline(quotations, prices, previous_period(period))
    commercial_sections: dict[str, object] = {
        "quotations": quotation_section,
        "prices_discounts": price_section,
        "terms_targets": terms_target_cells(in_period(terms, "effective_from", period), targets),
        "cycle": {
            "quoted_value_cents": quotation_section["value_cents"],
            "accepted_value_cents": quotation_section["accepted_value_cents"],
            "prices_effective": price_section["prices"],
            "discounts_starting": price_section["discounts"],
        },
        "previous": previous_section(
            period, previous, quotations_delta=headline["quotations"] - previous["quotations"]
        ),
    }
    return analytics_report(
        period,
        _COMMERCIAL_FLOW_BASIS,
        commercial_sections,
        gaps=dict(_COMMERCIAL_FLOW_GAPS),
    )
