"""Standing-order analytics: expected weeks, generation cover, drift."""

from __future__ import annotations

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seed_customer
from test_sales import seed_standing

from creamline.domain_standing_order_analytics import standing_order_analytics_report


def _generated(
    store: SeedStore,
    code: str,
    standing: str,
    on: str,
    lines: list[tuple[str, int, int]],
    customer: str = "deli",
    actor: str = MAKER,
    due_on: str | None = None,
) -> None:
    values: dict[str, object] = {
        "customer": customer,
        "ordered_on": on,
        "notes": f"generated from standing order {standing}",
    }
    if due_on:
        values["due_on"] = due_on
    store.make("sales_order", code, actor=actor, **values)
    for index, (product, units, price) in enumerate(lines, start=1):
        store.make(
            "order_line",
            f"{code}-line-{index}",
            order=code,
            product_name=product,
            units=units,
            unit_price_cents=price,
        )


def _standing_scenario(store: SeedStore) -> dict[str, object]:
    seed_customer(store)
    store.make("customer", "cafe", name="Cafe Co")
    standing_rows = [
        ("standing-1", "deli", "Cheddar 500g", 24, 850, "monday", "2026-05-04", None),
        ("standing-2", "cafe", "Brie 250g", 10, 1200, "wednesday", "2026-06-10", "2026-06-24"),
        ("standing-3", "deli", "Cheddar 500g", 24, 850, "monday", "2026-05-04", None),
        ("standing-4", "deli", "Cheddar 500g", 5, 900, "monday", "2026-06-22", "2026-07-20"),
        ("standing-5", "cafe", "Gouda 400g", 8, 700, "friday", "2026-06-05", "2026-06-26"),
    ]
    for code, customer, product, units, price, weekday, starts, ends in standing_rows:
        seed_standing(
            store,
            code,
            customer=customer,
            product_name=product,
            units=units,
            unit_price_cents=price,
            weekday=weekday,
            starts_on=starts,
            ends_on=ends,
        )
    store.move("standing_order", "standing-3", "paused")
    store.move("standing_order", "standing-5", "cancelled")
    cheddar = [("Cheddar 500g", 24, 850)]
    _generated(store, "gen-may-1", "standing-1", "2026-05-04", cheddar)
    _generated(store, "gen-may-2", "standing-1", "2026-05-11", cheddar)
    _generated(store, "gen-1", "standing-1", "2026-06-01", cheddar, due_on="2026-06-03")
    _generated(store, "gen-2", "standing-1", "2026-06-08", [("Cheddar 500g", 24, 875)])
    _generated(store, "gen-3", "standing-1", "2026-06-15", [("Cheddar 500g", 20, 850)])
    brie = [("Brie 250g", 10, 1200)]
    _generated(store, "gen-4", "standing-2", "2026-06-10", brie, customer="cafe", actor=ADMIN)
    _generated(store, "gen-5", "standing-2", "2026-06-17", brie, customer="cafe")
    store.move("sales_order", "gen-5", "cancelled")
    _generated(store, "gen-6", "standing-2", "2026-06-18", brie, customer="cafe")
    _generated(
        store, "gen-7", "standing-4", "2026-06-22", [("Cheddar 500g", 5, 900), ("Crackers", 2, 300)]
    )
    _generated(store, "gen-8", "standing-9", "2026-06-03", [])
    store.make(
        "sales_order", "man-1", customer="deli", ordered_on="2026-06-12", notes="phone order"
    )
    return standing_order_analytics_report(store, "2026-06")


def test_headline_cover_and_value(seeded: SeedStore) -> None:
    report = _standing_scenario(seeded)
    headline = report["headline"]
    assert headline["expected_occurrences"] == 10
    assert headline["matched_generated"] == 5
    assert headline["missed_occurrences"] == 5
    assert headline["occurrence_cover_bp"] == 5000
    assert headline["expected_value_cents"] == 147_000
    assert headline["generated_value_cents"] == 75_500
    assert headline["value_cover_bp"] == 5136
    assert headline["generated_orders"] == 8
    assert headline["off_schedule_generated"] == ["gen-6", "gen-8"]
    assert headline["cancelled_generated"] == ["gen-5"]
    assert headline["generated_by_status"] == {"cancelled": 1, "draft": 7}
    assert headline["generated_with_due_date"] == 1
    assert headline["manual_orders_in_period"] == 1
    assert headline["generators"] == {"ada": 1, "mia": 7}
    assert headline["weekly_value_cents"] == 36_900
    assert headline["occurrences_per_order"] == {"count": 3, "total": 10, "mean": 3,
                                                 "median": 3, "min": 2, "max": 5}  # fmt: skip
    assert headline["top_customer_expected_value"] == {
        "name": "deli", "expected_value_cents": 111_000, "share_bp": 7551}  # fmt: skip
    assert report["gaps"]["pause_history"] is None
    assert report["gaps"]["skip_reason"] is None


