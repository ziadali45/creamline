"""Vendor scorecards and contract-price horizon from buying records."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import ratio_bp


def line_spend_cents(line: Mapping[str, object]) -> int:
    """One purchase line's ordered value: units times unit price."""
    return int(str(line["units"] or 0)) * int(str(line["unit_price_cents"] or 0))


def spend_by_order(lines: list[Record]) -> dict[str, int]:
    """Ordered spend per purchase order, cancelled lines excluded.

    The one home for the line-value join: vendor performance, the
    agreement register, and the supplier scorecard all price an
    order the same way, so the derivation cannot drift between
    reports that a reader compares side by side.
    """
    live = (line for line in lines if line["status"] != "cancelled")
    return sum_by(live, "purchase_order", line_spend_cents)


def _vendor_bucket() -> dict[str, int]:
    return {
        "orders": 0,
        "spend_cents": 0,
        "receipts": 0,
        "on_time_receipts": 0,
        "claims": 0,
        "claimed_cents": 0,
    }


def vendor_performance(store: Store, period: str) -> dict[str, object]:
    """Spend, on-time receipts, and claims per vendor for a period."""
    orders = period_rows(
        store, "purchase_order", "ordered_on", period, only_statuses=("approved", "received")
    )
    lines = store.all_records("purchase_line")
    receipts = store.all_records("goods_receipt", filters={"status": "recorded"})
    line_order = {str(line["code"]): str(line["purchase_order"]) for line in lines}
    order_by_code = {str(order["code"]): order for order in orders}
    spend = spend_by_order(lines)
    claims = period_rows(store, "supplier_claim", "claimed_on", period)
    orders_by_vendor = grouped_by(orders, "vendor")
    claims_by_vendor = grouped_by(claims, "vendor")
    cohort_receipts = [
        receipt
        for receipt in receipts
        if line_order.get(str(receipt["purchase_line"])) in order_by_code
    ]
    receipts_by_vendor = grouped_by(
        cohort_receipts,
        lambda receipt: str(order_by_code[line_order[str(receipt["purchase_line"])]]["vendor"]),
    )
    vendors: dict[str, dict[str, int]] = {}
    for vendor in sorted(set(orders_by_vendor) | set(claims_by_vendor)):
        vendor_orders = orders_by_vendor.get(vendor, [])
        vendor_receipts = receipts_by_vendor.get(vendor, [])
        vendor_claims = claims_by_vendor.get(vendor, [])
        bucket = _vendor_bucket()
        bucket["orders"] = len(vendor_orders)
        bucket["spend_cents"] = sum(spend.get(str(order["code"]), 0) for order in vendor_orders)
        bucket["receipts"] = len(vendor_receipts)
        bucket["on_time_receipts"] = sum(
            1
            for receipt in vendor_receipts
            if (expected := order_by_code[line_order[str(receipt["purchase_line"])]]["expected_on"])
            and str(receipt["received_on"]) <= str(expected)
        )
        bucket["claims"] = len(vendor_claims)
        bucket["claimed_cents"] = sum(
            int(claim["claim_amount_cents"] or 0) for claim in vendor_claims
        )
        vendors[vendor] = bucket
    return period_report(
        period,
        vendors=[
            {
                "vendor": vendor,
                **totals,
                "on_time_bp": ratio_bp(totals["on_time_receipts"], totals["receipts"])
                if totals["receipts"]
                else 0,
                "claim_bp_of_spend": ratio_bp(totals["claimed_cents"], totals["spend_cents"])
                if totals["spend_cents"]
                else 0,
            }
            for vendor, totals in sorted(vendors.items())
        ],
    )


def contract_prices(store: Store, today: date) -> dict[str, object]:
    """Active contract prices, with those expiring soon named."""
    prices = [
        row
        for row in store.all_records("contract_price", filters={"status": "active"})
        if str(row["starts_on"]) <= today.isoformat() <= str(row["ends_on"])
    ]
    horizon = (today + timedelta(days=30)).isoformat()
    return as_of_report(
        today,
        active_prices=[
            pick(r, "code", "vendor", "item", "unit_price_cents", "ends_on", "minimum_units")
            for r in sorted(prices, key=lambda r: (str(r["vendor"]), str(r["item"])))
        ],
        active_count=len(prices),
        expiring_within_30d=[
            pick(r, "code", "vendor", "item", "ends_on")
            for r in prices
            if str(r["ends_on"]) <= horizon
        ],
        vendors_covered=len({str(r["vendor"]) for r in prices}),
    )
