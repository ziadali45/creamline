"""Shrink analytics: wastage, stock counts, tills, refunds.

Declared fields only. ``shop_wastage`` carries product_name,
wasted_on, units, unit_cost_cents and reason — no category and no
grams, so wastage splits by product and reason in units and cents
and a weight-based shrink rate is stated ``None``, never invented
from pack sizes in product names. There is no shop sale entity:
the sales denominator is till ``expected_cents`` over recorded or
approved reconciliations in the period, named as a proxy wherever
a rate uses it. ``stock_count`` (counted_on, location, item,
expected_units, counted_units, unit_cost_cents) is the procurement
count register reused here; variance is counted minus expected.
Till rows carry no operator field, so repeat-variance operators
group by ``created_by``, the actor who counted. Promotions carry
discount_bp and a window but no redemption or sales linkage, so
markdown exposure is promo-days and depth, and discount share of
sales is ``None``. The combined known-shrink figure adds wastage
value, count shortages and till shortages; the three can overlap
(the same missing cheese counted twice), so components always
stand beside the total.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from creamline.declarations import Record
from creamline.domain_retail_depth import (
    TILL_TOLERANCE_CENTS,
    counted_cents,
    till_variance_cents,
)
from creamline.domain_retail_ops import wastage_value_cents
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ranked_by,
    ratio_bp_or_none,
)
from creamline.units import date_of, period_bounds


def _num(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _share_rows(
    rows: list[Record], key: str, value: Callable[[Record], int]
) -> list[dict[str, object]]:
    """Ranked group totals with each group's share of the whole."""
    total = sum(value(row) for row in rows)
    grouped = grouped_by(rows, key)

    def share_row(name: str, group: list[Record]) -> dict[str, object]:
        cents = sum(value(r) for r in group)
        return {
            key: name,
            "lines": len(group),
            "units": sum(_num(r, "units") for r in group),
            "cents": cents,
            "share_bp": ratio_bp_or_none(cents, total),
        }

    ranked = [share_row(name, group) for name, group in grouped.items()]
    return ranked_by(ranked, "cents")


def _wastage_section(rows: list[Record], expected: int, counted: int) -> dict[str, object]:
    cents = sum(wastage_value_cents(row) for row in rows)
    by_product = _share_rows(rows, "product_name", wastage_value_cents)
    return {
        "lines": len(rows),
        "units": sum(_num(r, "units") for r in rows),
        "wastage_cents": cents,
        "shrink_bp_of_expected_takings": ratio_bp_or_none(cents, expected),
        "shrink_bp_of_counted_takings": ratio_bp_or_none(cents, counted),
        "shrink_bp_by_weight": None,
        "by_reason": _share_rows(rows, "reason", wastage_value_cents),
        "by_product": by_product,
        "repeat_products": [
            row["product_name"] for row in by_product if int(str(row["lines"])) >= 2
        ],
        "mean_line_cents": cents // len(rows) if rows else None,
        "largest_line_cents": max((wastage_value_cents(r) for r in rows), default=None),
    }


def _count_variance_cents(row: Record) -> int:
    return (_num(row, "counted_units") - _num(row, "expected_units")) * _num(row, "unit_cost_cents")


