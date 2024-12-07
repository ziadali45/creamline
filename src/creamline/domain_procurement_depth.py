"""Buying pipeline: requisition ageing, claim recovery, shrinkage.

A requisition is a promise with a date; ageing names the ones
drifting. Supplier claims measure recovery, not just complaint.
Stock counts value shrinkage at cost. Vendor performance joins
orders, receipts, and claims so a cheap vendor who delivers late
and short is visible in one row.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp


def _requisition_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    submitted, needed = date_of(values.get("submitted_on")), date_of(values.get("needed_on"))
    if submitted and needed and needed < submitted:
        raise ValidationError(
            "requisition_dates", f"needed {needed} before the requisition was submitted {submitted}"
        )


def _claim_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    claimed = int(values.get("claim_amount_cents") or 0)
    recovered = int(values.get("recovered_cents") or 0)
    if recovered > claimed:
        raise ValidationError(
            "claim_over_recovered", f"recovered {recovered} exceeds the claim of {claimed}"
        )
    order_code = values.get("purchase_order")
    if order_code:
        order = store.get("purchase_order", str(order_code))
        if str(order["vendor"]) != str(values.get("vendor")):
            raise conflict(
                "claim_vendor_mismatch",
                f"order {order_code!r} belongs to vendor {order['vendor']!r}, "
                f"not {values.get('vendor')!r}",
            )


def _contract_price_validate(
    store: Store, values: dict[str, Value], existing: Record | None
) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError(
            "contract_price_window", f"price ends {ends} before it starts {starts}"
        )
    if existing is not None or values.get("status") not in (None, "active"):
        return
    rivals = [
        row
        for row in store.all_records(
            "contract_price", filters={"vendor": values.get("vendor"), "status": "active"}
        )
        if str(row["item"]).lower() == str(values.get("item")).lower()
        and str(row["starts_on"]) <= str(values.get("ends_on"))
        and str(values.get("starts_on")) <= str(row["ends_on"])
    ]
    if rivals:
        raise conflict(
            "contract_price_overlap",
            f"vendor already holds active price {rivals[0]['code']!r} for "
            f"{values.get('item')!r} in that window; supersede it first",
        )


register("purchase_requisition", validate=_requisition_validate)
register("supplier_claim", validate=_claim_validate)
register("contract_price", validate=_contract_price_validate)


def requisition_pipeline(store: Store, today: date) -> dict[str, object]:
    """Open requisitions by urgency, with overdue and stale named."""
    requisitions = store.all_records("purchase_requisition")
    open_rows = [r for r in requisitions if r["status"] in ("submitted", "approved")]
    by_urgency: dict[str, dict[str, int]] = {}
    for row in open_rows:
        bucket = by_urgency.setdefault(str(row["urgency"]), {"count": 0, "estimated_cost_cents": 0})
        bucket["count"] += 1
        bucket["estimated_cost_cents"] += int(row["estimated_cost_cents"] or 0)
    overdue = [
        {
            **pick(r, "code", "requested_by", "needed_on", "urgency", "status"),
            "days_overdue": (today - (date_of(r["needed_on"]) or today)).days,
        }
        for r in open_rows
        if str(r["needed_on"]) < today.isoformat()
    ]
    stale = [
        r["code"]
        for r in open_rows
        if r["status"] == "submitted" and (today - (date_of(r["submitted_on"]) or today)).days > 14
    ]
    return {
        "as_of": today.isoformat(),
        "open_count": len(open_rows),
        "awaiting_approval": sum(1 for r in open_rows if r["status"] == "submitted"),
        "approved_not_ordered": sum(1 for r in open_rows if r["status"] == "approved"),
        "open_estimated_cost_cents": sum(int(r["estimated_cost_cents"] or 0) for r in open_rows),
        "by_urgency": [
            {"urgency": urgency, **totals} for urgency, totals in sorted(by_urgency.items())
        ],
        "overdue": sorted(overdue, key=lambda row: str(row["needed_on"])),
        "stale_submitted_over_14d": stale,
        "ordered_count": sum(1 for r in requisitions if r["status"] == "ordered"),
        "declined_count": sum(1 for r in requisitions if r["status"] == "declined"),
    }


def claims_report(store: Store, period: str) -> dict[str, object]:
    """Claimed versus recovered by vendor and kind for a period."""
    start, end = period_bounds(period)
    claims = [
        claim
        for claim in store.all_records("supplier_claim")
        if start.isoformat() <= str(claim["claimed_on"]) <= end.isoformat()
    ]

    def totals(rows: list[Record]) -> dict[str, int]:
        claimed = sum(int(r["claim_amount_cents"] or 0) for r in rows)
        recovered = sum(int(r["recovered_cents"] or 0) for r in rows)
        return {
            "claims": len(rows),
            "claimed_cents": claimed,
            "recovered_cents": recovered,
            "recovery_rate_bp": ratio_bp(recovered, claimed) if claimed else 0,
        }

    vendors = sorted({str(c["vendor"]) for c in claims})
    kinds = sorted({str(c["kind"]) for c in claims})
    return {
        "period": period,
        **totals(claims),
        "open_claims": sum(1 for c in claims if c["status"] == "open"),
        "open_claimed_cents": sum(
            int(c["claim_amount_cents"] or 0) for c in claims if c["status"] == "open"
        ),
        "by_vendor": [
            {"vendor": vendor, **totals([c for c in claims if str(c["vendor"]) == vendor])}
            for vendor in vendors
        ],
        "by_kind": [
            {"kind": kind, **totals([c for c in claims if str(c["kind"]) == kind])}
            for kind in kinds
        ],
    }


def stock_variance(store: Store, period: str) -> dict[str, object]:
    """Count variance valued at cost, worst shrinkage first."""
    start, end = period_bounds(period)
    counts = [
        row
        for row in store.all_records("stock_count")
        if row["status"] in ("recorded", "approved")
        and start.isoformat() <= str(row["counted_on"]) <= end.isoformat()
    ]
    rows = []
    for row in counts:
        variance = int(row["counted_units"] or 0) - int(row["expected_units"] or 0)
        rows.append(
            {
                **pick(row, "code", "counted_on", "location", "item", "status"),
                "expected_units": int(row["expected_units"] or 0),
                "counted_units": int(row["counted_units"] or 0),
                "variance_units": variance,
                "variance_value_cents": variance * int(row["unit_cost_cents"] or 0),
                "accuracy_bp": ratio_bp(
                    int(row["counted_units"] or 0), int(row["expected_units"] or 0)
                )
                if int(row["expected_units"] or 0)
                else 0,
            }
        )
    rows.sort(key=lambda row: int(str(row["variance_value_cents"])))
    expected_value = sum(
        int(r["expected_units"] or 0) * int(r["unit_cost_cents"] or 0) for r in counts
    )
    shrinkage = -sum(
        int(str(row["variance_value_cents"]))
        for row in rows
        if int(str(row["variance_value_cents"])) < 0
    )
    return {
        "period": period,
        "counts": len(counts),
        "exact_counts": sum(1 for row in rows if row["variance_units"] == 0),
        "shrinkage_value_cents": shrinkage,
        "surplus_value_cents": sum(
            int(str(row["variance_value_cents"]))
            for row in rows
            if int(str(row["variance_value_cents"])) > 0
        ),
        "shrinkage_bp_of_expected": ratio_bp(shrinkage, expected_value) if expected_value else 0,
        "awaiting_approval": sum(1 for r in counts if r["status"] == "recorded"),
        "rows": rows,
    }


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
