"""Supplier scorecard: OTIF, lead time, price variance, concentration.

Cohort: approved/received orders ordered in the period (draft and
cancelled excluded and counted); receipts are recorded receipts
against cohort lines whenever they landed. OTIF is per line:
in-full is receipts reaching ordered units, on-time is the last
receipt on/before expected_on; lines without an expected date
leave the denominator and are named. Lead runs ordered_on to the
last receipt of a complete line, promised lead is expected minus
ordered. Price variance joins the contract price for the same
vendor whose item equals the line description (case-insensitive)
and whose window covers ordered_on, latest start winning;
unmatched lines are named. Quality exposure is quality/damaged
supplier claims over spend: no goods-rejection entity exists and
quality deductions belong to milk suppliers, so no rejection
rate is invented. Tender bids count by submitted_on, a win is a
currently awarded bid. Agreement utilisation is lifetime
in-window order spend over committed minimum (the agreement
register derivation) for agreements overlapping the period.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_procurement_reports import (
    LineFact,
    contract_price_for,
    line_facts,
    spend_by_order,
)
from creamline.domain_procurement_reports import record_int as _int
from creamline.store_api import Store
from creamline.summaries import (
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
)
from creamline.units import period_bounds, ratio_bp

QUALITY_KINDS = ("quality", "damaged")


def _price_variance(facts: list[LineFact], prices: dict[str, list[Record]]) -> dict[str, object]:
    priced = [(fact, contract_price_for(fact, prices)) for fact in facts]
    matched = [(fact, price) for fact, price in priced if price is not None]
    contract_value = sum(_int(p, "unit_price_cents") * f.units for f, p in matched)
    variance = sum((f.unit_price_cents - _int(p, "unit_price_cents")) * f.units for f, p in matched)
    return {
        "matched_lines": len(matched),
        "unmatched_lines": [f.code for f, p in priced if p is None],
        "contract_value_cents": contract_value,
        "price_variance_cents": variance,
        "price_variance_bp": ratio_bp(variance, contract_value) if contract_value else None,
        "above_contract_lines": sum(
            1 for f, p in matched if f.unit_price_cents > _int(p, "unit_price_cents")
        ),
    }


def _claims_cell(claims: list[Record], spend: int) -> dict[str, object]:
    claimed = sum(_int(c, "claim_amount_cents") for c in claims)
    recovered = sum(_int(c, "recovered_cents") for c in claims)
    quality = [c for c in claims if c["kind"] in QUALITY_KINDS]
    quality_cents = sum(_int(c, "claim_amount_cents") for c in quality)
    return {
        "claims": len(claims),
        "claimed_cents": claimed,
        "recovered_cents": recovered,
        "recovery_bp": ratio_bp_or_none(recovered, claimed),
        "quality_claims": len(quality),
        "quality_claimed_cents": quality_cents,
        "claim_bp_of_spend": ratio_bp_or_none(claimed, spend),
        "quality_bp_of_spend": ratio_bp_or_none(quality_cents, spend),
    }


def _tender_cell(bids: list[Record]) -> dict[str, object]:
    wins = sum(1 for bid in bids if bid["status"] == "awarded")
    return {
        "tender_bids": len(bids),
        "tender_wins": wins,
        "tender_win_bp": ratio_bp_or_none(wins, len(bids)),
        "mean_bid_cents": (
            sum(_int(b, "unit_price_cents") for b in bids) // len(bids) if bids else None
        ),
        "mean_promised_lead_days": (
            sum(_int(b, "lead_days") for b in bids) // len(bids) if bids else None
        ),
    }


def _vendor_row(
    vendor: str,
    facts: list[LineFact],
    orders: list[Record],
    claims: list[Record],
    bids: list[Record],
    agreements: list[dict[str, object]],
    prices: dict[str, list[Record]],
    total_spend: int,
) -> dict[str, object]:
    spend = sum(fact.spend_cents for fact in facts)
    judged = [fact for fact in facts if fact.otif is not None]
    complete = [fact for fact in facts if fact.complete]
    leads = [fact.lead_days for fact in complete if fact.lead_days is not None]
    variances = [
        fact.lead_days - fact.promised_lead_days
        for fact in complete
        if fact.lead_days is not None and fact.promised_lead_days is not None
    ]
    ordered_units = sum(fact.units for fact in facts)
    received_units = sum(fact.received_units for fact in facts)
    committed = sum(int(str(row["minimum_spend_cents"])) for row in agreements)
    called_off = sum(int(str(row["called_off_cents"])) for row in agreements)
    otif_lines = sum(1 for fact in judged if fact.otif)
    return {
        "vendor": vendor,
        "orders": len(orders),
        "lines": len(facts),
        "spend_cents": spend,
        "spend_share_bp": ratio_bp_or_none(spend, total_spend),
        "ordered_units": ordered_units,
        "received_units": received_units,
        "short_units": ordered_units - received_units,
        "fill_bp": ratio_bp_or_none(received_units, ordered_units),
        "complete_lines": len(complete),
        "incomplete_lines": len(facts) - len(complete),
        "otif_lines": otif_lines,
        "otif_denominator": len(judged),
        "otif_bp": ratio_bp_or_none(otif_lines, len(judged)),
        "late_complete_lines": sum(1 for fact in complete if fact.days_late > 0),
        "lead_days": distribution(leads),
        "lead_variance_days": distribution(variances),
        **_price_variance(facts, prices),
        **_claims_cell(claims, spend),
        **_tender_cell(bids),
        "agreements": agreements,
        "agreement_committed_cents": committed,
        "agreement_called_off_cents": called_off,
        "agreement_utilisation_bp": ratio_bp_or_none(called_off, committed),
    }


def _agreement_rows(store: Store, start: date, end: date) -> dict[str, list[dict[str, object]]]:
    agreements = [
        row
        for row in store.all_records("supply_agreement")
        if row["status"] in ("active", "expired")
        and str(row["starts_on"]) <= end.isoformat()
        and str(row["ends_on"]) >= start.isoformat()
    ]
    orders = [
        row
        for row in store.all_records("purchase_order")
        if row["status"] in ("approved", "received")
    ]
    spend = spend_by_order(store.all_records("purchase_line"))
    orders_by_vendor = grouped_by(orders, "vendor")
    rows: dict[str, list[dict[str, object]]] = {}
    for agreement in agreements:
        called_off = sum(
            spend.get(str(order["code"]), 0)
            for order in orders_by_vendor.get(str(agreement["vendor"]), [])
            if str(agreement["starts_on"]) <= str(order["ordered_on"]) <= str(agreement["ends_on"])
        )
        committed = _int(agreement, "minimum_spend_cents")
        rows.setdefault(str(agreement["vendor"]), []).append(
            {
                "agreement": agreement["code"],
                "status": agreement["status"],
                "minimum_spend_cents": committed,
                "called_off_cents": called_off,
                "utilisation_bp": ratio_bp_or_none(called_off, committed),
            }
        )
    return rows


def supplier_scorecard_report(store: Store, period: str) -> dict[str, object]:
    """Per-vendor OTIF, lead, price, claim, tender, and agreement scorecard."""
    period_start, period_end = period_bounds(period)
    cohort = period_rows(
        store, "purchase_order", "ordered_on", period, only_statuses=("approved", "received")
    )
    excluded = [
        row
        for row in period_rows(store, "purchase_order", "ordered_on", period)
        if row["status"] not in ("approved", "received")
    ]
    facts = [
        fact
        for fact in line_facts(
            cohort,
            store.all_records("purchase_line"),
            store.all_records("goods_receipt", filters={"status": "recorded"}),
        )
        if not fact.cancelled
    ]
    prices = grouped_by(
        store.all_records("contract_price"), lambda p: f"{p['vendor']}\x00{str(p['item']).lower()}"
    )
    claims_by_vendor = grouped_by(
        period_rows(store, "supplier_claim", "claimed_on", period), "vendor"
    )
    bids_by_vendor = grouped_by(period_rows(store, "tender_bid", "submitted_on", period), "vendor")
    agreements_by_vendor = _agreement_rows(store, period_start, period_end)
    facts_by_vendor: dict[str, list[LineFact]] = {}
    for fact in facts:
        facts_by_vendor.setdefault(fact.vendor, []).append(fact)
    orders_by_vendor = grouped_by(cohort, "vendor")
    total_spend = sum(fact.spend_cents for fact in facts)
    vendors = sorted(
        set(facts_by_vendor)
        | set(claims_by_vendor)
        | set(bids_by_vendor)
        | set(agreements_by_vendor)
    )
    rows = [
        _vendor_row(
            vendor,
            facts_by_vendor.get(vendor, []),
            orders_by_vendor.get(vendor, []),
            claims_by_vendor.get(vendor, []),
            bids_by_vendor.get(vendor, []),
            agreements_by_vendor.get(vendor, []),
            prices,
            total_spend,
        )
        for vendor in vendors
    ]
    rows.sort(key=lambda row: (-int(str(row["spend_cents"])), str(row["vendor"])))
    shares = sorted((int(str(row["spend_cents"])) for row in rows), reverse=True)
    judged = [fact for fact in facts if fact.otif is not None]
    late = sorted((f for f in facts if f.days_late > 0), key=lambda f: (-f.days_late, f.code))
    overdue = sorted(
        (
            f
            for f in facts
            if not f.complete and f.expected_on is not None and f.expected_on < period_end
        ),
        key=lambda f: (str(f.expected_on), f.code),
    )
    return period_report(
        period,
        orders=len(cohort),
        lines=len(facts),
        excluded_orders=len(excluded),
        excluded_by_status={
            status: sum(1 for r in excluded if r["status"] == status)
            for status in sorted({str(r["status"]) for r in excluded})
        },
        total_spend_cents=total_spend,
        vendors=rows,
        vendor_count=len(rows),
        top1_share_bp=ratio_bp_or_none(shares[0] if shares else 0, total_spend),
        top3_share_bp=ratio_bp_or_none(sum(shares[:3]), total_spend),
        concentration_hhi_bp=(
            sum(s * s for s in shares) * 10000 // (total_spend**2) if total_spend else None
        ),
        otif_bp=ratio_bp_or_none(sum(1 for f in judged if f.otif), len(judged)),
        no_expected_date_lines=[f.code for f in facts if f.expected_on is None],
        worst_late_lines=[
            {
                "line": f.code,
                "order": f.order,
                "vendor": f.vendor,
                "description": f.description,
                "expected_on": str(f.expected_on),
                "last_receipt_on": str(f.last_receipt_on),
                "days_late": f.days_late,
                "short_units": f.short_units,
            }
            for f in late[:10]
        ],
        overdue_incomplete_lines=[
            {
                "line": f.code,
                "order": f.order,
                "vendor": f.vendor,
                "expected_on": str(f.expected_on),
                "days_overdue_at_period_end": (period_end - f.expected_on).days
                if f.expected_on
                else None,
                "short_units": f.short_units,
            }
            for f in overdue
        ],
        basis={
            "cohort": "approved/received orders ordered in period, receipts whenever recorded",
            "otif": "in-full and last receipt on/before expected_on; no date, no denominator",
            "price_variance": "contract item equals description, window covers ordered_on",
            "quality": "quality/damaged claims over spend; no rejection entity exists",
            "tender": "bids submitted in period; win is a currently awarded bid",
            "agreement_utilisation": "lifetime in-window spend over committed minimum",
        },
    )
