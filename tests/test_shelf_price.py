"""Shelf-price integrity: exact label, agreement, and till figures."""

from __future__ import annotations

from conftest import SeedStore, section

from creamline.domain_shelf_price import shelf_price_report

_LABELS = (
    ("label-cheddar-old", "Cheddar 500g", 800, "2026-05-01", "2026-05-31", "superseded"),
    ("label-brie", "Soft Brie 200g", 620, "2026-05-15", "2026-06-15", "active"),
    ("label-cheddar", "Cheddar 500g", 850, "2026-06-01", "2026-06-30", "active"),
    ("label-blue", "Blue 250g", 950, "2026-06-05", "2026-06-20", "superseded"),
    ("label-gouda", "Gouda 400g", 700, "2026-06-10", "2026-07-10", "active"),
)
_ENTRIES = (
    ("entry-cheddar", "Cheddar 500g", "retail", 850, "2026-05-01"),
    ("entry-brie", "Soft Brie 200g", "retail", 600, "2026-06-01"),
    ("entry-gouda", "Gouda 400g", "retail", 720, "2026-06-01"),
    ("entry-feta", "Feta 200g", "retail", 500, "2026-06-01"),
    ("entry-cheddar-ws", "Cheddar 500g", "wholesale", 700, "2026-06-01"),
)
_PROMOTIONS = (
    ("promo-cheddar", "Cheddar week", "Cheddar 500g", "2026-06-10", "2026-06-20", 1000, 2000),
    ("promo-feta", "Feta launch", "Feta 200g", "2026-06-15", "2026-07-15", 2000, 0),
    ("promo-shop", "Summer shop", None, "2026-06-01", "2026-06-30", 500, 3000),
)
_TRANSFERS = (
    ("move-may", "store", "shop", "Cheddar 500g", 20, "2026-05-10", "received"),
    ("move-1", "store", "shop", "Cheddar 500g", 40, "2026-06-03", "received"),
    ("move-2", "shop", "market", "Soft Brie 200g", 15, "2026-06-20", "dispatched"),
    ("move-3", "market", "shop", "Gouda 400g", 5, "2026-06-25", "cancelled"),
    ("move-4", "store", "market", "Cheddar 500g", 10, "2026-06-28", "dispatched"),
)
_SALES = (
    ("sale-may", "2026-05-09", "Cheddar 500g", 5, 800, "cash"),
    ("sale-1", "2026-06-06", "Cheddar 500g", 12, 850, "card"),
    ("sale-2", "2026-06-06", "Soft Brie 200g", 6, 600, "cash"),
    ("sale-3", "2026-06-13", "Gouda 400g", 4, 700, "card"),
    ("sale-4", "2026-06-13", "Feta 200g", 3, 500, "cash"),
)


def _shelf_scenario(seeded: SeedStore) -> None:
    for code, product, price, first, last, status in _LABELS:
        seeded.make("price_label", code, product_name=product, price_cents=price,
            effective_from=first, effective_to=last)  # fmt: skip
        if status != "active":
            seeded.move("price_label", code, status)
    for code, product, channel, price, first in _ENTRIES:
        seeded.make("price_entry", code, product_name=product, channel=channel,
            price_cents=price, effective_from=first)  # fmt: skip
        seeded.move("price_entry", code, "active")
    for code, name, product, first, last, discount, minimum in _PROMOTIONS:
        seeded.make("shop_promotion", code, name=name, product_name=product, starts_on=first,
            ends_on=last, discount_bp=discount, minimum_spend_cents=minimum)  # fmt: skip
        if code != "promo-shop":
            seeded.move("shop_promotion", code, "active")
    for code, source, target, product, units, moved_on, status in _TRANSFERS:
        seeded.make("stock_transfer", code, from_location=source, to_location=target,
            product_name=product, units=units, transferred_on=moved_on)  # fmt: skip
        if status != "dispatched":
            seeded.move("stock_transfer", code, status)
    seeded.make("market_stall", "stall-1", name="Saturday pitch", market_day="saturday",
        pitch_fee_cents=2500)  # fmt: skip
    for code, sold_on, product, units, price, method in _SALES:
        seeded.make("market_sale", code, stall="stall-1", sold_on=sold_on, product_name=product,
            units=units, unit_price_cents=price, payment_method=method)  # fmt: skip
    seeded.make("customer_return", "return-1", product_name="Cheddar 500g",
        returned_on="2026-06-07", units=2, refund_cents=1700, reason="quality",
        condition="quarantine")  # fmt: skip
    seeded.make("customer_return", "return-2", product_name="Soft Brie 200g",
        returned_on="2026-06-08", units=1, refund_cents=620, reason="changed_mind",
        condition="resalable")  # fmt: skip
    seeded.make("shop_wastage", "waste-1", product_name="Soft Brie 200g", wasted_on="2026-06-16",
        units=3, unit_cost_cents=300, reason="expired")  # fmt: skip
    seeded.make("shop_wastage", "waste-2", product_name="Cheddar 500g", wasted_on="2026-06-17",
        units=1, unit_cost_cents=450, reason="damaged")  # fmt: skip