def test_cells_by_weekday_customer_product(seeded: SeedStore) -> None:
    report = _standing_scenario(seeded)
    monday = report["by_weekday"]["monday"]
    assert monday == {"standing_orders": 2, "expected_occurrences": 7,
                      "matched_generated": 4, "missed_occurrences": 3,
                      "occurrence_cover_bp": 5714, "expected_value_cents": 111_000,
                      "generated_value_cents": 63_500}  # fmt: skip
    wednesday = report["by_weekday"]["wednesday"]
    assert wednesday["expected_occurrences"] == 3
    assert wednesday["matched_generated"] == 1
    assert wednesday["occurrence_cover_bp"] == 3333
    assert report["by_customer"]["cafe"]["expected_value_cents"] == 36_000
    assert report["by_customer"]["deli"]["generated_value_cents"] == 63_500
    assert report["by_product"]["Brie 250g"]["missed_occurrences"] == 2
    assert report["by_product"]["Cheddar 500g"]["expected_occurrences"] == 7


def test_missed_drift_and_window(seeded: SeedStore) -> None:
    report = _standing_scenario(seeded)
    assert report["missed"]["missed"] == [
        "standing-1@2026-06-22",
        "standing-1@2026-06-29",
        "standing-2@2026-06-17",
        "standing-2@2026-06-24",
        "standing-4@2026-06-29",
    ]
    assert report["missed"]["fully_missed_orders"] == []
    assert report["missed"]["fully_covered_orders"] == []
    drift = report["drift"]
    assert drift["product_drift_orders"] == ["gen-7"]
    assert drift["units_drift_orders"] == ["gen-3", "gen-7"]
    assert drift["price_drift_orders"] == ["gen-2", "gen-7"]
    assert drift["generated_without_lines"] == ["gen-8"]
    assert drift["generated_with_extra_lines"] == ["gen-7"]
    assert drift["unknown_standing_orders"] == ["standing-9"]
    window = report["window"]
    assert window["active_orders"] == 3
    assert window["paused_orders"] == 1
    assert window["cancelled_orders"] == 1
    assert window["beside_would_be_occurrences"] == 9
    assert window["beside_would_be_value_cents"] == 124_400
    assert window["starting_in_period"] == ["standing-2", "standing-4"]
    assert window["ending_in_period"] == ["standing-2"]
    assert window["ending_within_30d_after_period"] == ["standing-4"]
    assert window["open_ended_active"] == 1
    assert window["duplicate_customer_product_weekday"] == ["deli|Cheddar 500g|monday"]


def test_previous_period_and_empty(seeded: SeedStore) -> None:
    report = _standing_scenario(seeded)
    previous = report["previous_period"]
    assert previous["period"] == "2026-05"
    assert previous["expected_occurrences"] == 4
    assert previous["matched_generated"] == 2
    assert previous["occurrence_cover_bp"] == 5000
    assert previous["expected_value_cents"] == 81_600
    assert previous["generated_value_cents"] == 40_800
    assert previous["expected_delta_bp"] == 15_000
    assert previous["generated_delta_bp"] == 15_000
    assert previous["cover_delta_bp"] == 0
    empty = standing_order_analytics_report(seeded, "2026-01")
    assert empty["headline"]["expected_occurrences"] == 0
    assert empty["headline"]["occurrence_cover_bp"] is None
    assert empty["headline"]["value_cover_bp"] is None
    with refuses("invalid_period"):
        standing_order_analytics_report(seeded, "2026-13")


def test_standing_analytics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("sales").json("standing-order-analytics", "2026-06")
    assert result["period"] == "2026-06"
    assert result["headline"]["expected_occurrences"] == 0
    assert result["headline"]["occurrence_cover_bp"] is None
