"""Planning depth: forecast accuracy, shortages, seasonal capacity, vats."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seeder
from test_packaging import seed_lot
from test_planning import seed_confirmed

from creamline.domain_planning_depth import (
    forecast_accuracy,
    ingredient_shortages,
    seasonal_capacity,
    vat_utilisation,
)

seed_forecast = seeder(
    "demand_forecast",
    {
        "style": "Cheddar 500g",
        "period": "2026-09",
        "forecast_units": 110,
        "confidence_bp": 7000,
        "based_on": "last September plus deli growth",
    },
    code="fc-1",
)
seed_ingredient = seeder(
    "ingredient_requirement",
    {
        "plan": "plan-w24",
        "ingredient": "mesophilic culture",
        "required_grams": 500,
        "available_grams": 320,
        "needed_on": "2026-06-09",
    },
    code="ing-1",
)
seed_seasonal = seeder(
    "seasonal_plan",
    {
        "season": "spring",
        "year": 2026,
        "style": "cheddar",
        "target_wheels": 400,
        "milk_budget_ml": 40_000_000,
        "expected_revenue_cents": 3_400_000,
    },
    code="season-1",
)
seed_reservation = seeder(
    "capacity_reservation",
    {
        "vat": "vat-1",
        "reserved_on": "2026-06-16",
        "milk_ml": 1_500_000,
        "purpose": "production",
        "style": "cheddar",
    },
    code="res-1",
)


def test_forecast_publication_unique_and_accuracy(seeded: SeedStore) -> None:
    seed_forecast(seeded)
    seeded.move("demand_forecast", "fc-1", "published", actor=ADMIN)
    seed_forecast(seeded, "fc-2", forecast_units=95)
    with refuses("forecast_already_published"):
        seeded.move("demand_forecast", "fc-2", "published", actor=ADMIN)
    seed_lot(seeded, "lot-1", units=100)  # Cheddar 500g packed 2026-09-05
    seed_lot(seeded, "lot-2", units=50, product_name="Soft Brie 200g")
    accuracy = forecast_accuracy(seeded, "2026-09")
    assert accuracy["total_forecast_units"] == 110
    assert accuracy["total_packed_units"] == 100
    assert accuracy["overall_error_bp"] == 909  # 10 over on 110
    style = accuracy["styles"][0]  # type: ignore[index]
    assert style["error_units"] == 10
    assert style["within_ten_percent"] is True
    assert accuracy["styles_within_ten_percent"] == 1
    seeded.move("demand_forecast", "fc-1", "superseded")
    seeded.move("demand_forecast", "fc-2", "published", actor=ADMIN)
    revised = forecast_accuracy(seeded, "2026-09")
    assert revised["total_forecast_units"] == 95
    assert revised["styles"][0]["error_units"] == -5  # type: ignore[index]


def test_ingredient_shortages_dated_and_ordered(seeded: SeedStore) -> None:
    seed_confirmed(seeded)
    seed_ingredient(seeded)  # 180g short, needed 2026-06-09
    seed_ingredient(
        seeded,
        "ing-2",
        ingredient="rennet",
        required_grams=200,
        available_grams=200,
        needed_on="2026-06-10",
    )
    seed_ingredient(
        seeded,
        "ing-3",
        ingredient="salt",
        required_grams=5_000,
        available_grams=1_000,
        needed_on="2026-06-08",
    )
    with refuses("ingredient_needed_before_plan"):
        seed_ingredient(seeded, "ing-early", needed_on="2026-06-07")
    report = ingredient_shortages(seeded, date(2026, 6, 8))
    assert report["shortage_count"] == 2
    assert report["total_shortage_grams"] == 180 + 4_000
    assert [row["code"] for row in report["shortages"]] == ["ing-3", "ing-1"]  # type: ignore[union-attr]
    assert report["due_within_7d"] == 2
    assert report["overdue_count"] == 0
    seeded.move("ingredient_requirement", "ing-3", "ordered")
    seeded.move("ingredient_requirement", "ing-3", "fulfilled")
    after = ingredient_shortages(seeded, date(2026, 6, 8))
    assert after["shortage_count"] == 1
    assert after["fulfilled_count"] == 1
    late = ingredient_shortages(seeded, date(2026, 6, 15))
    assert late["overdue_count"] == 1


def test_seasonal_plan_unique_and_capacity(seeded: SeedStore) -> None:
    seed_seasonal(seeded)
    with refuses("seasonal_plan_duplicate"):
        seed_seasonal(seeded, "season-2", target_wheels=380)
    seed_seasonal(
        seeded,
        "season-summer",
        season="summer",
        target_wheels=350,
        milk_budget_ml=35_000_000,
        expected_revenue_cents=2_975_000,
    )
    seed_seasonal(
        seeded,
        "season-brie",
        style="brie",
        target_wheels=120,
        milk_budget_ml=6_000_000,
        expected_revenue_cents=900_000,
    )
    seeded.move("seasonal_plan", "season-1", "approved", actor=ADMIN)
    seeded.move("seasonal_plan", "season-summer", "approved", actor=ADMIN)
    capacity = seasonal_capacity(seeded, 2026)
    assert capacity["approved_plans"] == 2
    assert capacity["draft_plans"] == 1
    assert capacity["target_wheels"] == 750
    assert capacity["milk_budget_ml"] == 75_000_000
    assert capacity["milk_per_wheel_ml"] == 100_000
    assert capacity["expected_revenue_cents"] == 6_375_000
    assert [row["season"] for row in capacity["seasons"]] == ["spring", "summer"]  # type: ignore[union-attr]


def test_vat_reservation_capacity_per_day(seeded: SeedStore) -> None:
    seeded.make("cheese_vat", "vat-1", name="Vat 1", capacity_ml=2_000_000)
    seed_reservation(seeded)
    with refuses("reservation_exceeds_capacity"):
        seed_reservation(seeded, "res-2", milk_ml=500_001)
    seed_reservation(seeded, "res-2", milk_ml=500_000, purpose="trial", style="experimental blue")
    seed_reservation(seeded, "res-next-day", reserved_on="2026-06-17", milk_ml=2_000_000)
    seeded.move("capacity_reservation", "res-2", "released", actor=ADMIN)
    seed_reservation(seeded, "res-3", milk_ml=400_000, purpose="cleaning", style=None)
    report = vat_utilisation(seeded, date(2026, 6, 15))
    assert report["reservations"] == 3
    assert report["reserved_ml"] == 1_500_000 + 2_000_000 + 400_000
    vat = report["by_vat"][0]  # type: ignore[index]
    assert vat["days"] == 2
    assert vat["utilisation_bp"] == 1393  # 3.9M of 28M vat-ml, half-up
    assert report["by_purpose"] == {"production": 3_500_000, "trial": 0, "cleaning": 400_000}


def test_planning_depth_cli(cli_admin: Cli) -> None:
    planning = cli_admin.group("planning")
    planning.ok(
        "demand-forecast",
        "add",
        "--code",
        "fc-cli",
        "--style",
        "Cheddar 500g",
        "--period",
        "2026-09",
        "--forecast-units",
        "110",
        actor=MAKER,
    )
    planning.ok("demand-forecast", "transition", "fc-cli", "published")
    accuracy = planning.json("forecast-accuracy", "2026-09")
    assert accuracy["total_forecast_units"] == 110
    assert accuracy["total_packed_units"] == 0
    assert planning.json("ingredient-shortages", "--on", "2026-06-08")["shortage_count"] == 0
    assert planning.json("vat-utilisation", "--on", "2026-06-15")["reservations"] == 0
    planning.ok(
        "seasonal-plan",
        "add",
        "--code",
        "season-cli",
        "--season",
        "autumn",
        "--year",
        "2026",
        "--style",
        "cheddar",
        "--target-wheels",
        "300",
        "--milk-budget-ml",
        "30000000",
        actor=MAKER,
    )
    planning.ok("seasonal-plan", "transition", "season-cli", "approved")
    capacity = planning.json("seasonal-capacity", "2026")
    assert capacity["approved_plans"] == 1
    assert capacity["milk_per_wheel_ml"] == 100_000
