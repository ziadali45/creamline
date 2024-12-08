"""Vendor scorecards and contract-price horizon from buying records."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import period_bounds, ratio_bp


def vendor_performance(store: Store, period: str) -> dict[str, object]:
    """Spend, on-time receipts, and claims per vendor for a period."""
    start, end = period_bounds(period)
    orders = [
        order
        for order in store.all_records("purchase_order")
        if order["status"] in ("approved", "received")
        and start.isoformat() <= str(order["ordered_on"]) <= end.isoformat()
    ]
    lines = store.all_records("purchase_line")
    receipts = store.all_records("goods_receipt", filters={"status": "recorded"})
    line_order = {str(line["code"]): str(line["purchase_order"]) for line in lines}
    order_vendor = {str(order["code"]): str(order["vendor"]) for order in orders}
    order_expected = {str(order["code"]): order["expected_on"] for order in orders}
    vendors: dict[str, dict[str, int]] = {}
    for order in orders:
        bucket = vendors.setdefault(
            str(order["vendor"]),
            {
                "orders": 0,
                "spend_cents": 0,
                "receipts": 0,
                "on_time_receipts": 0,
                "claims": 0,
                "claimed_cents": 0,
            },
        )
        bucket["orders"] += 1
        bucket["spend_cents"] += sum(
            int(line["units"] or 0) * int(line["unit_price_cents"] or 0)
            for line in lines
            if str(line["purchase_order"]) == str(order["code"]) and line["status"] != "cancelled"
        )
    for receipt in receipts:
        order_code = line_order.get(str(receipt["purchase_line"]), "")
        vendor = order_vendor.get(order_code)
        if vendor is None:
            continue
        vendors[vendor]["receipts"] += 1
        expected = order_expected.get(order_code)
        if expected and str(receipt["received_on"]) <= str(expected):
            vendors[vendor]["on_time_receipts"] += 1
    for claim in store.all_records("supplier_claim"):
        if not (start.isoformat() <= str(claim["claimed_on"]) <= end.isoformat()):
            continue
        bucket = vendors.setdefault(
            str(claim["vendor"]),
            {
                "orders": 0,
                "spend_cents": 0,
                "receipts": 0,
                "on_time_receipts": 0,
                "claims": 0,
                "claimed_cents": 0,
            },
        )
        bucket["claims"] += 1
        bucket["claimed_cents"] += int(claim["claim_amount_cents"] or 0)
    return {
        "period": period,
        "vendors": [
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
    }


def contract_prices(store: Store, today: date) -> dict[str, object]:
    """Active contract prices, with those expiring soon named."""
    prices = [
        row
        for row in store.all_records("contract_price", filters={"status": "active"})
        if str(row["starts_on"]) <= today.isoformat() <= str(row["ends_on"])
    ]
    horizon = (today + timedelta(days=30)).isoformat()
    return {
        "as_of": today.isoformat(),
        "active_prices": [
            pick(r, "code", "vendor", "item", "unit_price_cents", "ends_on", "minimum_units")
            for r in sorted(prices, key=lambda r: (str(r["vendor"]), str(r["item"])))
        ],
        "active_count": len(prices),
        "expiring_within_30d": [
            pick(r, "code", "vendor", "item", "ends_on")
            for r in prices
            if str(r["ends_on"]) <= horizon
        ],
        "vendors_covered": len({str(r["vendor"]) for r in prices}),
    }
