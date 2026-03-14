"""Cell builders for procurement cycle reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of


def _int(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _days_between(first: Record, first_field: str, second: Record, second_field: str) -> int | None:
    opens = date_of(first.get(first_field))
    closes = date_of(second.get(second_field))
    return (closes - opens).days if opens and closes else None


def requisition_cells(rows: list[Record], end: date) -> dict[str, object]:
    """Requisitions submitted in the period, by outcome and urgency."""
    estimates = [_int(row, "estimated_cost_cents") for row in rows]
    total_estimate = sum(estimates)
    leads = [
        lead
        for row in rows
        if (lead := _days_between(row, "submitted_on", row, "needed_on")) is not None
    ]
    by_urgency = {
        urgency: {
            "requisitions": len(group),
            "estimated_cost_cents": sum(_int(row, "estimated_cost_cents") for row in group),
            "ordered": sum(1 for row in group if row["status"] == "ordered"),
        }
        for urgency, group in sorted(grouped_by(rows, "urgency").items())
    }
    largest = max(
        rows, key=lambda row: (_int(row, "estimated_cost_cents"), str(row["code"])), default=None
    )
    return {
        "requisitions": len(rows),
        "by_status": count_by(rows, "status"),
        "by_urgency": by_urgency,
        "by_requester": count_by(rows, "requested_by"),
        "estimated_cost_cents": total_estimate,
        "estimate_distribution_cents": distribution(estimates),
        "lead_days": distribution(leads),
        "needed_within_7d": sum(1 for lead in leads if lead <= 7),
        "ordered_bp": ratio_bp_or_none(
            sum(1 for row in rows if row["status"] == "ordered"), len(rows)
        ),
        "declined_bp": ratio_bp_or_none(
            sum(1 for row in rows if row["status"] == "declined"), len(rows)
        ),
        "open_overdue_at_period_end": sorted(
            str(row["code"])
            for row in rows
            if row["status"] in ("submitted", "approved")
            and (needed := date_of(row.get("needed_on"))) is not None
            and needed < end
        ),
        "largest_estimate": (
            {
                "requisition": largest["code"],
                "estimated_cost_cents": _int(largest, "estimated_cost_cents"),
                "share_bp": ratio_bp_or_none(_int(largest, "estimated_cost_cents"), total_estimate),
            }
            if largest is not None
            else None
        ),
    }


def order_cells(orders: list[Record], lines: list[Record], end: date) -> dict[str, object]:
    """Orders placed in the period with line fulfilment as it stands."""
    order_codes = {str(row["code"]) for row in orders}
    cohort_lines = [row for row in lines if str(row["purchase_order"]) in order_codes]
    ordered_units = sum(_int(row, "units") for row in cohort_lines)
    received_units = sum(_int(row, "received_units") for row in cohort_lines)
    order_value = sum(_int(row, "units") * _int(row, "unit_price_cents") for row in cohort_lines)
    received_value = sum(
        _int(row, "received_units") * _int(row, "unit_price_cents") for row in cohort_lines
    )
    leads = [
        lead
        for row in orders
        if (lead := _days_between(row, "ordered_on", row, "expected_on")) is not None
    ]
    by_vendor = {
        vendor: {
            "orders": len(group),
            "received": sum(1 for row in group if row["status"] == "received"),
            "cancelled": sum(1 for row in group if row["status"] == "cancelled"),
        }
        for vendor, group in sorted(grouped_by(orders, "vendor").items())
    }
    return {
        "orders": len(orders),
        "by_status": count_by(orders, "status"),
        "by_vendor": by_vendor,
        "expected_lead_days": distribution(leads),
        "lines": len(cohort_lines),
        "complete_lines": sum(1 for row in cohort_lines if row["status"] == "complete"),
        "ordered_units": ordered_units,
        "received_units": received_units,
        "unit_fulfilment_bp": ratio_bp_or_none(received_units, ordered_units),
        "order_value_cents": order_value,
        "received_value_cents": received_value,
        "value_fulfilment_bp": ratio_bp_or_none(received_value, order_value),
        "overdue_open_orders": sorted(
            str(row["code"])
            for row in orders
            if row["status"] in ("draft", "approved")
            and (expected := date_of(row.get("expected_on"))) is not None
            and expected < end
        ),
    }


def receipt_cells(
    receipts: list[Record],
    lines: dict[str, Record],
    orders: dict[str, Record],
) -> dict[str, object]:
    """Goods receipts in the period, valued through their order lines."""
    valued: list[tuple[Record, Record, Record]] = []
    for receipt in receipts:
        line = lines.get(str(receipt["purchase_line"]))
        if line is None:
            continue
        order = orders.get(str(line["purchase_order"]))
        if order is not None:
            valued.append((receipt, line, order))
    units = sum(_int(receipt, "units") for receipt, _line, _order in valued)
    value = sum(
        _int(receipt, "units") * _int(line, "unit_price_cents") for receipt, line, _order in valued
    )
    order_lags = [
        lag
        for receipt, _line, order in valued
        if (lag := _days_between(order, "ordered_on", receipt, "received_on")) is not None
    ]
    expected_lags = [
        lag
        for receipt, _line, order in valued
        if (lag := _days_between(order, "expected_on", receipt, "received_on")) is not None
    ]
    by_vendor: dict[str, dict[str, int]] = {}
    for receipt, line, order in valued:
        cell = by_vendor.setdefault(
            str(order["vendor"]), {"receipts": 0, "units": 0, "value_cents": 0}
        )
        cell["receipts"] += 1
        cell["units"] += _int(receipt, "units")
        cell["value_cents"] += _int(receipt, "units") * _int(line, "unit_price_cents")
    return {
        "receipts": len(receipts),
        "valued_receipts": len(valued),
        "units": units,
        "value_cents": value,
        "order_to_receipt_days": distribution(order_lags),
        "expected_to_receipt_days": distribution(expected_lags),
        "late_receipts": sum(1 for lag in expected_lags if lag > 0),
        "lot_reference_stated": sum(1 for receipt in receipts if receipt.get("lot_reference")),
        "lot_reference_bp": ratio_bp_or_none(
            sum(1 for receipt in receipts if receipt.get("lot_reference")), len(receipts)
        ),
        "by_vendor": dict(sorted(by_vendor.items())),
    }


def claim_cells(
    claims: list[Record], orders: dict[str, Record], order_value_cents: int
) -> dict[str, object]:
    """Supplier claims in the period with recovery and order lag."""
    claimed = sum(_int(row, "claim_amount_cents") for row in claims)
    recovered = sum(_int(row, "recovered_cents") for row in claims)
    lags = [
        lag
        for row in claims
        if (order := orders.get(str(row.get("purchase_order") or ""))) is not None
        and (lag := _days_between(order, "ordered_on", row, "claimed_on")) is not None
    ]
    by_kind = {
        kind: {
            "claims": len(group),
            "claimed_cents": sum(_int(row, "claim_amount_cents") for row in group),
            "recovered_cents": sum(_int(row, "recovered_cents") for row in group),
            "recovery_bp": ratio_bp_or_none(
                sum(_int(row, "recovered_cents") for row in group),
                sum(_int(row, "claim_amount_cents") for row in group),
            ),
        }
        for kind, group in sorted(grouped_by(claims, "kind").items())
    }
    return {
        "claims": len(claims),
        "by_status": count_by(claims, "status"),
        "by_kind": by_kind,
        "by_vendor": count_by(claims, "vendor"),
        "claimed_cents": claimed,
        "recovered_cents": recovered,
        "unrecovered_cents": claimed - recovered,
        "recovery_bp": ratio_bp_or_none(recovered, claimed),
        "claimed_share_of_order_value_bp": ratio_bp_or_none(claimed, order_value_cents),
        "order_to_claim_days": distribution(lags),
        "open_claimed_cents": sum(
            _int(row, "claim_amount_cents") for row in claims if row["status"] == "open"
        ),
    }
