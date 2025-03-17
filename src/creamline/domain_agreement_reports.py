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
from creamline.summaries import as_of_report, latest_by, period_report, records_by_code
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


def agreement_register(store: Store, today: date) -> dict[str, object]:
    """Active agreements: spend, rebate, milestones, expiry risk."""
    agreements = [row for row in store.all_records("supply_agreement") if row["status"] == "active"]
    milestones: dict[str, list[Record]] = defaultdict(list)
    for row in store.all_records("agreement_milestone"):
        milestones[str(row["agreement"])].append(row)
    spend = _spend_by_vendor_window(store, agreements)
    rows: list[dict[str, object]] = []
    for agreement in sorted(agreements, key=lambda row: str(row["ends_on"])):
        ends = date_of(agreement["ends_on"]) or today
        pending = [
            row for row in milestones.get(str(agreement["code"]), []) if row["status"] == "pending"
        ]
        overdue = [row for row in pending if str(row["due_on"]) < today.isoformat()]
        agreement_spend = spend.get(str(agreement["code"]), 0)
        minimum = _int(agreement, "minimum_spend_cents")
        rows.append(
            {
                "agreement": agreement["code"],
                "vendor": agreement["vendor"],
                "title": agreement["title"],
                "ends_on": agreement["ends_on"],
                "days_to_expiry": (ends - today).days,
                "expiry_inside_notice": (ends - today).days <= _int(agreement, "notice_days"),
                "spend_cents": agreement_spend,
                "minimum_spend_cents": minimum,
                "minimum_met_bp": ratio_bp(agreement_spend, minimum) if minimum else 0,
                "rebate_accrued_cents": apply_bp(agreement_spend, _int(agreement, "rebate_bp")),
                "pending_milestones": len(pending),
                "overdue_milestones": [row["code"] for row in overdue],
            }
        )
    return as_of_report(
        today,
        active_agreements=len(rows),
        total_spend_cents=sum(int(str(row["spend_cents"])) for row in rows),
        total_rebate_cents=sum(int(str(row["rebate_accrued_cents"])) for row in rows),
        expiring_inside_notice=sum(1 for row in rows if row["expiry_inside_notice"]),
        register=rows,
    )


def tender_report(store: Store, period: str) -> dict[str, object]:
    """Tenders issued in a period: bids, spread, winning margin."""
    tenders = [
        row for row in store.all_records("tender") if str(row["issued_on"]).startswith(period)
    ]
    bids_by_tender: dict[str, list[Record]] = defaultdict(list)
    for bid in store.all_records("tender_bid"):
        bids_by_tender[str(bid["tender"])].append(bid)
    rows: list[dict[str, object]] = []
    for tender in sorted(tenders, key=lambda row: str(row["issued_on"])):
        bids = [
            row
            for row in bids_by_tender.get(str(tender["code"]), [])
            if row["status"] in ("submitted", "shortlisted", "awarded")
        ]
        prices = sorted(_int(row, "unit_price_cents") for row in bids)
        winner = next((row for row in bids if row["status"] == "awarded"), None)
        rows.append(
            {
                "tender": tender["code"],
                "item": tender["item"],
                "status": tender["status"],
                "bids": len(bids),
                "lowest_cents": prices[0] if prices else 0,
                "highest_cents": prices[-1] if prices else 0,
                "spread_bp": ratio_bp(prices[-1] - prices[0], prices[0])
                if len(prices) > 1 and prices[0]
                else 0,
                "winner": winner["vendor"] if winner else None,
                "winning_cents": _int(winner, "unit_price_cents") if winner else 0,
                "estimated_value_cents": (
                    _int(winner, "unit_price_cents") * _int(tender, "estimated_units")
                    if winner
                    else 0
                ),
            }
        )
    return period_report(
        period,
        tenders=len(rows),
        awarded=sum(1 for row in rows if row["status"] == "awarded"),
        single_bid_open=sum(
            1 for row in rows if row["status"] == "open" and int(str(row["bids"])) < 2
        ),
        register=rows,
    )


def vendor_audit_report(store: Store, today: date) -> dict[str, object]:
    """Latest audit per vendor, weak scores and overdue re-audits."""
    audits = [row for row in store.all_records("vendor_audit") if row["status"] == "recorded"]
    latest = latest_by(audits, "vendor", "audited_on")
    vendors = records_by_code(store, "vendor")
    rows: list[dict[str, object]] = []
    for vendor_code in sorted(vendors):
        audit = latest.get(vendor_code)
        if audit is None:
            rows.append(
                {
                    "vendor": vendor_code,
                    "audited": False,
                    "overdue": True,
                    "score_bp": 0,
                    "next_due_on": None,
                }
            )
            continue
        audited = date_of(audit["audited_on"]) or today
        interval_days = 182 if _int(audit, "score_bp") < WEAK_SCORE_BP else 365
        next_due = audited + timedelta(days=interval_days)
        rows.append(
            {
                "vendor": vendor_code,
                "audited": True,
                "audited_on": audit["audited_on"],
                "score_bp": _int(audit, "score_bp"),
                "weak": _int(audit, "score_bp") < WEAK_SCORE_BP,
                "findings_count": _int(audit, "findings_count"),
                "next_due_on": next_due.isoformat(),
                "overdue": next_due < today,
            }
        )
    return as_of_report(
        today,
        vendors=len(rows),
        never_audited=sum(1 for row in rows if not row["audited"]),
        weak=sum(1 for row in rows if row.get("weak")),
        overdue=sum(1 for row in rows if row["overdue"]),
        register=rows,
    )