def _stock_section(rows: list[Record]) -> dict[str, object]:
    def location_row(name: str, group: list[Record]) -> dict[str, object]:
        shortage = -sum(min(_count_variance_cents(r), 0) for r in group)
        surplus = sum(max(_count_variance_cents(r), 0) for r in group)
        return {
            "location": name,
            "counts": len(group),
            "expected_units": sum(_num(r, "expected_units") for r in group),
            "counted_units": sum(_num(r, "counted_units") for r in group),
            "variance_units": sum(
                _num(r, "counted_units") - _num(r, "expected_units") for r in group
            ),
            "variance_cents": surplus - shortage,
            "shortage_cents": shortage,
            "surplus_cents": surplus,
            "abs_variance_cents": shortage + surplus,
            "exact_counts": sum(
                1 for r in group if _num(r, "counted_units") == _num(r, "expected_units")
            ),
        }

    by_location = ranked_by(
        [location_row(name, group) for name, group in grouped_by(rows, "location").items()],
        "abs_variance_cents",
    )
    expected_units = sum(_num(r, "expected_units") for r in rows)
    counted_units = sum(_num(r, "counted_units") for r in rows)
    variance_units = counted_units - expected_units
    expected_value = sum(_num(r, "expected_units") * _num(r, "unit_cost_cents") for r in rows)
    shortage = -sum(min(_count_variance_cents(r), 0) for r in rows)
    exact = sum(1 for r in rows if _num(r, "counted_units") == _num(r, "expected_units"))
    worst = sorted(rows, key=lambda r: _count_variance_cents(r))[:5]
    return {
        "counts": len(rows),
        "expected_units": expected_units,
        "counted_units": counted_units,
        "variance_units": variance_units,
        "variance_cents": sum(_count_variance_cents(r) for r in rows),
        "shortage_cents": shortage,
        "surplus_cents": sum(max(_count_variance_cents(r), 0) for r in rows),
        "variance_bp_of_expected_units": ratio_bp_or_none(abs(variance_units), expected_units),
        "shortage_bp_of_expected_value": ratio_bp_or_none(shortage, expected_value),
        "exact_count_share_bp": ratio_bp_or_none(exact, len(rows)),
        "by_location": by_location,
        "worst_counts": [
            {
                "code": r["code"],
                "location": r["location"],
                "item": r["item"],
                "variance_units": _num(r, "counted_units") - _num(r, "expected_units"),
                "variance_cents": _count_variance_cents(r),
            }
            for r in worst
        ],
    }


def _till_groups(rows: list[Record], key: str) -> list[dict[str, object]]:
    def group_row(name: str, group: list[Record]) -> dict[str, object]:
        variances = [till_variance_cents(r) for r in group]
        abs_total = sum(abs(v) for v in variances)
        return {
            key: name,
            "days": len(group),
            "expected_cents": sum(_num(r, "expected_cents") for r in group),
            "net_variance_cents": sum(variances),
            "abs_variance_cents": abs_total,
            "mean_abs_variance_cents": abs_total // len(group),
            "breach_days": sum(1 for v in variances if abs(v) > TILL_TOLERANCE_CENTS),
            "shortage_days": sum(1 for v in variances if v < 0),
        }

    return ranked_by(
        [group_row(name, group) for name, group in grouped_by(rows, key).items()],
        "abs_variance_cents",
    )


def _till_section(rows: list[Record]) -> dict[str, object]:
    variances = [till_variance_cents(row) for row in rows]
    expected = sum(_num(r, "expected_cents") for r in rows)
    abs_total = sum(abs(v) for v in variances)
    by_till = _till_groups(rows, "till")
    by_operator = _till_groups(rows, "created_by")
    return {
        "reconciliations": len(rows),
        "expected_cents": expected,
        "counted_cents": sum(counted_cents(r) for r in rows),
        "net_variance_cents": sum(variances),
        "abs_variance_cents": abs_total,
        "shortage_cents": -sum(min(v, 0) for v in variances),
        "variance_bp_of_expected": ratio_bp_or_none(abs_total, expected),
        "abs_variance_cents_per_1000_expected": abs_total * 1000 // expected if expected else None,
        "variance_distribution_cents": distribution(variances),
        "abs_variance_distribution_cents": distribution([abs(v) for v in variances]),
        "tolerance_cents": TILL_TOLERANCE_CENTS,
        "breach_days": sum(1 for v in variances if abs(v) > TILL_TOLERANCE_CENTS),
        "exact_days": sum(1 for v in variances if v == 0),
        "by_till": by_till,
        "by_operator": by_operator,
        "repeat_variance_tills": [r["till"] for r in by_till if int(str(r["breach_days"])) >= 2],
        "repeat_variance_operators": [
            r["created_by"] for r in by_operator if int(str(r["breach_days"])) >= 2
        ],
    }


