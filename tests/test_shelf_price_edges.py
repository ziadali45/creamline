"""Shelf-price edges: empty period, August variance, and the command."""

from __future__ import annotations

from conftest import Cli, SeedStore, section

from creamline.domain_shelf_price import shelf_price_report


def test_shelf_price_empty_period(seeded: SeedStore) -> None:
    empty_result = shelf_price_report(seeded, "2026-06")
    labels = section(empty_result, "labels")
    assert labels["labels"] == 0
    assert labels["active_products"] == 0
    assert section(labels, "price_cents")["mean"] is None
    agreement = section(empty_result, "agreement")
    assert agreement["compared_products"] == 0
    assert agreement["matched_bp"] is None
    assert agreement["absolute_delta_cents"] == 0
    promotions = section(empty_result, "promotions")
    assert promotions["promotions"] == 0
    assert promotions["deepest_discount_bp"] is None
    transfers = section(empty_result, "transfers")
    assert transfers["transfers"] == 0
    assert transfers["cancelled_bp"] is None
    assert transfers["net_units_by_location"] == {}
    till = section(empty_result, "till_side")
    assert till["sales_units"] == 0
    assert till["refund_per_returned_unit_cents"] is None
    cycle = section(empty_result, "cycle")
    assert cycle["sales_per_active_product_x100"] is None
    assert cycle["refund_bp_of_sales_value"] is None
    previous = section(empty_result, "previous")
    assert previous["labels_starting"] == 0
    assert previous["sales_delta"] == 0
    gaps = section(empty_result, "gaps")
    assert gaps["label_printing_cost_cents"] is None
    assert gaps["footfall"] is None


def _august_scenario(seeded: SeedStore) -> None:
    seeded.make("price_label", "label-yoghurt", product_name="Yoghurt 500g", price_cents=450,
        effective_from="2026-08-01", effective_to="2026-08-31")  # fmt: skip
    seeded.make("price_label", "label-butter", product_name="Butter 250g", price_cents=0,
        effective_from="2026-08-05", effective_to="2026-08-20")  # fmt: skip
    seeded.make("price_entry", "entry-yoghurt", product_name="Yoghurt 500g", channel="retail",
        price_cents=475, effective_from="2026-07-15")  # fmt: skip
    seeded.move("price_entry", "entry-yoghurt", "active")
    seeded.make("price_entry", "entry-yoghurt-new", product_name="Yoghurt 500g",
        channel="retail", price_cents=450, effective_from="2026-08-10")  # fmt: skip
    seeded.move("price_entry", "entry-yoghurt-new", "active")
    seeded.make("shop_promotion", "promo-yoghurt", name="Yoghurt days",
        product_name="Yoghurt 500g", starts_on="2026-08-20", ends_on="2026-09-05",
        discount_bp=2500, minimum_spend_cents=1000)  # fmt: skip
    seeded.move("shop_promotion", "promo-yoghurt", "active")
    seeded.make("stock_transfer", "move-aug-1", from_location="cold-store", to_location="shop",
        product_name="Yoghurt 500g", units=30, transferred_on="2026-08-02")  # fmt: skip
    seeded.move("stock_transfer", "move-aug-1", "received")
    seeded.make("stock_transfer", "move-aug-2", from_location="shop", to_location="cold-store",
        product_name="Butter 250g", units=8, transferred_on="2026-08-29")  # fmt: skip
    seeded.make("market_stall", "stall-aug", name="Sunday pitch", market_day="sunday",
        pitch_fee_cents=1800)  # fmt: skip
    seeded.make(
        "market_sale",
        "sale-aug-1",
        stall="stall-aug",
        sold_on="2026-08-09",
        product_name="Yoghurt 500g",
        units=10,
        unit_price_cents=500,
        payment_method="card",
    )
    seeded.make(
        "market_sale",
        "sale-aug-2",
        stall="stall-aug",
        sold_on="2026-08-16",
        product_name="Butter 250g",
        units=4,
        unit_price_cents=300,
        payment_method="cash",
    )
    seeded.make("customer_return", "return-aug", product_name="Yoghurt 500g",
        returned_on="2026-08-10", units=1, refund_cents=500, reason="damaged",
        condition="disposed")  # fmt: skip
    seeded.make("shop_wastage", "waste-aug", product_name="Yoghurt 500g", wasted_on="2026-08-31",
        units=2, unit_cost_cents=200, reason="spoiled")  # fmt: skip


