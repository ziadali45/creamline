"""Retail operations: price labels, returns, wastage, click-collect."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_retail_ops import (
    click_collect_report,
    returns_wastage_report,
    shop_floor_report,
)

seed_label = seeder(
    "price_label",
    {
        "product_name": "cheddar 250g",
        "price_cents": 850,
        "effective_from": "2026-06-01",
        "effective_to": "2026-06-30",
    },
    code="label-cheddar",
)
seed_transfer = seeder(
    "stock_transfer",
    {
        "from_location": "cold store",
        "to_location": "shop",
        "product_name": "cheddar 250g",
        "units": 40,
        "transferred_on": "2026-06-02",
    },
    code="transfer-1",
)
seed_return = seeder(
    "customer_return",
    {
        "product_name": "brie 200g",
        "returned_on": "2026-06-10",
        "units": 2,
        "refund_cents": 1400,
        "reason": "quality",
        "condition": "quarantine",
    },
    code="return-1",
)
seed_wastage = seeder(
    "shop_wastage",
    {
        "product_name": "yoghurt 500g",
        "wasted_on": "2026-06-11",
        "units": 12,
        "unit_cost_cents": 180,
        "reason": "expired",
    },
    code="waste-1",
)
seed_collect = seeder(
    "click_collect_order",
    {
        "customer_name": "Deli Co",
        "ordered_on": "2026-06-05",
        "collect_on": "2026-06-07",
        "total_cents": 4200,
        "units": 6,
    },
    code="collect-1",
)


def test_one_active_label_per_product(seeded: SeedStore) -> None:
    seed_label(seeded)
    with refuses("price_label_already_active"):
        seed_label(seeded, "label-cheddar-2", price_cents=900)
    seed_label(seeded, "label-brie", product_name="brie 200g", price_cents=700)
    seeded.move("price_label", "label-cheddar", "superseded")
    seed_label(seeded, "label-cheddar-2", price_cents=900, effective_from="2026-06-15")
    report = shop_floor_report(seeded, date(2026, 6, 25))
    assert report["active_labels"] == 2
    assert {row["label"] for row in report["labels_expiring_soon"]} == {
        "label-brie",
        "label-cheddar-2",
    }


def test_transfer_locations_and_stuck_reporting(seeded: SeedStore) -> None:
    with refuses("stock_transfer_same_location"):
        seed_transfer(seeded, to_location="Cold Store")
    seed_transfer(seeded)
    fresh = shop_floor_report(seeded, date(2026, 6, 5))
    assert fresh["in_transit"] == 1
    assert fresh["stuck_transfers"] == []
    stale = shop_floor_report(seeded, date(2026, 6, 20))
    assert stale["stuck_transfers"][0]["days_in_transit"] == 18
    seeded.move("stock_transfer", "transfer-1", "received")
    assert shop_floor_report(seeded, date(2026, 6, 20))["in_transit"] == 0


def test_quality_return_never_resalable_and_values(seeded: SeedStore) -> None:
    with refuses("customer_return_quality_resalable"):
        seed_return(seeded, condition="resalable")
    seed_return(seeded)
    seed_return(
        seeded,
        "return-2",
        product_name="cheddar 250g",
        returned_on="2026-06-12",
        units=1,
        refund_cents=850,
        reason="changed_mind",
        condition="resalable",
    )
    seed_wastage(seeded)
    seed_wastage(
        seeded,
        "waste-2",
        product_name="brie 200g",
        wasted_on="2026-06-12",
        units=3,
        unit_cost_cents=400,
        reason="damaged",
    )
    report = returns_wastage_report(seeded, "2026-06")
    assert report["refund_cents"] == 2250
    assert report["refund_by_reason"] == {"quality": 1400, "changed_mind": 850}
    assert report["quarantined"] == 1
    assert report["wastage_cents"] == 12 * 180 + 3 * 400
    assert report["products"][0]["product_name"] == "brie 200g"
    assert returns_wastage_report(seeded, "2026-07")["returns"] == 0


def test_click_collect_fulfilment_and_no_show(seeded: SeedStore) -> None:
    with refuses("click_collect_before_order"):
        seed_collect(seeded, collect_on="2026-06-01")
    seed_collect(seeded)
    seeded.move("click_collect_order", "collect-1", "ready")
    seeded.move("click_collect_order", "collect-1", "collected")
    seed_collect(
        seeded,
        "collect-2",
        customer_name="Cafe Co",
        ordered_on="2026-06-06",
        collect_on="2026-06-09",
        total_cents=1800,
        units=2,
    )
    seeded.move("click_collect_order", "collect-2", "ready")
    seeded.move("click_collect_order", "collect-2", "no_show")
    seed_collect(seeded, "collect-3", ordered_on="2026-06-20", collect_on="2026-06-22")
    report = click_collect_report(seeded, "2026-06")
    assert report["orders"] == 3
    assert report["collected_cents"] == 4200
    assert report["no_show_cents"] == 1800
    assert report["no_show_bp"] == 5000
    assert report["average_lead_days"] == 2
    assert report["open_value_cents"] == 4200


def test_retail_ops_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail.add(
        "price-label",
        "label-cheddar",
        product_name="cheddar 250g",
        price_cents=850,
        effective_from="2026-06-01",
        effective_to="2026-06-30",
    )
    retail.add(
        "customer-return",
        "return-1",
        product_name="brie 200g",
        returned_on="2026-06-10",
        units=2,
        refund_cents=1400,
        reason="quality",
        condition="quarantine",
    )
    report = retail.json("returns-wastage", "2026-06")
    assert report["refund_cents"] == 1400
    floor = retail.json("shop-floor", on="2026-06-25")
    assert floor["active_labels"] == 1
    collect = retail.json("click-collect", "2026-06")
    assert collect["orders"] == 0