def test_shelf_price_labels_and_agreement(seeded: SeedStore) -> None:
    _shelf_scenario(seeded)
    shelf_result = shelf_price_report(seeded, "2026-06")
    labels = section(shelf_result, "labels")
    assert labels["labels"] == 4
    assert labels["labels_by_status"] == {"active": 3, "superseded": 1}
    assert labels["products_labelled"] == 4
    assert labels["active_products"] == 3
    assert labels["stale_active_codes"] == ["label-brie"]
    assert labels["expiring_in_period_codes"] == ["label-blue", "label-brie", "label-cheddar"]
    assert labels["zero_price_codes"] == []
    price_dist = section(labels, "active_price_cents")
    assert price_dist["count"] == 3
    assert price_dist["total"] == 2170
    assert price_dist["median"] == 700
    assert price_dist["min"] == 620
    assert price_dist["max"] == 850
    window_dist = section(labels, "window_days")
    assert window_dist["count"] == 4
    assert window_dist["max"] == 32
    agreement = section(shelf_result, "agreement")
    assert agreement["retail_entries"] == 4
    assert agreement["products_with_entry"] == 4
    assert agreement["compared_products"] == 3
    assert agreement["matched_products"] == ["Cheddar 500g"]
    assert agreement["label_above_entry_products"] == ["Soft Brie 200g"]
    assert agreement["label_below_entry_products"] == ["Gouda 400g"]
    assert agreement["absolute_delta_cents"] == 40
    assert agreement["label_without_entry_products"] == []
    assert agreement["entry_without_label_products"] == ["Feta 200g"]
    assert agreement["matched_bp"] == 3333
    deltas = section(agreement, "delta_by_product_cents")
    assert deltas["Cheddar 500g"] == 0
    assert deltas["Soft Brie 200g"] == 20
    assert deltas["Gouda 400g"] == -20
    delta_dist = section(agreement, "label_minus_entry_cents")
    assert delta_dist["total"] == 0
    assert delta_dist["min"] == -20
    assert delta_dist["max"] == 20


def test_shelf_price_promotions_and_transfers(seeded: SeedStore) -> None:
    _shelf_scenario(seeded)
    shelf_result = shelf_price_report(seeded, "2026-06")
    promotions = section(shelf_result, "promotions")
    assert promotions["promotions"] == 3
    assert promotions["promotions_by_status"] == {"active": 2, "draft": 1}
    assert promotions["whole_shop_promotions"] == 1
    assert promotions["product_promotions"] == 2
    assert promotions["promotion_without_label_codes"] == ["promo-feta"]
    assert promotions["deepest_discount_bp"] == 2000
    overlap = section(promotions, "overlap_days_in_period")
    assert overlap["count"] == 3
    assert overlap["total"] == 57
    assert overlap["max"] == 30
    effective = section(promotions, "effective_price_cents")
    assert effective["count"] == 1
    assert effective["total"] == 765
    promo_products = section(shelf_result, "promotion_products")
    assert section(promo_products, "Cheddar 500g")["effective_price_cents"] == 765
    assert section(promo_products, "Cheddar 500g")["deepest_discount_bp"] == 1000
    assert section(promo_products, "Feta 200g")["label_price_cents"] is None
    assert section(promo_products, "Feta 200g")["effective_price_cents"] is None
    transfers = section(shelf_result, "transfers")
    assert transfers["transfers"] == 4
    assert transfers["transfers_by_status"] == {
        "cancelled": 1,
        "dispatched": 2,
        "received": 1,
    }
    assert transfers["units_moved"] == 65
    assert transfers["units_received"] == 40
    assert transfers["units_in_transit"] == 25
    assert transfers["units_cancelled"] == 5
    assert transfers["cancelled_bp"] == 2500
    net = section(transfers, "net_units_by_location")
    assert net["store"] == -50
    assert net["shop"] == 25
    assert net["market"] == 25
    assert transfers["stuck_transfer_codes"] == ["move-2"]
    transit_age = section(transfers, "in_transit_age_days")
    assert transit_age["count"] == 2
    assert transit_age["max"] == 10
    routes = section(shelf_result, "transfer_routes")
    assert section(routes, "store>shop")["units_received"] == 40
    assert section(routes, "store>shop")["received_bp"] == 10000
    assert section(routes, "shop>market")["units_in_transit"] == 15
    assert section(routes, "market>shop")["units_cancelled"] == 5
    assert section(routes, "store>market")["largest_transfer_units"] == 10


