"""Shrink analytics: wastage, count variance, tills, markdown, refunds."""

from __future__ import annotations

from conftest import ADMIN, MAKER, Cli, SeedStore
from test_procurement_depth import seed_count
from test_retail_depth import seed_promotion, seed_till
from test_retail_ops import seed_return, seed_wastage

from creamline.domain_shrink_analytics import shrink_report


def _till(store, code, till, day, expected, cash, card, actor=MAKER):  # type: ignore[no-untyped-def]
    values = {
        "till": till,
        "business_on": day,
        "expected_cents": expected,
        "cash_cents": cash,
        "card_cents": card,
    }
    if abs(cash + card - expected) > 500:
        values["notes"] = f"variance {cash + card - expected} explained at close"
    seed_till(store, code, actor=actor, **values)


def _waste(store, code, product, day, units, cost, reason):  # type: ignore[no-untyped-def]
    seed_wastage(
        store,
        code,
        product_name=product,
        wasted_on=day,
        units=units,
        unit_cost_cents=cost,
        reason=reason,
    )


def _count(store, code, day, location, item, expected, counted, cost):  # type: ignore[no-untyped-def]
    seed_count(
        store,
        code,
        counted_on=day,
        location=location,
        item=item,
        expected_units=expected,
        counted_units=counted,
        unit_cost_cents=cost,
    )


def _promo(store, code, name, product, starts, ends, bp, minimum):  # type: ignore[no-untyped-def]
    seed_promotion(
        store,
        code,
        name=name,
        product_name=product,
        starts_on=starts,
        ends_on=ends,
        discount_bp=bp,
        minimum_spend_cents=minimum,
    )


def _refund(store, code, product, day, units, cents, reason, condition):  # type: ignore[no-untyped-def]
    seed_return(
        store,
        code,
        product_name=product,
        returned_on=day,
        units=units,
        refund_cents=cents,
        reason=reason,
        condition=condition,
    )


def _seed_all(store: SeedStore) -> dict:
    _till(store, "t1", "shop-1", "2026-06-02", 85_000, 30_000, 54_700)
    _till(store, "t2", "shop-1", "2026-06-03", 60_000, 20_000, 38_500)
    _till(store, "t3", "shop-1", "2026-06-04", 50_000, 21_000, 28_200)
    _till(store, "t4", "shop-2", "2026-06-03", 40_000, 15_000, 25_600, actor=ADMIN)
    _till(store, "t5", "shop-2", "2026-06-05", 30_000, 12_000, 18_000, actor=ADMIN)
    _waste(store, "w1", "kefir 500ml", "2026-06-09", 11, 175, "expired")
    _waste(store, "w2", "kefir 500ml", "2026-06-18", 4, 175, "expired")
    _waste(store, "w3", "brie wedge", "2026-06-12", 3, 400, "damaged")
    _waste(store, "w4", "cheddar block", "2026-06-20", 2, 650, "shrinkage")
    _count(store, "c1", "2026-06-25", "shop chiller", "brie wedge", 100, 92, 250)
    _count(store, "c2", "2026-06-25", "shop chiller", "cheddar block", 50, 50, 650)
    _count(store, "c3", "2026-06-26", "back store", "kefir 500ml", 80, 86, 175)
    _count(store, "c4", "2026-06-26", "back store", "butter pack", 40, 31, 300)
    _promo(store, "p1", "Cheddar days", "cheddar block", "2026-06-01", "2026-06-10", 1500, 1500)
    _promo(store, "p2", "Summer shop", "", "2026-06-15", "2026-07-15", 1000, 0)
    _promo(store, "p3", "Brie draft", "brie wedge", "2026-06-05", "2026-06-06", 2000, 900)
    store.move("shop_promotion", "p1", "active")
    store.move("shop_promotion", "p2", "active")
    _refund(store, "r1", "brie wedge", "2026-06-08", 3, 1350, "quality", "quarantine")
    _refund(store, "r2", "cheddar block", "2026-06-13", 1, 825, "changed_mind", "resalable")
    _refund(store, "r3", "kefir 500ml", "2026-06-19", 4, 700, "damaged", "disposed")
    return shrink_report(store, "2026-06")


