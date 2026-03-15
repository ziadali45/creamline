"""Procurement cycle through the procurement CLI command."""

from __future__ import annotations

from conftest import ADMIN, Cli


def test_procurement_cycle_command(cli_admin: Cli) -> None:
    procurement = cli_admin.group("procurement")
    procurement.add("vendor", "flow-co", name="Flow Co", supplies="cultures")
    procurement.add(
        "purchase-requisition",
        "req-flow",
        requested_by="mia",
        submitted_on="2026-06-02",
        needed_on="2026-06-09",
        description="Rennet",
        estimated_cost_cents=20000,
        urgency="high",
    )
    procurement.run("purchase-requisition", "transition", "req-flow", "approved", actor=ADMIN)
    procurement.run("purchase-requisition", "transition", "req-flow", "ordered")
    procurement.add(
        "purchase-order",
        "po-flow",
        vendor="flow-co",
        ordered_on="2026-06-03",
        expected_on="2026-06-10",
    )
    procurement.add(
        "purchase-line",
        "line-flow",
        purchase_order="po-flow",
        description="Rennet",
        units=10,
        unit_price_cents=1500,
    )
    procurement.run("purchase-order", "transition", "po-flow", "approved", actor=ADMIN)
    procurement.add(
        "goods-receipt",
        "gr-flow",
        purchase_line="line-flow",
        received_on="2026-06-09",
        units=10,
        lot_reference="LOT-FLOW",
    )
    procurement.add(
        "supplier-claim",
        "claim-flow",
        vendor="flow-co",
        purchase_order="po-flow",
        claimed_on="2026-06-15",
        kind="late",
        claim_amount_cents=1500,
        recovered_cents=1500,
    )
    report = procurement.json("procurement-cycle", "2026-06")
    assert report["period"] == "2026-06"
    assert report["requisitions"]["ordered_bp"] == 10000
    assert report["orders"]["order_value_cents"] == 15000
    assert report["orders"]["value_fulfilment_bp"] == 10000
    assert report["receipts"]["value_cents"] == 15000
    assert report["claims"]["recovery_bp"] == 10000
    assert report["cycle"]["order_value_share_of_estimate_bp"] == 7500
    assert report["gaps"]["requisition_order_link"] is None


def test_procurement_cycle_command_refuses_bad_period(cli_admin: Cli) -> None:
    result = cli_admin.run("procurement", "procurement-cycle", "2026-13", json_output=True)
    assert result.code != 0
    assert "invalid_period" in result.out + result.err