def test_shelf_price_till_side_products_cycle(seeded: SeedStore) -> None:
    _shelf_scenario(seeded)
    shelf_result = shelf_price_report(seeded, "2026-06")
    till = section(shelf_result, "till_side")
    assert till["market_sales"] == 4
    assert till["sales_units"] == 25
    assert till["sales_value_cents"] == 18_100
    assert till["sales_at_label"] == 2
    assert till["sales_above_label"] == 0
    assert till["sales_below_label"] == 1
    assert till["sales_without_label_products"] == ["Feta 200g"]
    assert till["label_value_of_priced_sales_cents"] == 16_720
    assert till["sales_minus_label_value_cents"] == -120
    assert till["returns"] == 2
    assert till["returned_units"] == 3
    assert till["refund_cents"] == 2320
    assert till["refund_per_returned_unit_cents"] == 773
    assert till["returns_by_reason"] == {"changed_mind": 1, "quality": 1}
    assert till["wastage_units"] == 4
    assert till["wastage_cost_cents"] == 1350
    assert till["wastage_at_label_cents"] == 2710
    assert till["wastage_by_reason"] == {"damaged": 1, "expired": 1}
    products = section(shelf_result, "products")
    assert section(products, "Cheddar 500g")["label_price_cents"] == 850
    assert section(products, "Cheddar 500g")["units_transferred"] == 50
    assert section(products, "Cheddar 500g")["sales_units"] == 12
    assert section(products, "Cheddar 500g")["average_minus_label_cents"] == 0
    assert section(products, "Soft Brie 200g")["average_sale_price_cents"] == 600
    assert section(products, "Soft Brie 200g")["average_minus_label_cents"] == -20
    assert section(products, "Feta 200g")["label_price_cents"] is None
    assert section(products, "Feta 200g")["sales_value_cents"] == 1500
    cycle = section(shelf_result, "cycle")
    assert cycle["active_products"] == 3
    assert cycle["compared_products"] == 3
    assert cycle["matched_bp"] == 3333
    assert cycle["sales_units"] == 25
    assert cycle["units_transferred"] == 70
    assert cycle["sales_per_active_product_x100"] == 833
    assert cycle["refund_bp_of_sales_value"] == 1282
    previous = section(shelf_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["labels_starting"] == 2
    assert previous["units_transferred"] == 20
    assert previous["sales_units"] == 5
    assert previous["labels_delta"] == 1
    assert previous["sales_delta"] == 20
    gaps = section(shelf_result, "gaps")
    assert gaps["shelf_units_on_hand"] is None
    assert gaps["competitor_price_cents"] is None
    basis = section(shelf_result, "basis")
    assert set(basis) == {
        "cohort",
        "labels",
        "agreement",
        "promotions",
        "transfers",
        "till_side",
        "previous",
    }


def test_shelf_price_distributions(seeded: SeedStore) -> None:
    _shelf_scenario(seeded)
    shelf_result = shelf_price_report(seeded, "2026-06")
    labels = section(shelf_result, "labels")
    all_prices = section(labels, "price_cents")
    assert all_prices["count"] == 4
    assert all_prices["total"] == 3120
    assert all_prices["min"] == 620
    assert all_prices["max"] == 950
    per_product = section(labels, "labels_per_product")
    assert per_product["count"] == 4
    assert per_product["max"] == 1
    promotions = section(shelf_result, "promotions")
    discount_dist = section(promotions, "discount_bp")
    assert discount_dist["count"] == 3
    assert discount_dist["total"] == 3500
    assert discount_dist["median"] == 1000
    spend_dist = section(promotions, "minimum_spend_cents")
    assert spend_dist["total"] == 5000
    assert spend_dist["max"] == 3000
    transfers = section(shelf_result, "transfers")
    units_by_product = section(transfers, "units_by_product")
    assert units_by_product["Cheddar 500g"] == 50
    assert units_by_product["Soft Brie 200g"] == 15
    assert units_by_product["Gouda 400g"] == 5
    routes_count = section(transfers, "routes")
    assert routes_count["store>shop"] == 1
    assert routes_count["shop>market"] == 1
    per_transfer = section(transfers, "units_per_transfer")
    assert per_transfer["count"] == 4
    assert per_transfer["total"] == 70
    assert per_transfer["median"] == 12
    till = section(shelf_result, "till_side")
    assert till["returns_by_condition"] == {"quarantine": 1, "resalable": 1}
    products = section(shelf_result, "products")
    assert section(products, "Gouda 400g")["label_price_cents"] == 700
    assert section(products, "Gouda 400g")["units_transferred"] == 5
    assert section(products, "Gouda 400g")["average_minus_label_cents"] == 0
    assert section(products, "Soft Brie 200g")["units_transferred"] == 15
    cycle = section(shelf_result, "cycle")
    channels = section(cycle, "entry_channels")
    assert channels["retail"] == 4
    assert channels["wholesale"] == 1