def test_shrink_wastage_and_stock_counts(seeded: SeedStore) -> None:
    report = _seed_all(seeded)
    assert report["sales_proxy_expected_cents"] == 265_000
    w = report["wastage"]
    assert w["wastage_cents"] == 1925 + 700 + 1200 + 1300
    assert w["units"] == 20 and w["lines"] == 4
    assert w["shrink_bp_of_expected_takings"] == 193 and w["shrink_bp_of_counted_takings"] == 195
    assert w["shrink_bp_by_weight"] is None  # no grams field declared
    reasons = {row["reason"]: row for row in w["by_reason"]}
    assert reasons["expired"]["cents"] == 2625 and reasons["expired"]["share_bp"] == 5122
    assert reasons["shrinkage"]["share_bp"] == 2537
    assert w["by_product"][0]["product_name"] == "kefir 500ml"
    assert w["repeat_products"] == ["kefir 500ml"]
    s = report["stock_counts"]
    assert s["expected_units"] == 270 and s["counted_units"] == 259
    assert s["variance_units"] == -11
    assert s["variance_cents"] == -3650 and s["shortage_cents"] == 4700
    assert s["surplus_cents"] == 1050 and s["variance_bp_of_expected_units"] == 407
    assert s["shortage_bp_of_expected_value"] == 563 and s["exact_count_share_bp"] == 2500
    assert s["by_location"][0]["location"] == "back store"
    assert s["by_location"][0]["abs_variance_cents"] == 3750  # ranked by absolute variance
    assert [row["code"] for row in s["worst_counts"]] == ["c4", "c1", "c2", "c3"]


def test_shrink_tills_markdown_refunds_and_total(seeded: SeedStore) -> None:
    report = _seed_all(seeded)
    t = report["tills"]
    assert t["expected_cents"] == 265_000 and t["counted_cents"] == 263_000
    assert t["net_variance_cents"] == -2000 and t["abs_variance_cents"] == 3200
    assert t["shortage_cents"] == 2600 and t["variance_bp_of_expected"] == 121
    assert t["abs_variance_cents_per_1000_expected"] == 12
    dist = t["variance_distribution_cents"]
    assert (dist["mean"], dist["median"], dist["min"], dist["max"]) == (-400, -300, -1500, 600)
    assert t["abs_variance_distribution_cents"]["median"] == 600
    assert t["breach_days"] == 3 and t["exact_days"] == 1
    assert t["by_till"][0]["till"] == "shop-1"
    assert t["by_till"][0]["mean_abs_variance_cents"] == 2600 // 3
    assert t["repeat_variance_tills"] == ["shop-1"]
    assert t["repeat_variance_operators"] == ["mia"]  # counted t1-t3, two breaches
    m = report["markdown"]
    assert m["promotions_overlapping"] == 3 and m["active_overlapping"] == 2
    assert m["whole_shop"] == 1 and m["promo_days_in_period"] == 28
    assert m["promo_days_per_period_day_bp"] == 9333 and m["days_weighted_discount_bp"] == 1250
    assert m["discount_share_of_sales_bp"] is None  # no redemption linkage
    r = report["refunds"]
    assert r["refund_cents"] == 2875 and r["units"] == 8
    assert r["refund_rate_bp_of_expected_takings"] == 108 and r["resalable_share_bp"] == 3333
    assert r["quarantine_or_disposed_cents"] == 2050
    assert report["known_shrink_cents"] == 5125 + 4700 + 2600
    assert report["known_shrink_bp_of_expected_takings"] == 469


def test_shrink_empty(seeded: SeedStore) -> None:
    empty = shrink_report(seeded, "2026-06")
    assert empty["known_shrink_cents"] == 0
    assert empty["known_shrink_bp_of_expected_takings"] is None


def test_shrink_cli(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail.add(
        "till-reconciliation",
        "till-cli",
        till="market-1",
        business_on="2026-06-07",
        expected_cents="42000",
        cash_cents="17000",
        card_cents="24800",
    )
    report = retail.json("shrink", "2026-06")
    assert report["sales_proxy_expected_cents"] == 42_000
    assert report["tills"]["net_variance_cents"] == -200
