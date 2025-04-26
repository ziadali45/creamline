"""Agreement, tender, and vendor audit reports.

The agreement register joins milestones and order spend in one
scan each: spend counts purchase lines on orders placed with the
vendor inside the agreement window, rebate accrues at the
agreement rate, and expiry inside the notice period is flagged.
Tender reporting states the bid spread and winning margin.
Audit reporting derives the re-audit due date from the score.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_agreements import WEAK_SCORE_BP
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    grouped_by,
    latest_by,
    period_report,
    pick,
    records_by_code,
)
from creamline.units import apply_bp, date_of, ratio_bp


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _spend_by_vendor_window(store: Store, agreements: list[Record]) -> dict[str, int]:
    """Order-line spend per agreement code, batched by vendor."""
    orders = {
        str(row["code"]): row
        for row in store.all_records("purchase_order")
        if row["status"] in ("approved", "received")
    }
    lines_by_order: dict[str, int] = defaultdict(int)
    for line in store.all_records("purchase_line"):
        if line["status"] != "cancelled":
            lines_by_order[str(line["purchase_order"])] += _int(line, "units") * _int(
                line, "unit_price_cents"
            )
    spend: dict[str, int] = {}
    for agreement in agreements:
        total = 0
        for order in orders.values():
            if order["vendor"] != agreement["vendor"]:
                continue
            if str(agreement["starts_on"]) <= str(order["ordered_on"]) <= str(agreement["ends_on"]):
                total += lines_by_order.get(str(order["code"]), 0)
        spend[str(agreement["code"])] = total
    return spend


def _agreement_row(row: Record, pending: list[Record], spend: int, on: date) -> dict[str, object]:
    ends = date_of(row["ends_on"]) or on
    overdue = [item for item in pending if str(item["due_on"]) < on.isoformat()]
    minimum = _int(row, "minimum_spend_cents")
    return {
        "agreement": row["code"],
        **pick(row, "vendor", "title", "ends_on"),
        "days_to_expiry": (ends - on).days,
        "expiry_inside_notice": (ends - on).days <= _int(row, "notice_days"),
        "spend_cents": spend,
        "minimum_spend_cents": minimum,
        "minimum_met_bp": ratio_bp(spend, minimum) if minimum else 0,
        "rebate_accrued_cents": apply_bp(spend, _int(row, "rebate_bp")),
        "pending_milestones": len(pending),
        "overdue_milestones": [item["code"] for item in overdue],
    }


def agreement_register(store: Store, today: date) -> dict[str, object]:
    """Active agreements: spend, rebate, milestones, expiry risk."""
    agreements = [row for row in store.all_records("supply_agreement") if row["status"] == "active"]
    pending = grouped_by(
        store.all_records("agreement_milestone"),
        "agreement",
        where=lambda row: row["status"] == "pending",
    )
    spend = _spend_by_vendor_window(store, agreements)
    rows = [
        _agreement_row(
            agreement,
            pending.get(str(agreement["code"]), []),
            spend.get(str(agreement["code"]), 0),
            today,
        )
        for agreement in sorted(agreements, key=lambda row: str(row["ends_on"]))
    ]
    return as_of_report(
        today,
        active_agreements=len(rows),
        total_spend_cents=sum(int(str(row["spend_cents"])) for row in rows),
        total_rebate_cents=sum(int(str(row["rebate_accrued_cents"])) for row in rows),
        expiring_inside_notice=sum(1 for row in rows if row["expiry_inside_notice"]),
        register=rows,
    )


def _tender_row(tender: Record, tender_bids: list[Record]) -> dict[str, object]:
    bids = [row for row in tender_bids if row["status"] in ("submitted", "shortlisted", "awarded")]
    prices = sorted(_int(row, "unit_price_cents") for row in bids)
    winner = next((row for row in bids if row["status"] == "awarded"), None)
    return {
        "tender": tender["code"],
        **pick(tender, "item", "status"),
        "bids": len(bids),
        "lowest_cents": prices[0] if prices else 0,
        "highest_cents": prices[-1] if prices else 0,
        "spread_bp": ratio_bp(prices[-1] - prices[0], prices[0])
        if len(prices) > 1 and prices[0]
        else 0,
        "winner": winner["vendor"] if winner else None,
        "winning_cents": _int(winner, "unit_price_cents") if winner else 0,
        "estimated_value_cents": (
            _int(winner, "unit_price_cents") * _int(tender, "estimated_units") if winner else 0
        ),
    }


def tender_report(store: Store, period: str) -> dict[str, object]:
    """Tenders issued in a period: bids, spread, winning margin."""
    tenders = [
        row for row in store.all_records("tender") if str(row["issued_on"]).startswith(period)
    ]
    bids_by_tender = grouped_by(store.all_records("tender_bid"), "tender")
    rows = [
        _tender_row(tender, bids_by_tender.get(str(tender["code"]), []))
        for tender in sorted(tenders, key=lambda row: str(row["issued_on"]))
    ]
    return period_report(
        period,
        tenders=len(rows),
        awarded=sum(1 for row in rows if row["status"] == "awarded"),
        single_bid_open=sum(
            1 for row in rows if row["status"] == "open" and int(str(row["bids"])) < 2
        ),
        register=rows,
    )


def _vendor_audit_row(code: str, audit: Record | None, today: date) -> dict[str, object]:
    if audit is None:
        return {
            "vendor": code,
            "audited": False,
            "overdue": True,
            "score_bp": 0,
            "next_due_on": None,
        }
    audited = date_of(audit["audited_on"]) or today
    interval_days = 182 if _int(audit, "score_bp") < WEAK_SCORE_BP else 365
    next_due = audited + timedelta(days=interval_days)
    return {
        "vendor": code,
        "audited": True,
        "audited_on": audit["audited_on"],
        "score_bp": _int(audit, "score_bp"),
        "weak": _int(audit, "score_bp") < WEAK_SCORE_BP,
        "findings_count": _int(audit, "findings_count"),
        "next_due_on": next_due.isoformat(),
        "overdue": next_due < today,
    }


def vendor_audit_report(store: Store, today: date) -> dict[str, object]:
    """Latest audit per vendor, weak scores and overdue re-audits."""
    audits = [row for row in store.all_records("vendor_audit") if row["status"] == "recorded"]
    latest = latest_by(audits, "vendor", "audited_on")
    vendors = records_by_code(store, "vendor")
    rows = [_vendor_audit_row(code, latest.get(code), today) for code in sorted(vendors)]
    return as_of_report(
        today,
        vendors=len(rows),
        never_audited=sum(1 for row in rows if not row["audited"]),
        weak=sum(1 for row in rows if row.get("weak")),
        overdue=sum(1 for row in rows if row["overdue"]),
        register=rows,
    )
