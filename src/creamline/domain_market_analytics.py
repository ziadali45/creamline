"""Market stall sale analytics for one period.

The market summary states all-time recorded sales by stall and
payment method; this is the period computation behind it. Sales
sold in the period are the cohort, void beside. Pitch fees are
charged per market-day occurrence inside the period whether the
stall traded or not, so fee cover reads revenue against the
pitch cost the calendar imposed; a stall with no fee has no
cover denominator and states ``None``. A sale whose weekday is
not its stall's market day is named, not re-dated: the stall
register says which day the pitch is held, so an off-day line
is either a recording slip or trade away from the pitch. Gaps
``None``: product cost (so margin), footfall, weather, and
unsold stock brought home are unrecorded.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    codes_where,
    distinct_of,
    distribution,
    grouped_by,
    in_period,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sorted_counts,
    top_of,
    total_of,
)
from creamline.units import (
    WEEKDAYS,
    date_of,
    delta_bp,
    int_field,
    per_of,
    period_bounds,
    previous_period,
)

_MARKET_BASIS = {
    "sales": "sold in period, recorded; void counted beside, never in revenue",
    "pitch_fees": "fee per market-day occurrence in period, traded or not",
    "fee_cover_bp": "period revenue over period pitch fees; no fee is None",
    "off_day": "sold weekday differs from the stall's market day, named as recorded",
    "gaps": "product cost/margin, footfall, weather, unsold stock None",
}
_MARKET_GAPS = dict.fromkeys(("product_cost_cents", "margin_cents", "footfall",
                       "weather", "unsold_units_returned"))  # fmt: skip


def _revenue(rows: list[Record]) -> int:
    return sum(int_field(r, "units") * int_field(r, "unit_price_cents") for r in rows)


def _weekday(row: Record) -> str:
    day = date_of(row["sold_on"])
    return WEEKDAYS[day.weekday()] if day else ""


def _market_days(market_start: date, market_end: date, weekday: str) -> int:
    first = market_start + timedelta(days=(WEEKDAYS.index(weekday) - market_start.weekday()) % 7)
    return 0 if first > market_end else 1 + (market_end - first).days // 7


def _line_cell(group: list[Record], revenue: int) -> dict[str, object]:
    held = _revenue(group)
    return {
        "lines": len(group), "units": total_of(group, "units"), "revenue_cents": held,
        "share_bp": ratio_bp_or_none(held, revenue),
    }  # fmt: skip


def _product_cell(group: list[Record], revenue: int) -> dict[str, object]:
    prices = [int_field(row, "unit_price_cents") for row in group]
    return {
        **_line_cell(group, revenue),
        "min_unit_price_cents": min(prices),
        "max_unit_price_cents": max(prices),
    }


def _stall_cell(
    group: list[Record], stall: Record, market_start: date, market_end: date, revenue: int
) -> dict[str, object]:
    held = _revenue(group)
    days = _market_days(market_start, market_end, str(stall["market_day"]))
    fees = days * int_field(stall, "pitch_fee_cents")
    on_day = {str(row["sold_on"]) for row in group if _weekday(row) == str(stall["market_day"])}
    return {
        **_line_cell(group, revenue),
        "market_day": str(stall["market_day"]), "market_days": days,
        "active_days": distinct_of(group, "sold_on"),
        "on_day_active_days": len(on_day),
        "traded_bp": ratio_bp_or_none(len(on_day), days),
        "pitch_fees_cents": fees,
        "fee_cover_bp": ratio_bp_or_none(held, fees),
        "revenue_per_market_day_cents": per_of(held, days),
        "units_per_market_day": per_of(total_of(group, "units"), days),
        "off_day_lines": codes_where(group, lambda r: _weekday(r) != str(stall["market_day"])),
    }  # fmt: skip


def market_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Period stall sales: fee cover, product/payment mix, off-day lines."""
    market_start, market_end = period_bounds(period)
    dated = period_rows(store, "market_sale", "sold_on", period)
    sales = [row for row in dated if row["status"] != "void"]
    stalls = records_by_code(store, "market_stall")
    revenue, units = _revenue(sales), total_of(sales, "units")
    by_stall = grouped_by(sales, "stall")
    by_product = grouped_by(sales, "product_name")
    product_revenue = {name: _revenue(group) for name, group in by_product.items()}
    stall_revenue = {code: _revenue(group) for code, group in by_stall.items()}
    sale_days = sorted({str(row["sold_on"]) for row in sales})
    gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days
            for a, b in pairwise(sale_days)]  # fmt: skip
    by_weekday = grouped_by(sales, _weekday)
    weekend = _revenue(by_weekday.get("saturday", []) + by_weekday.get("sunday", []))
    by_day = grouped_by(sales, "sold_on")
    day_revenue = {day: _revenue(group) for day, group in by_day.items()}
    best_day = max(day_revenue.items(), key=lambda item: (item[1], item[0]), default=None)
    largest = max(
        sales,
        key=lambda r: (int_field(r, "units") * int_field(r, "unit_price_cents"), str(r["code"])),
        default=None,
    )
    previous = [
        row
        for row in in_period(store.all_records("market_sale"), "sold_on", previous_period(period))
        if row["status"] != "void"
    ]
    previous_revenue = _revenue(previous)
    fees_total = sum(
        _market_days(market_start, market_end, str(stall["market_day"]))
        * int_field(stall, "pitch_fee_cents")
        for stall in stalls.values()
    )
    market_figures: dict[str, object] = {
        "lines": len(sales),
        "void_lines": len(dated) - len(sales),
        "units": units,
        "revenue_cents": revenue,
        "average_unit_price_cents": per_of(revenue, units),
        "line_value_cents": distribution(
            int_field(r, "units") * int_field(r, "unit_price_cents") for r in sales
        ),
        "units_per_line": distribution(int_field(r, "units") for r in sales),
        "unit_price_cents": distribution(int_field(r, "unit_price_cents") for r in sales),
        "zero_price_lines": codes_where(sales, lambda r: not int_field(r, "unit_price_cents")),
        "by_payment_method": sorted_counts(sales, "payment_method"),
        "payment_cells": cells_of(
            grouped_by(sales, "payment_method"), lambda g: _line_cell(g, revenue)
        ),
        "cash_share_bp": ratio_bp_or_none(
            _revenue([r for r in sales if r["payment_method"] == "cash"]), revenue
        ),
        "products": len(by_product),
        "product_cells": cells_of(by_product, lambda g: _product_cell(g, revenue)),
        "top_product": top_of(product_revenue, revenue, "revenue_cents"),
        "repeat_products": sorted(n for n, g in by_product.items() if len(g) >= 2),
        "stalls": len(stalls),
        "stall_cells": cells_of(
            by_stall,
            lambda g: _stall_cell(g, stalls[str(g[0]["stall"])], market_start, market_end, revenue),
        ),
        "top_stall": top_of(stall_revenue, revenue, "revenue_cents"),
        "stalls_without_sales": sorted(set(stalls) - set(by_stall)),
        "idle_stall_fees_cents": sum(
            _market_days(market_start, market_end, str(stalls[code]["market_day"]))
            * int_field(stalls[code], "pitch_fee_cents")
            for code in set(stalls) - set(by_stall)
        ),
        "pitch_fees_cents": fees_total,
        "fee_cover_bp": ratio_bp_or_none(revenue, fees_total),
        "active_sale_days": len(sale_days),
        "sale_day_gaps": distribution(gaps),
        "lines_per_sale_day": distribution(len(group) for group in by_day.values()),
        "revenue_per_sale_day_cents": distribution(day_revenue.values()),
        "best_sale_day": (
            {"date": best_day[0], "revenue_cents": best_day[1], "lines": len(by_day[best_day[0]])}
            if best_day
            else None
        ),
        "largest_line": (
            {
                "code": str(largest["code"]),
                "revenue_cents": int_field(largest, "units")
                * int_field(largest, "unit_price_cents"),
                "share_bp": ratio_bp_or_none(
                    int_field(largest, "units") * int_field(largest, "unit_price_cents"), revenue
                ),
            }
            if largest
            else None
        ),
        "single_line_products": sorted(n for n, g in by_product.items() if len(g) == 1),
        "weekday_revenue_cents": {day: _revenue(by_weekday.get(day, [])) for day in WEEKDAYS},
        "weekend_revenue_share_bp": ratio_bp_or_none(weekend, revenue),
        "previous_lines": len(previous),
        "previous_revenue_cents": previous_revenue,
        "revenue_delta_bp": delta_bp(revenue, previous_revenue),
        "revenue_change_cents": revenue - previous_revenue,
        "units_change": units - total_of(previous, "units"),
    }
    return analytics_report(period, _MARKET_BASIS, sales=market_figures, gaps=_MARKET_GAPS)
