"""Procurement cycle: exact June stage figures."""

from __future__ import annotations

from conftest import ADMIN, SeedStore, dist, section
from test_procurement import seed_line, seed_order, seed_receipt
from test_procurement_depth import seed_claim, seed_requisition

from creamline.domain_procurement_cycle import procurement_cycle_report


def _june_cycle(seeded: SeedStore) -> None:
    requisitions = [
        ("req-1", "mia", "2026-06-01", "2026-06-10", "high", 45_000, "ordered"),
        ("req-2", "tom", "2026-06-03", "2026-06-20", "normal", 30_000, "approved"),
        ("req-3", "mia", "2026-06-05", "2026-06-12", "critical", 60_000, "declined"),
        ("req-4", "quinn", "2026-06-10", "2026-07-15", "low", 20_000, "submitted"),
        ("req-5", "tom", "2026-06-15", "2026-06-22", "high", 25_000, "ordered"),
        ("req-may", "mia", "2026-05-20", "2026-05-27", "normal", 10_000, "ordered"),
    ]
    for code, requester, submitted, needed, urgency, estimate, target in requisitions:
        seed_requisition(
            seeded,
            code,
            requested_by=requester,
            submitted_on=submitted,
            needed_on=needed,
            urgency=urgency,
            estimated_cost_cents=estimate,
            description=f"Request {code}",
        )
        if target in ("approved", "ordered"):
            seeded.move("purchase_requisition", code, "approved", actor=ADMIN)
        if target == "ordered":
            seeded.move("purchase_requisition", code, "ordered")
        if target == "declined":
            seeded.move("purchase_requisition", code, "declined", actor=ADMIN)
    seeded.make("vendor", "pack-co", name="Pack Co", supplies="packaging")
    orders = [
        ("po-1", "culture-co", "2026-06-01", "2026-06-08", "approved"),
        ("po-2", "pack-co", "2026-06-04", "2026-06-11", "approved"),
        ("po-3", "culture-co", "2026-06-12", "2026-06-19", "draft"),
        ("po-4", "pack-co", "2026-06-20", "2026-06-27", "cancelled"),
        ("po-may", "culture-co", "2026-05-10", "2026-05-17", "approved"),
    ]
    for code, vendor, ordered, expected, _target in orders:
        seed_order(seeded, code, vendor=vendor, ordered_on=ordered, expected_on=expected)
    lines = [
        ("line-1", "po-1", 100, 250),
        ("line-2", "po-1", 40, 500),
        ("line-3", "po-2", 200, 100),
        ("line-4", "po-3", 10, 1000),
        ("line-5", "po-4", 5, 2000),
        ("line-may", "po-may", 20, 250),
    ]
    for code, order, units, price in lines:
        seed_line(
            seeded,
            code,
            purchase_order=order,
            units=units,
            unit_price_cents=price,
            description=f"Line {code}",
        )
    for code, _vendor, _ordered, _expected, target in orders:
        if target in ("approved", "received"):
            seeded.move("purchase_order", code, "approved", actor=ADMIN)
        if target == "cancelled":
            seeded.move("purchase_order", code, "cancelled", actor=ADMIN)
    receipts = [
        ("gr-1", "line-1", "2026-06-05", 60, "LOT-1"),
        ("gr-2", "line-1", "2026-06-09", 40, None),
        ("gr-3", "line-2", "2026-06-10", 25, "LOT-2"),
        ("gr-4", "line-3", "2026-06-15", 50, "LOT-3"),
        ("gr-may", "line-may", "2026-05-15", 20, "LOT-MAY"),
    ]
    for code, line, received, units, lot in receipts:
        seed_receipt(
            seeded,
            code,
            purchase_line=line,
            received_on=received,
            units=units,
            lot_reference=lot,
        )
    claims = [
        ("claim-1", "culture-co", "po-1", "2026-06-12", "short_delivery", 5000, 5000, "settled"),
        ("claim-2", "pack-co", "po-2", "2026-06-18", "damaged", 3000, 1000, "open"),
        ("claim-3", "culture-co", "po-1", "2026-06-25", "pricing", 2000, 0, "rejected"),
        ("claim-may", "culture-co", "po-may", "2026-05-20", "late", 1000, 500, "settled"),
    ]
    for code, vendor, order, claimed, kind, amount, recovered, target in claims:
        seed_claim(
            seeded,
            code,
            vendor=vendor,
            purchase_order=order,
            claimed_on=claimed,
            kind=kind,
            claim_amount_cents=amount,
            recovered_cents=recovered,
        )
        if target != "open":
            seeded.move("supplier_claim", code, target)


