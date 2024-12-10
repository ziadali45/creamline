"""Procurement depth: pipeline ageing, claim recovery, shrinkage value."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seeder
from test_procurement import seed_line, seed_order, seed_receipt

from creamline.domain_procurement_depth import (
    claims_report,
    requisition_pipeline,
    stock_variance,
)
from creamline.domain_procurement_reports import contract_prices, vendor_performance

seed_requisition = seeder(
    "purchase_requisition",
    {
        "requested_by": "mia",
        "submitted_on": "2026-06-01",
        "needed_on": "2026-06-10",
        "description": "Rennet, 20 litres",
        "estimated_cost_cents": 45_000,
        "urgency": "high",
    },
    code="req-1",
)
seed_claim = seeder(
    "supplier_claim",
    {
        "vendor": "culture-co",
        "purchase_order": "po-1",
        "claimed_on": "2026-06-12",
        "kind": "short_delivery",
        "claim_amount_cents": 5_000,
        "recovered_cents": 5_000,
    },
    code="claim-1",
)
seed_count = seeder(
    "stock_count",
    {
        "counted_on": "2026-06-25",
        "location": "culture store",
        "item": "Mesophilic doses",
        "expected_units": 100,
        "counted_units": 92,
        "unit_cost_cents": 250,
    },
    code="count-1",
)
seed_price = seeder(
    "contract_price",
    {
        "vendor": "culture-co",
        "item": "Mesophilic culture doses",
        "unit_price_cents": 240,
        "starts_on": "2026-01-01",
        "ends_on": "2026-07-15",
        "minimum_units": 50,
    },
    code="price-1",
)


def test_requisition_pipeline_ageing_and_overdue(seeded: SeedStore) -> None:
    seed_requisition(seeded)
    seed_requisition(
        seeded,
        "req-2",
        submitted_on="2026-06-18",
        needed_on="2026-07-01",
        description="Wax for coating",
        estimated_cost_cents=12_000,
        urgency="low",
    )
    with refuses("requisition_dates"):
        seed_requisition(seeded, "req-bad", needed_on="2026-05-01")
    with refuses("segregation_of_duties"):
        seeded.move("purchase_requisition", "req-2", "approved", actor=MAKER)
    seeded.move("purchase_requisition", "req-2", "approved", actor=ADMIN)
    pipeline = requisition_pipeline(seeded, date(2026, 6, 20))
    assert pipeline["open_count"] == 2
    assert pipeline["awaiting_approval"] == 1
    assert pipeline["approved_not_ordered"] == 1
    assert pipeline["open_estimated_cost_cents"] == 57_000
    overdue = pipeline["overdue"]
    assert [row["code"] for row in overdue] == ["req-1"]  # type: ignore[union-attr]
    assert overdue[0]["days_overdue"] == 10  # type: ignore[index]
    assert pipeline["stale_submitted_over_14d"] == ["req-1"]
    seeded.move("purchase_requisition", "req-2", "ordered")
    assert requisition_pipeline(seeded, date(2026, 6, 20))["ordered_count"] == 1


def test_claims_recovery_by_vendor_and_kind(seeded: SeedStore) -> None:
    seed_order(seeded)
    seed_claim(seeded)
    seeded.move("supplier_claim", "claim-1", "settled")
    seed_claim(
        seeded,
        "claim-2",
        kind="damaged",
        claim_amount_cents=3_000,
        recovered_cents=1_500,
        claimed_on="2026-06-15",
    )
    with refuses("claim_over_recovered"):
        seed_claim(seeded, "claim-3", claim_amount_cents=100, recovered_cents=101)
    seeded.make("vendor", "pack-co", name="Pack Co", supplies="packaging")
    with refuses("claim_vendor_mismatch"):
        seed_claim(seeded, "claim-4", vendor="pack-co")
    report = claims_report(seeded, "2026-06")
    assert report["claims"] == 2
    assert report["claimed_cents"] == 8_000
    assert report["recovered_cents"] == 6_500
    assert report["recovery_rate_bp"] == 8125
    assert report["open_claims"] == 1
    assert report["open_claimed_cents"] == 3_000
    kinds = {row["kind"]: row for row in report["by_kind"]}  # type: ignore[union-attr]
    assert kinds["short_delivery"]["recovery_rate_bp"] == 10000
    assert kinds["damaged"]["recovery_rate_bp"] == 5000


def test_stock_variance_shrinkage_valued(seeded: SeedStore) -> None:
    seed_count(seeded)  # 8 doses short at 250c = 2000c shrinkage
    seed_count(
        seeded,
        "count-2",
        item="Rennet litres",
        expected_units=20,
        counted_units=21,
        unit_cost_cents=1_800,
        location="cold store",
    )
    seed_count(
        seeded,
        "count-3",
        item="Wax blocks",
        expected_units=40,
        counted_units=40,
        unit_cost_cents=600,
        location="dry store",
    )
    with refuses("segregation_of_duties"):
        seeded.move("stock_count", "count-1", "approved", actor=MAKER)
    seeded.move("stock_count", "count-1", "approved", actor=ADMIN)
    report = stock_variance(seeded, "2026-06")
    assert report["counts"] == 3
    assert report["exact_counts"] == 1
    assert report["shrinkage_value_cents"] == 2_000
    assert report["surplus_value_cents"] == 1_800
    # expected value 100x250 + 20x1800 + 40x600 = 85000; 2000/85000 = 235bp
    assert report["shrinkage_bp_of_expected"] == 235
    assert report["awaiting_approval"] == 2
    worst = report["rows"][0]  # type: ignore[index]
    assert worst["code"] == "count-1" and worst["variance_units"] == -8
    assert worst["accuracy_bp"] == 9200


def test_vendor_performance_and_contract_prices(seeded: SeedStore) -> None:
    seed_order(seeded)  # expected 2026-06-08
    seed_line(seeded)  # 100 units at 250c
    seeded.move("purchase_order", "po-1", "approved", actor=ADMIN)
    seed_receipt(seeded, "receipt-1", received_on="2026-06-05", units=60)
    seed_receipt(seeded, "receipt-2", received_on="2026-06-10", units=40)
    seed_claim(seeded, claim_amount_cents=2_500, recovered_cents=0)
    performance = vendor_performance(seeded, "2026-06")
    vendor = performance["vendors"][0]  # type: ignore[index]
    assert vendor["vendor"] == "culture-co"
    assert vendor["orders"] == 1
    assert vendor["spend_cents"] == 25_000
    assert vendor["receipts"] == 2
    assert vendor["on_time_bp"] == 5000  # one of two receipts by 2026-06-08
    assert vendor["claim_bp_of_spend"] == 1000
    seed_price(seeded)
    with refuses("contract_price_overlap"):
        seed_price(
            seeded, "price-2", unit_price_cents=235, starts_on="2026-07-01", ends_on="2026-12-31"
        )
    prices = contract_prices(seeded, date(2026, 6, 20))
    assert prices["active_count"] == 1
    assert [row["code"] for row in prices["expiring_within_30d"]] == ["price-1"]  # type: ignore[union-attr]
    seeded.move("contract_price", "price-1", "superseded")
    seed_price(
        seeded, "price-2", unit_price_cents=235, starts_on="2026-07-01", ends_on="2026-12-31"
    )
    assert contract_prices(seeded, date(2026, 6, 20))["active_count"] == 0


def test_procurement_depth_cli(cli_admin: Cli) -> None:
    procurement = cli_admin.group("procurement")
    procurement.ok(
        "purchase-requisition",
        "add",
        "--code",
        "req-cli",
        "--requested-by",
        "mia",
        "--submitted-on",
        "2026-06-01",
        "--needed-on",
        "2026-06-10",
        "--description",
        "Rennet",
        "--estimated-cost-cents",
        "45000",
        "--urgency",
        "critical",
        actor=MAKER,
    )
    pipeline = procurement.json("requisitions", "--on", "2026-06-20")
    assert pipeline["open_count"] == 1
    assert pipeline["overdue"][0]["days_overdue"] == 10
    assert procurement.json("claims", "2026-06")["claims"] == 0
    assert procurement.json("stock-variance", "2026-06")["counts"] == 0
    assert procurement.json("vendor-performance", "2026-06")["vendors"] == []
    assert procurement.json("contract-prices", "--on", "2026-06-20")["active_count"] == 0
