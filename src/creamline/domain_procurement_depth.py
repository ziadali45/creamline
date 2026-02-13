"""Buying pipeline: requisition ageing, claim recovery, shrinkage.

A requisition is a promise with a date; ageing names the ones
drifting. Supplier claims measure recovery, not just complaint.
Stock counts value shrinkage at cost. Vendor performance joins
orders, receipts, and claims so a cheap vendor who delivers late
and short is visible in one row.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
)
from creamline.units import date_of, ratio_bp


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
    store.require_unique(
        "contract_price",
        {"vendor": values.get("vendor"), "status": "active"},
        "contract_price_overlap",
        f"an active price for {values.get('item')!r} from {values.get('vendor')!r}"
        " in that window (supersede it first)",
        where=lambda row: (
            str(row["item"]).lower() == str(values.get("item")).lower()
            and str(row["starts_on"]) <= str(values.get("ends_on"))
            and str(values.get("starts_on")) <= str(row["ends_on"])
        ),
    )


register("purchase_requisition", validate=_requisition_validate)
register("supplier_claim", validate=_claim_validate)
register("contract_price", validate=_contract_price_validate)


def requisition_pipeline(store: Store, today: date) -> dict[str, object]:
    """Open requisitions by urgency, with overdue and stale named."""
    requisitions = store.all_records("purchase_requisition")
    open_rows = [r for r in requisitions if r["status"] in ("submitted", "approved")]
    by_urgency = {
        urgency: {
            "count": len(rows),
            "estimated_cost_cents": sum(int(r["estimated_cost_cents"] or 0) for r in rows),
        }
        for urgency, rows in grouped_by(open_rows, "urgency").items()
    }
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
    requisition_pipeline_figures: dict[str, object] = {
        "open_count": len(open_rows),
        "awaiting_approval": count_where(open_rows, "status", "submitted"),
        "approved_not_ordered": count_where(open_rows, "status", "approved"),
        "open_estimated_cost_cents": sum(int(r["estimated_cost_cents"] or 0) for r in open_rows),
        "by_urgency": [
            {"urgency": urgency, **totals} for urgency, totals in sorted(by_urgency.items())
        ],
        "overdue": sorted(overdue, key=lambda row: str(row["needed_on"])),
        "stale_submitted_over_14d": stale,
        "ordered_count": count_where(requisitions, "status", "ordered"),
        "declined_count": count_where(requisitions, "status", "declined"),
    }
    return as_of_report(today, **requisition_pipeline_figures)


def claims_report(store: Store, period: str) -> dict[str, object]:
    """Claimed versus recovered by vendor and kind for a period."""
    claims = period_rows(store, "supplier_claim", "claimed_on", period)

    def totals(rows: list[Record]) -> dict[str, int]:
        claimed = sum(int(r["claim_amount_cents"] or 0) for r in rows)
        recovered = sum(int(r["recovered_cents"] or 0) for r in rows)
        return {
            "claims": len(rows),
            "claimed_cents": claimed,
            "recovered_cents": recovered,
            "recovery_rate_bp": ratio_bp(recovered, claimed) if claimed else 0,
        }

    by_vendor = grouped_by(claims, "vendor")
    by_kind = grouped_by(claims, "kind")
    return {
        "period": period,
        **totals(claims),
        "open_claims": count_where(claims, "status", "open"),
        "open_claimed_cents": sum(
            int(c["claim_amount_cents"] or 0) for c in claims if c["status"] == "open"
        ),
        "by_vendor": [
            {"vendor": vendor, **totals(rows)} for vendor, rows in sorted(by_vendor.items())
        ],
        "by_kind": [{"kind": kind, **totals(rows)} for kind, rows in sorted(by_kind.items())],
    }


def _count_row(row: Record) -> dict[str, object]:
    expected = int(row["expected_units"] or 0)
    counted = int(row["counted_units"] or 0)
    variance = counted - expected
    return {
        **pick(row, "code", "counted_on", "location", "item", "status"),
        "expected_units": expected,
        "counted_units": counted,
        "variance_units": variance,
        "variance_value_cents": variance * int(row["unit_cost_cents"] or 0),
        "accuracy_bp": ratio_bp(counted, expected) if expected else 0,
    }


def stock_variance(store: Store, period: str) -> dict[str, object]:
    """Count variance valued at cost, worst shrinkage first."""
    counts = period_rows(
        store, "stock_count", "counted_on", period, only_statuses=("recorded", "approved")
    )
    rows = [_count_row(row) for row in counts]
    rows.sort(key=lambda row: int(str(row["variance_value_cents"])))
    expected_value = sum(
        int(r["expected_units"] or 0) * int(r["unit_cost_cents"] or 0) for r in counts
    )
    shrinkage = -sum(
        int(str(row["variance_value_cents"]))
        for row in rows
        if int(str(row["variance_value_cents"])) < 0
    )
    stock_variance_figures: dict[str, object] = {
        "counts": len(counts),
        "exact_counts": count_where(rows, "variance_units", 0),
        "shrinkage_value_cents": shrinkage,
        "surplus_value_cents": sum(
            int(str(row["variance_value_cents"]))
            for row in rows
            if int(str(row["variance_value_cents"])) > 0
        ),
        "shrinkage_bp_of_expected": ratio_bp(shrinkage, expected_value) if expected_value else 0,
        "awaiting_approval": count_where(counts, "status", "recorded"),
        "rows": rows,
    }
    return period_report(period, **stock_variance_figures)
