"""Procurement cycle: requisition to order to receipt to claim.

The requisition pipeline is an as-of ageing list, claims state
recovery alone, and the supplier scorecard judges orders. None
states the buying cycle as it moved in a period: what was
asked for, what was ordered, what arrived, and what had to be
claimed back, each dated by its own recorded date. A
requisition carries no order link, so requisitions ordered and
orders placed stand beside each other as counts and values,
never joined into a conversion the records do not support.

Receipts are valued through their purchase line price and
joined to the order for vendor and lag. Claims join their
order for lag and stand against the period order value.
No requisition decision date, claim settlement date, or
receipt quality result is recorded: those figures are
``None`` with basis.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_procurement_sections import (
    claim_cells,
    order_cells,
    receipt_cells,
    requisition_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period, ratio_bp_or_none
from creamline.units import int_value, period_bounds, previous_period

_PROCUREMENT_CYCLE_BASIS = {
    "requisitions": "submitted in the period; lead is needed less "
    "submitted, outcome is status as it stands",
    "orders": "ordered in the period; line fulfilment is received "
    "units as they stand, whenever the receipts were recorded",
    "receipts": "received in the period, valued at purchase line "
    "price, lag from order and expected dates",
    "claims": "claimed in the period; recovery is recovered over "
    "claimed, lag from the joined order date",
    "cycle": "stage counts and values beside each other; no "
    "requisition-to-order link is recorded or claimed",
    "previous": "the same stage derivations over the previous period; deltas current less previous",
}

_PROCUREMENT_CYCLE_GAPS = {
    "requisition_order_link": None,
    "requisition_decided_on": None,
    "claim_settled_on": None,
    "receipt_quality_result": None,
}


def _stage_rows(
    requisitions: list[Record],
    orders: list[Record],
    receipts: list[Record],
    claims: list[Record],
    period: str,
) -> tuple[list[Record], list[Record], list[Record], list[Record]]:
    return (
        in_period(requisitions, "submitted_on", period),
        in_period(orders, "ordered_on", period),
        [row for row in in_period(receipts, "received_on", period) if row["status"] == "recorded"],
        in_period(claims, "claimed_on", period),
    )


def _headline(
    requisitions: list[Record],
    orders: list[Record],
    lines: list[Record],
    receipts: list[Record],
    claims: list[Record],
    period: str,
) -> dict[str, int]:
    """Stage counts and values for one period."""
    _procurement_cycle_start, procurement_cycle_end = period_bounds(period)
    period_requisitions, period_orders, period_receipts, period_claims = _stage_rows(
        requisitions, orders, receipts, claims, period
    )
    order_section = order_cells(period_orders, lines, procurement_cycle_end)
    return {
        "requisitions": len(period_requisitions),
        "estimated_cost_cents": sum(
            int(row["estimated_cost_cents"] or 0) for row in period_requisitions
        ),
        "orders": len(period_orders),
        "order_value_cents": int_value(order_section["order_value_cents"]),
        "receipts": len(period_receipts),
        "claims": len(period_claims),
        "claimed_cents": sum(int(row["claim_amount_cents"] or 0) for row in period_claims),
    }


def procurement_cycle_report(store: Store, period: str) -> dict[str, object]:
    """Requisition, order, receipt, and claim flow for one period."""
    _procurement_cycle_start, procurement_cycle_end = period_bounds(period)
    requisitions = store.all_records("purchase_requisition")
    orders = store.all_records("purchase_order")
    lines = store.all_records("purchase_line")
    receipts = store.all_records("goods_receipt")
    claims = store.all_records("supplier_claim")
    period_requisitions, period_orders, period_receipts, period_claims = _stage_rows(
        requisitions, orders, receipts, claims, period
    )
    lines_by_code = {str(row["code"]): row for row in lines}
    orders_by_code = {str(row["code"]): row for row in orders}
    requisition_section = requisition_cells(period_requisitions, procurement_cycle_end)
    order_section = order_cells(period_orders, lines, procurement_cycle_end)
    receipt_section = receipt_cells(period_receipts, lines_by_code, orders_by_code)
    claim_section = claim_cells(
        period_claims, orders_by_code, int(str(order_section["order_value_cents"]))
    )
    headline = _headline(requisitions, orders, lines, receipts, claims, period)
    previous = _headline(requisitions, orders, lines, receipts, claims, previous_period(period))
    cycle_previous = previous_section(period, previous,
        order_value_delta_cents=headline["order_value_cents"] - previous["order_value_cents"],
        claimed_delta_cents=headline["claimed_cents"] - previous["claimed_cents"])  # fmt: skip
    cycle_sections: dict[str, object] = {
        "requisitions": requisition_section,
        "orders": order_section,
        "receipts": receipt_section,
        "claims": claim_section,
        "cycle": {
            "requisitions_submitted": len(period_requisitions),
            "requisitions_ordered": sum(
                1 for row in period_requisitions if row["status"] == "ordered"
            ),
            "orders_placed": len(period_orders),
            "estimated_cost_cents": requisition_section["estimated_cost_cents"],
            "order_value_cents": int_value(order_section["order_value_cents"]),
            "order_value_share_of_estimate_bp": ratio_bp_or_none(
                int(str(order_section["order_value_cents"])),
                int(str(requisition_section["estimated_cost_cents"])),
            ),
            "receipt_value_cents": receipt_section["value_cents"],
            "receipt_share_of_order_value_bp": ratio_bp_or_none(
                int(str(receipt_section["value_cents"])),
                int(str(order_section["order_value_cents"])),
            ),
            "claimed_cents": claim_section["claimed_cents"],
            "recovered_cents": claim_section["recovered_cents"],
        },
        "previous": cycle_previous,
    }
    return analytics_report(
        period, _PROCUREMENT_CYCLE_BASIS, cycle_sections, gaps=dict(_PROCUREMENT_CYCLE_GAPS)
    )
