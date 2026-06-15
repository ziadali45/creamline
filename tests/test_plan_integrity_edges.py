"""Plan integrity edges: empty period, August variance, command."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, section, seed_vat

from creamline.domain_plan_integrity import plan_integrity_report


def test_plan_integrity_empty_period(seeded: SeedStore) -> None:
    empty_plan_result = plan_integrity_report(seeded, "2026-06")
    plans = section(empty_plan_result, "plans")
    assert plans["plans"] == 0
    assert plans["milk_budget_ml"] == 0
    assert plans["by_plan"] == {}
    allocations = section(empty_plan_result, "allocations")
    assert allocations["allocations"] == 0
    assert allocations["over_capacity_vat_days"] == []
    assert section(allocations, "vat_day_fill_bp")["mean"] is None
    reservations = section(empty_plan_result, "reservations")
    assert reservations["reservations"] == 0
    assert reservations["stale_reserved_codes"] == []
    ingredients = section(empty_plan_result, "ingredients")
    assert ingredients["lines"] == 0
    assert ingredients["shortage_grams"] == 0
    seasonal = section(empty_plan_result, "seasonal")
    assert seasonal["approved"] == 0
    assert seasonal["styles_without_seasonal_plan"] == []
    forecasts = section(empty_plan_result, "forecasts")
    assert forecasts["published"] == 0
    assert forecasts["confidence_weighted_units"] == 0
    cycle = section(empty_plan_result, "cycle")
    assert cycle["allocated_bp"] is None
    assert cycle["forecast_per_target_wheel_x100"] is None
    previous = section(empty_plan_result, "previous")
    assert previous["milk_budget_ml"] == 0
    assert previous["budget_delta"] == 0
    gaps = section(empty_plan_result, "gaps")
    assert gaps["milk_price_assumption_cents"] is None
    assert gaps["vat_cleaning_minutes"] is None


def _august_plan_scenario(seeded: SeedStore) -> None:
    seed_vat(seeded, "vat-aug", name="August Vat", capacity_ml=800_000)
    seeded.make("production_plan", "plan-aug", week_start="2026-08-03", style="gouda",
        target_wheels=8, milk_budget_ml=800_000)  # fmt: skip
    seeded.move("production_plan", "plan-aug", "confirmed", actor=QA)
    seeded.make("plan_allocation", "alloc-aug", plan="plan-aug", vat="vat-aug",
        planned_on="2026-08-04", milk_ml=800_000)  # fmt: skip
    seeded.move("plan_allocation", "alloc-aug", "made", actor=QA)
    seeded.make("capacity_reservation", "res-aug", vat="vat-aug", reserved_on="2026-08-31",
        milk_ml=200_000, purpose="trial", style="gouda")  # fmt: skip
    seeded.make("ingredient_requirement", "req-aug", plan="plan-aug", ingredient="culture",
        required_grams=1_000, available_grams=1_500, needed_on="2026-08-03")  # fmt: skip
    seeded.move("ingredient_requirement", "req-aug", "ordered", actor=QA)
    seeded.move("ingredient_requirement", "req-aug", "fulfilled", actor=QA)
    seeded.make(
        "seasonal_plan",
        "season-gouda",
        season="summer",
        year=2026,
        style="gouda",
        target_wheels=80,
        milk_budget_ml=8_000_000,
        expected_revenue_cents=5_600_000,
    )
    seeded.move("seasonal_plan", "season-gouda", "approved", actor=QA)
    seeded.make("demand_forecast", "fc-gouda-aug", style="gouda", period="2026-08",
        forecast_units=90, confidence_bp=10_000, based_on="standing orders")  # fmt: skip
    seeded.move("demand_forecast", "fc-gouda-aug", "published", actor=QA)


def test_plan_integrity_august_full_allocation(seeded: SeedStore) -> None:
    _august_plan_scenario(seeded)
    august_plan_result = plan_integrity_report(seeded, "2026-08")
    plans = section(august_plan_result, "plans")
    assert plans["plans"] == 1
    assert plans["plans_fully_allocated"] == ["plan-aug"]
    assert plans["plans_without_allocations"] == []
    august_plan = section(section(plans, "by_plan"), "plan-aug")
    assert august_plan["allocated_bp"] == 10_000
    assert august_plan["unallocated_ml"] == 0
    assert august_plan["milk_per_target_wheel_ml"] == 100_000
    assert august_plan["shortage_grams"] == 0
    assert august_plan["ingredient_cover_bp"] == 15_000
    allocations = section(august_plan_result, "allocations")
    assert allocations["made_ml"] == 800_000
    fill_dist = section(allocations, "vat_day_fill_bp")
    assert fill_dist["max"] == 10_000
    reservations = section(august_plan_result, "reservations")
    assert reservations["stale_reserved_codes"] == []
    assert reservations["reserved_ml"] == 200_000
    ingredients = section(august_plan_result, "ingredients")
    assert ingredients["overdue_line_codes"] == []
    assert ingredients["short_ingredients"] == []
    seasonal = section(august_plan_result, "seasonal")
    gouda_season = section(section(seasonal, "by_seasonal_plan"), "season-gouda")
    assert gouda_season["revenue_per_wheel_cents"] == 70_000
    assert gouda_season["weekly_share_of_season_bp"] == 1000
    forecasts = section(august_plan_result, "forecasts")
    assert forecasts["confidence_weighted_units"] == 90
    assert forecasts["low_confidence_codes"] == []
    cycle = section(august_plan_result, "cycle")
    assert cycle["allocated_bp"] == 10_000
    assert cycle["forecast_per_target_wheel_x100"] == 1125
    previous = section(august_plan_result, "previous")
    assert previous["period"] == "2026-07"
    assert previous["milk_budget_ml"] == 0


def test_plan_integrity_cli(cli_admin: Cli) -> None:
    planning = cli_admin.group("planning")
    report = planning.json("plan-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["plans"]["plans"] == 0
    assert report["allocations"]["allocations"] == 0
    assert report["gaps"]["labour_hours_per_plan"] is None
    text = planning.ok("plan-integrity", "2026-06").out
    assert "labour_hours_per_plan" in text


def test_plan_integrity_august_detail(seeded: SeedStore) -> None:
    _august_plan_scenario(seeded)
    august_edge_result = plan_integrity_report(seeded, "2026-08")
    august_plans = section(august_edge_result, "plans")
    august_allocated = section(august_plans, "allocated_bp")
    assert august_allocated["count"] == 1
    assert august_allocated["total"] == 10_000
    assert august_allocated["median"] == 10_000
    august_allocations = section(august_edge_result, "allocations")
    assert august_allocations["allocated_ml"] == 800_000
    assert august_allocations["over_capacity_vat_days"] == []
    august_fill = section(august_allocations, "vat_day_fill_bp")
    assert august_fill["count"] == 1
    assert august_fill["min"] == 10_000
    august_reservations = section(august_edge_result, "reservations")
    august_vat = section(section(august_reservations, "by_vat"), "vat-aug")
    assert august_vat["reservations"] == 1
    assert august_vat["reserved_ml"] == 200_000
    assert august_vat["days_reserved"] == 1
    assert august_vat["purposes"] == {"trial": 1}
    august_seasonal = section(august_edge_result, "seasonal")
    assert august_seasonal["seasonal_by_status"] == {"approved": 1}
    gouda_season = section(section(august_seasonal, "by_seasonal_plan"), "season-gouda")
    assert gouda_season["season"] == "summer"
    assert gouda_season["year"] == 2026
    assert gouda_season["style"] == "gouda"
    assert gouda_season["target_wheels"] == 80
    assert gouda_season["weekly_target_wheels_in_period"] == 8
    august_forecasts = section(august_edge_result, "forecasts")
    gouda_confidence = section(
        section(section(august_forecasts, "by_style"), "gouda"), "confidence_bp"
    )
    assert gouda_confidence["total"] == 10_000
    august_basis = section(august_edge_result, "basis")
    assert "plans" in august_basis
    assert "allocations" in august_basis
    assert "reservations" in august_basis
    assert "ingredients" in august_basis
    assert "seasonal" in august_basis
    assert "forecasts" in august_basis


def test_plan_integrity_september_tail(seeded: SeedStore) -> None:
    _august_plan_scenario(seeded)
    september_plan_result = plan_integrity_report(seeded, "2026-09")
    september_plans = section(september_plan_result, "plans")
    assert september_plans["plans"] == 0
    september_allocations = section(september_plan_result, "allocations")
    assert september_allocations["allocations"] == 0
    september_seasonal = section(september_plan_result, "seasonal")
    assert september_seasonal["approved"] == 1
    assert september_seasonal["approved_target_wheels"] == 80
    september_forecasts = section(september_plan_result, "forecasts")
    assert september_forecasts["forecasts"] == 0
    september_previous = section(september_plan_result, "previous")
    assert september_previous["period"] == "2026-08"
    assert september_previous["milk_budget_ml"] == 800_000
    assert september_previous["allocated_ml"] == 800_000
    assert september_previous["forecast_units"] == 90
    assert september_previous["budget_delta"] == -800_000
    september_cycle = section(september_plan_result, "cycle")
    assert september_cycle["milk_budget_ml"] == 0
    assert september_cycle["allocated_bp"] is None


def test_plan_integrity_september_gaps(seeded: SeedStore) -> None:
    _august_plan_scenario(seeded)
    september_gap_result = plan_integrity_report(seeded, "2026-09")
    september_gaps = section(september_gap_result, "gaps")
    assert september_gaps["labour_hours_per_plan"] is None
    assert september_gaps["milk_price_assumption_cents"] is None
    assert september_gaps["demand_elasticity_bp"] is None
    assert september_gaps["vat_cleaning_minutes"] is None
    september_reservations = section(september_gap_result, "reservations")
    assert september_reservations["reservations"] == 0
    september_ingredients = section(september_gap_result, "ingredients")
    assert september_ingredients["lines"] == 0