def test_requisition_stage_figures(seeded: SeedStore) -> None:
    _june_cycle(seeded)
    requisitions = section(procurement_cycle_report(seeded, "2026-06"), "requisitions")
    assert requisitions["requisitions"] == 5
    assert requisitions["by_status"] == {
        "ordered": 2,
        "approved": 1,
        "declined": 1,
        "submitted": 1,
    }
    assert requisitions["by_requester"] == {"mia": 2, "tom": 2, "quinn": 1}
    assert requisitions["estimated_cost_cents"] == 180_000
    assert requisitions["estimate_distribution_cents"] == dist(
        5, 180_000, 36_000, 30_000, 20_000, 60_000
    )
    assert requisitions["lead_days"] == dist(5, 75, 15, 9, 7, 35)
    assert requisitions["needed_within_7d"] == 2
    assert requisitions["ordered_bp"] == 4000
    assert requisitions["declined_bp"] == 2000
    assert requisitions["open_overdue_at_period_end"] == ["req-2"]
    assert requisitions["largest_estimate"] == {
        "requisition": "req-3",
        "estimated_cost_cents": 60_000,
        "share_bp": 3333,
    }
    by_urgency = requisitions["by_urgency"]
    assert isinstance(by_urgency, dict)
    assert by_urgency["high"] == {
        "requisitions": 2,
        "estimated_cost_cents": 70_000,
        "ordered": 2,
    }


def test_order_and_receipt_stage_figures(seeded: SeedStore) -> None:
    _june_cycle(seeded)
    procurement_cycle_result = procurement_cycle_report(seeded, "2026-06")
    orders = section(procurement_cycle_result, "orders")
    assert orders["orders"] == 4
    assert orders["by_status"] == {
        "approved": 2,
        "draft": 1,
        "cancelled": 1,
    }
    assert orders["expected_lead_days"] == dist(4, 28, 7, 7, 7, 7)
    assert orders["lines"] == 5
    assert orders["complete_lines"] == 1
    assert orders["ordered_units"] == 355
    assert orders["received_units"] == 175
    assert orders["unit_fulfilment_bp"] == 4930
    assert orders["order_value_cents"] == 85_000
    assert orders["received_value_cents"] == 42_500
    assert orders["value_fulfilment_bp"] == 5000
    assert orders["overdue_open_orders"] == ["po-1", "po-2", "po-3"]
    receipts = section(procurement_cycle_result, "receipts")
    assert receipts["receipts"] == 4
    assert receipts["units"] == 175
    assert receipts["value_cents"] == 42_500
    assert receipts["order_to_receipt_days"] == dist(4, 32, 8, 8, 4, 11)
    assert receipts["expected_to_receipt_days"] == dist(4, 4, 1, 1, -3, 4)
    assert receipts["late_receipts"] == 3
    assert receipts["lot_reference_bp"] == 7500
    assert receipts["by_vendor"]["culture-co"] == {
        "receipts": 3,
        "units": 125,
        "value_cents": 37_500,
    }


def test_claim_cycle_previous_and_gaps(seeded: SeedStore) -> None:
    _june_cycle(seeded)
    procurement_cycle_result = procurement_cycle_report(seeded, "2026-06")
    claims = section(procurement_cycle_result, "claims")
    assert claims["claims"] == 3
    assert claims["claimed_cents"] == 10_000
    assert claims["recovered_cents"] == 6000
    assert claims["unrecovered_cents"] == 4000
    assert claims["recovery_bp"] == 6000
    assert claims["claimed_share_of_order_value_bp"] == 1176
    assert claims["order_to_claim_days"] == dist(3, 49, 16, 14, 11, 24)
    assert claims["open_claimed_cents"] == 3000
    cycle = section(procurement_cycle_result, "cycle")
    assert cycle["requisitions_ordered"] == 2
    assert cycle["orders_placed"] == 4
    assert cycle["order_value_share_of_estimate_bp"] == 4722
    assert cycle["receipt_share_of_order_value_bp"] == 5000
    assert section(procurement_cycle_result, "previous") == {
        "period": "2026-05",
        "requisitions": 1,
        "estimated_cost_cents": 10_000,
        "orders": 1,
        "order_value_cents": 5000,
        "receipts": 1,
        "claims": 1,
        "claimed_cents": 1000,
        "order_value_delta_cents": 80_000,
        "claimed_delta_cents": 9000,
    }
    assert procurement_cycle_result["gaps"] == {
        "requisition_order_link": None,
        "requisition_decided_on": None,
        "claim_settled_on": None,
        "receipt_quality_result": None,
    }
