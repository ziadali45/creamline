"""Vendor scorecards and contract-price horizon from buying records."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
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
from creamline.units import date_of, ratio_bp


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


def record_int(row: Record, field: str) -> int:
    """One integer field of a record, missing read as zero."""
    return int(str(row.get(field) or 0))


@dataclass(frozen=True)
class LineFact:
    """One cohort purchase line with its receipts folded in."""

    code: str
    order: str
    vendor: str
    description: str
    ordered_on: date
    expected_on: date | None
    units: int
    received_units: int
    unit_price_cents: int
    spend_cents: int
    receipts: int
    receipt_days: tuple[date, ...]
    cancelled: bool

    @property
    def complete(self) -> bool:
        return self.received_units >= self.units

    @property
    def short_units(self) -> int:
        return max(0, self.units - self.received_units)

    @property
    def otif(self) -> bool | None:
        if self.expected_on is None:
            return None
        last = self.receipt_days[-1] if self.receipt_days else None
        return self.complete and last is not None and last <= self.expected_on

    @property
    def last_receipt_on(self) -> date | None:
        return self.receipt_days[-1] if self.receipt_days else None

    @property
    def lead_days(self) -> int | None:
        if not self.complete or self.last_receipt_on is None:
            return None
        return (self.last_receipt_on - self.ordered_on).days

    @property
    def promised_lead_days(self) -> int | None:
        if self.expected_on is None:
            return None
        return (self.expected_on - self.ordered_on).days

    @property
    def days_late(self) -> int:
        if self.expected_on is None or self.last_receipt_on is None:
            return 0
        return max(0, (self.last_receipt_on - self.expected_on).days)


def line_facts(orders: list[Record], lines: list[Record], receipts: list[Record]) -> list[LineFact]:
    order_by_code = {str(order["code"]): order for order in orders}
    receipts_by_line = grouped_by(receipts, "purchase_line")
    facts = []
    for line in lines:
        order = order_by_code.get(str(line["purchase_order"]))
        ordered_on = date_of(order["ordered_on"]) if order else None
        if order is None or ordered_on is None:
            continue
        line_receipts = receipts_by_line.get(str(line["code"]), [])
        days = sorted(day for r in line_receipts if (day := date_of(r["received_on"])))
        facts.append(
            LineFact(
                str(line["code"]),
                str(order["code"]),
                str(order["vendor"]),
                str(line["description"]),
                ordered_on,
                date_of(order["expected_on"]),
                record_int(line, "units"),
                sum(record_int(r, "units") for r in line_receipts),
                record_int(line, "unit_price_cents"),
                line_spend_cents(line),
                len(line_receipts),
                tuple(days),
                line["status"] == "cancelled",
            )
        )
    return facts


def contract_price_for(fact: LineFact, prices: dict[str, list[Record]]) -> Record | None:
    key = f"{fact.vendor}\x00{fact.description.lower()}"
    covering = [
        p
        for p in prices.get(key, [])
        if str(p["starts_on"]) <= fact.ordered_on.isoformat() <= str(p["ends_on"])
    ]
    return max(covering, key=lambda p: str(p["starts_on"])) if covering else None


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
    facts = line_facts(orders, lines, receipts)
    spend = spend_by_order(lines)
    claims = period_rows(store, "supplier_claim", "claimed_on", period)
    orders_by_vendor = grouped_by(orders, "vendor")
    claims_by_vendor = grouped_by(claims, "vendor")
    facts_by_vendor: dict[str, list[LineFact]] = {}
    for fact in facts:
        facts_by_vendor.setdefault(fact.vendor, []).append(fact)
    vendors: dict[str, dict[str, int]] = {}
    for vendor in sorted(set(orders_by_vendor) | set(claims_by_vendor)):
        vendor_orders = orders_by_vendor.get(vendor, [])
        vendor_facts = facts_by_vendor.get(vendor, [])
        vendor_claims = claims_by_vendor.get(vendor, [])
        bucket = _vendor_bucket()
        bucket["orders"] = len(vendor_orders)
        bucket["spend_cents"] = sum(spend.get(str(order["code"]), 0) for order in vendor_orders)
        bucket["receipts"] = sum(fact.receipts for fact in vendor_facts)
        bucket["on_time_receipts"] = sum(
            1
            for fact in vendor_facts
            if fact.expected_on is not None
            for day in fact.receipt_days
            if day <= fact.expected_on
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