def _overlap_days(promo: Record, start: date, end: date) -> int:
    first, last = date_of(promo["starts_on"]), date_of(promo["ends_on"])
    if not first or not last or first > end or last < start:
        return 0
    return (min(last, end) - max(first, start)).days + 1


def _markdown_section(promos: list[Record], period: str) -> dict[str, object]:
    start, end = period_bounds(period)
    overlapping = [
        (promo, days) for promo in promos if (days := _overlap_days(promo, start, end)) > 0
    ]
    promo_days = sum(days for _, days in overlapping)
    weighted = sum(_num(p, "discount_bp") * days for p, days in overlapping)
    period_days = (end - start).days + 1
    return {
        "promotions_overlapping": len(overlapping),
        "active_overlapping": sum(1 for p, _ in overlapping if p["status"] == "active"),
        "whole_shop": sum(1 for p, _ in overlapping if not p["product_name"]),
        "promo_days_in_period": promo_days,
        "promo_days_per_period_day_bp": ratio_bp_or_none(promo_days, period_days),
        "days_weighted_discount_bp": weighted // promo_days if promo_days else None,
        "discount_bp_distribution": distribution([_num(p, "discount_bp") for p, _ in overlapping]),
        "deepest_discount_bp": max((_num(p, "discount_bp") for p, _ in overlapping), default=None),
        "discount_share_of_sales_bp": None,
    }


def _refund_section(rows: list[Record], expected: int) -> dict[str, object]:
    cents = sum(_num(r, "refund_cents") for r in rows)
    resalable = sum(1 for r in rows if r["condition"] == "resalable")
    return {
        "returns": len(rows),
        "units": sum(_num(r, "units") for r in rows),
        "refund_cents": cents,
        "refund_rate_bp_of_expected_takings": ratio_bp_or_none(cents, expected),
        "mean_refund_cents": cents // len(rows) if rows else None,
        "by_reason": _share_rows(rows, "reason", lambda r: _num(r, "refund_cents")),
        "by_condition": count_by(rows, "condition"),
        "resalable_share_bp": ratio_bp_or_none(resalable, len(rows)),
        "quarantine_or_disposed_cents": sum(
            _num(r, "refund_cents") for r in rows if r["condition"] != "resalable"
        ),
    }


def shrink_report(store: Store, period: str) -> dict[str, object]:
    """Wastage, count variance, till variance, markdown, refunds."""
    tills = period_rows(
        store, "till_reconciliation", "business_on", period, only_statuses=("recorded", "approved")
    )
    till_section = _till_section(tills)
    expected = int(str(till_section["expected_cents"]))
    counted = int(str(till_section["counted_cents"]))
    wastage = _wastage_section(
        period_rows(store, "shop_wastage", "wasted_on", period, only_statuses=("recorded",)),
        expected,
        counted,
    )
    stock = _stock_section(
        period_rows(
            store, "stock_count", "counted_on", period, only_statuses=("recorded", "approved")
        )
    )
    known = (
        int(str(wastage["wastage_cents"]))
        + int(str(stock["shortage_cents"]))
        + int(str(till_section["shortage_cents"]))
    )
    return period_report(
        period,
        sales_proxy_expected_cents=expected,
        wastage=wastage,
        stock_counts=stock,
        tills=till_section,
        markdown=_markdown_section(store.all_records("shop_promotion"), period),
        refunds=_refund_section(
            period_rows(
                store, "customer_return", "returned_on", period, only_statuses=("recorded",)
            ),
            expected,
        ),
        known_shrink_cents=known,
        known_shrink_bp_of_expected_takings=ratio_bp_or_none(known, expected),
        basis={
            "sales": "no shop sale entity; till expected_cents is the denominator proxy",
            "category_and_weight": "shop_wastage has no category or grams field; "
            "units and cents only, weight rate None",
            "operator": "till rows have no operator field; created_by counted the till",
            "markdown": "promotions have no redemption linkage; discount share of sales None",
            "combined": "wastage + count shortage + till shortage can double-count "
            "the same missing stock; components stand beside the total",
        },
    )