def test_shelf_price_august_latest_entry_wins(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    august_result = shelf_price_report(seeded, "2026-08")
    labels = section(august_result, "labels")
    assert labels["labels"] == 2
    assert labels["active_products"] == 2
    assert labels["zero_price_codes"] == ["label-butter"]
    assert labels["stale_active_codes"] == ["label-butter"]
    agreement = section(august_result, "agreement")
    assert agreement["retail_entries"] == 1
    assert agreement["compared_products"] == 1
    assert agreement["matched_products"] == ["Yoghurt 500g"]
    assert agreement["entry_without_label_products"] == []
    assert agreement["label_without_entry_products"] == ["Butter 250g"]
    promotions = section(august_result, "promotions")
    assert promotions["promotions"] == 1
    overlap = section(promotions, "overlap_days_in_period")
    assert overlap["total"] == 12
    effective = section(promotions, "effective_price_cents")
    assert effective["total"] == 337
    transfers = section(august_result, "transfers")
    assert transfers["units_moved"] == 38
    assert transfers["units_in_transit"] == 8
    net = section(transfers, "net_units_by_location")
    assert net["cold-store"] == -22
    assert net["shop"] == 22
    assert transfers["stuck_transfer_codes"] == []
    till = section(august_result, "till_side")
    assert till["sales_units"] == 14
    assert till["sales_value_cents"] == 6200
    assert till["sales_above_label"] == 2
    assert till["sales_at_label"] == 0
    assert till["label_value_of_priced_sales_cents"] == 4500
    assert till["sales_minus_label_value_cents"] == 1700
    assert till["refund_per_returned_unit_cents"] == 500
    assert till["wastage_at_label_cents"] == 900
    products = section(august_result, "products")
    assert section(products, "Yoghurt 500g")["average_minus_label_cents"] == 50
    assert section(products, "Butter 250g")["average_sale_price_cents"] == 300
    cycle = section(august_result, "cycle")
    assert cycle["sales_per_active_product_x100"] == 700
    assert cycle["refund_bp_of_sales_value"] == 806
    previous = section(august_result, "previous")
    assert previous["period"] == "2026-07"
    assert previous["labels_starting"] == 0
    assert previous["sales_units"] == 0


def test_shelf_price_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    report = retail.json("shelf-price", "2026-06")
    assert report["period"] == "2026-06"
    assert report["labels"]["labels"] == 0
    assert report["agreement"]["compared_products"] == 0
    assert report["gaps"]["shelf_units_on_hand"] is None
    text = retail.ok("shelf-price", "2026-06").out
    assert "shelf_units_on_hand" in text


def test_shelf_price_august_distributions(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    august_result = shelf_price_report(seeded, "2026-08")
    labels = section(august_result, "labels")
    assert labels["labels_by_status"] == {"active": 2}
    assert labels["products_labelled"] == 2
    assert labels["expiring_in_period_codes"] == ["label-butter", "label-yoghurt"]
    price_dist = section(labels, "price_cents")
    assert price_dist["count"] == 2
    assert price_dist["total"] == 450
    assert price_dist["min"] == 0
    assert price_dist["max"] == 450
    window_dist = section(labels, "window_days")
    assert window_dist["min"] == 16
    assert window_dist["max"] == 31
    promotions = section(august_result, "promotions")
    assert promotions["whole_shop_promotions"] == 0
    assert promotions["product_promotions"] == 1
    assert promotions["deepest_discount_bp"] == 2500
    promo_products = section(august_result, "promotion_products")
    assert section(promo_products, "Yoghurt 500g")["promotions"] == 1
    assert section(promo_products, "Yoghurt 500g")["label_price_cents"] == 450
    assert section(promo_products, "Yoghurt 500g")["effective_price_cents"] == 337
    assert section(promo_products, "Yoghurt 500g")["minimum_spend_cents"] == 1000
    transfers = section(august_result, "transfers")
    assert transfers["transfers_by_status"] == {"dispatched": 1, "received": 1}
    assert transfers["units_received"] == 30
    assert transfers["units_cancelled"] == 0
    assert transfers["cancelled_bp"] == 0
    routes = section(august_result, "transfer_routes")
    assert section(routes, "cold-store>shop")["received_bp"] == 10000
    assert section(routes, "shop>cold-store")["units_in_transit"] == 8
    till = section(august_result, "till_side")
    assert till["market_sales"] == 2
    assert till["sales_below_label"] == 0
    assert till["sales_without_label_products"] == []
    assert till["returns_by_reason"] == {"damaged": 1}
    assert till["wastage_units"] == 2
    assert till["wastage_cost_cents"] == 400
    assert till["wastage_by_reason"] == {"spoiled": 1}
    cycle = section(august_result, "cycle")
    assert cycle["active_products"] == 2
    assert cycle["compared_products"] == 1
    assert cycle["matched_bp"] == 10000
    assert cycle["units_transferred"] == 38


def test_shelf_price_september_promotion_tail(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    september_result = shelf_price_report(seeded, "2026-09")
    labels = section(september_result, "labels")
    assert labels["labels"] == 0
    assert labels["active_products"] == 0
    agreement = section(september_result, "agreement")
    assert agreement["compared_products"] == 0
    assert agreement["entry_without_label_products"] == ["Yoghurt 500g"]
    promotions = section(september_result, "promotions")
    assert promotions["promotions"] == 1
    overlap = section(promotions, "overlap_days_in_period")
    assert overlap["total"] == 5
    assert promotions["promotion_without_label_codes"] == ["promo-yoghurt"]
    transfers = section(september_result, "transfers")
    assert transfers["transfers"] == 0
    till = section(september_result, "till_side")
    assert till["sales_units"] == 0
    assert till["sales_without_label_products"] == []
    previous = section(september_result, "previous")
    assert previous["period"] == "2026-08"
    assert previous["labels_starting"] == 2
    assert previous["units_transferred"] == 38
    assert previous["sales_units"] == 14
    assert previous["labels_delta"] == -2
    assert previous["sales_delta"] == -14
    cycle = section(september_result, "cycle")
    assert cycle["sales_units"] == 0
    assert cycle["units_transferred"] == 0


def test_shelf_price_august_cycle_channels(seeded: SeedStore) -> None:
    _august_scenario(seeded)
    august_result = shelf_price_report(seeded, "2026-08")
    cycle = section(august_result, "cycle")
    channels = section(cycle, "entry_channels")
    assert channels["retail"] == 2
    assert set(channels) == {"retail"}
    agreement = section(august_result, "agreement")
    assert agreement["products_with_entry"] == 1
    assert agreement["absolute_delta_cents"] == 0
    deltas = section(agreement, "delta_by_product_cents")
    assert deltas == {"Yoghurt 500g": 0}
    labels = section(august_result, "labels")
    per_product = section(labels, "labels_per_product")
    assert per_product["count"] == 2
    assert per_product["total"] == 2
    transfers = section(august_result, "transfers")
    units_by_product = section(transfers, "units_by_product")
    assert units_by_product["Yoghurt 500g"] == 30
    assert units_by_product["Butter 250g"] == 8
    per_transfer = section(transfers, "units_per_transfer")
    assert per_transfer["total"] == 38
    assert per_transfer["min"] == 8
    assert per_transfer["max"] == 30
    till = section(august_result, "till_side")
    assert till["returns"] == 1
    assert till["returned_units"] == 1
    assert till["refund_cents"] == 500
    assert till["returns_by_condition"] == {"disposed": 1}
    products = section(august_result, "products")
    assert section(products, "Yoghurt 500g")["units_transferred"] == 30
    assert section(products, "Butter 250g")["units_transferred"] == 8
    assert section(products, "Butter 250g")["label_price_cents"] == 0
