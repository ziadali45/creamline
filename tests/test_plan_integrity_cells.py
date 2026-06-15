"""Plan integrity cells: distributions and per-plan detail."""

from __future__ import annotations

from conftest import SeedStore, section
from test_plan_integrity import _plan_scenario
from test_plan_integrity_edges import _august_plan_scenario

from creamline.domain_plan_integrity import plan_integrity_report


def test_plan_integrity_june_distributions(seeded: SeedStore) -> None:
    _plan_scenario(seeded)
    june_cells_result = plan_integrity_report(seeded, "2026-06")
    plans = section(june_cells_result, "plans")
    allocated_dist = section(plans, "allocated_bp")
    assert allocated_dist["count"] == 3
    assert allocated_dist["total"] == 16_250
    assert allocated_dist["min"] == 0
    assert allocated_dist["max"] == 10_000
    by_plan = section(plans, "by_plan")
    assert section(by_plan, "plan-jun1")["week_start"] == "2026-06-01"
    assert section(by_plan, "plan-jun1")["style"] == "cheddar"
    assert section(by_plan, "plan-jun1")["status"] == "confirmed"
    assert section(by_plan, "plan-jun1")["target_wheels"] == 40
    assert section(by_plan, "plan-jun1")["milk_budget_ml"] == 4_000_000
    assert section(by_plan, "plan-jun1")["ingredient_lines"] == 2
    assert section(by_plan, "plan-jun2")["week_start"] == "2026-06-08"
    assert section(by_plan, "plan-jun2")["vats_used"] == 2
    assert section(by_plan, "plan-jun2")["milk_per_target_wheel_ml"] == 75_000
    assert section(by_plan, "plan-jun2")["required_grams"] == 13_000
    assert section(by_plan, "plan-jun2")["available_grams"] == 7_000
    assert section(by_plan, "plan-jun3")["status"] == "draft"
    assert section(by_plan, "plan-jun3")["target_wheels"] == 10
    allocations = section(june_cells_result, "allocations")
    milk_dist = section(allocations, "milk_per_allocation_ml")
    assert milk_dist["count"] == 4
    assert milk_dist["total"] == 4_000_000
    assert milk_dist["median"] == 1_000_000
    assert milk_dist["min"] == 500_000
    assert milk_dist["max"] == 1_500_000
    assert allocations["allocations_by_vat"] == {"vat-1": 2, "vat-2": 2}
    fill_dist = section(allocations, "vat_day_fill_bp")
    assert fill_dist["total"] == 30_000
    assert fill_dist["median"] == 8_750
    reservations = section(june_cells_result, "reservations")
    by_vat = section(reservations, "by_vat")
    assert section(by_vat, "vat-1")["days_reserved"] == 1
    assert section(by_vat, "vat-1")["purposes"] == {"production": 1}
    assert section(by_vat, "vat-1")["styles"] == ["cheddar"]
    assert section(by_vat, "vat-2")["capacity_ml"] == 1_000_000
    assert section(by_vat, "vat-2")["purposes"] == {"production": 1, "trial": 1}
    ingredients = section(june_cells_result, "ingredients")
    by_ingredient = section(ingredients, "by_ingredient")
    assert section(by_ingredient, "culture")["statuses"] == {
        "calculated": 1,
        "ordered": 1,
    }
    assert section(by_ingredient, "rennet")["earliest_needed_on"] == "2026-06-01"
    assert section(by_ingredient, "salt")["lines"] == 1
    assert section(by_ingredient, "salt")["plans"] == 1
    seasonal = section(june_cells_result, "seasonal")
    by_seasonal = section(seasonal, "by_seasonal_plan")
    assert section(by_seasonal, "season-cheddar")["season"] == "summer"
    assert section(by_seasonal, "season-cheddar")["year"] == 2026
    assert section(by_seasonal, "season-brie")["milk_per_wheel_ml"] == 75_000
    assert section(by_seasonal, "season-brie")["revenue_per_wheel_cents"] == 60_000
    forecasts = section(june_cells_result, "forecasts")
    by_style = section(forecasts, "by_style")
    cheddar_confidence = section(section(by_style, "cheddar"), "confidence_bp")
    assert cheddar_confidence["count"] == 1
    assert cheddar_confidence["total"] == 8000
    assert section(by_style, "brie")["forecast_units"] == 300
    assert section(by_style, "brie")["evidence_stated"] == 1


def test_plan_integrity_august_cells(seeded: SeedStore) -> None:
    _august_plan_scenario(seeded)
    august_cells_result = plan_integrity_report(seeded, "2026-08")
    plans = section(august_cells_result, "plans")
    assert plans["plans_by_status"] == {"confirmed": 1}
    assert plans["plans_by_style"] == {"gouda": 1}
    assert plans["target_wheels"] == 8
    assert plans["milk_budget_ml"] == 800_000
    august_plan = section(section(plans, "by_plan"), "plan-aug")
    assert august_plan["week_start"] == "2026-08-03"
    assert august_plan["allocations"] == 1
    assert august_plan["vats_used"] == 1
    assert august_plan["required_grams"] == 1_000
    assert august_plan["available_grams"] == 1_500
    allocations = section(august_cells_result, "allocations")
    assert allocations["allocations_by_status"] == {"made": 1}
    assert allocations["vat_days"] == 1
    assert allocations["vats_used"] == 1
    assert allocations["cancelled_ml"] == 0
    reservations = section(august_cells_result, "reservations")
    assert reservations["reservations_by_purpose"] == {"trial": 1}
    assert reservations["used_ml"] == 0
    assert reservations["released_ml"] == 0
    august_vat = section(section(reservations, "by_vat"), "vat-aug")
    assert august_vat["capacity_ml"] == 800_000
    assert august_vat["styles"] == ["gouda"]
    ingredients = section(august_cells_result, "ingredients")
    assert ingredients["lines_by_status"] == {"fulfilled": 1}
    assert ingredients["required_grams"] == 1_000
    assert ingredients["available_grams"] == 1_500
    seasonal = section(august_cells_result, "seasonal")
    assert seasonal["approved_target_wheels"] == 80
    assert seasonal["approved_milk_budget_ml"] == 8_000_000
    assert seasonal["approved_expected_revenue_cents"] == 5_600_000
    assert seasonal["styles_without_seasonal_plan"] == []
    forecasts = section(august_cells_result, "forecasts")
    assert forecasts["forecasts_by_status"] == {"published": 1}
    assert forecasts["forecast_units"] == 90
    gouda_forecast = section(section(forecasts, "by_style"), "gouda")
    assert gouda_forecast["weighted_units"] == 90
    assert gouda_forecast["evidence_stated"] == 1
    cycle = section(august_cells_result, "cycle")
    assert cycle["unallocated_ml"] == 0
    assert cycle["ingredient_shortage_grams"] == 0
    assert cycle["forecast_units"] == 90


def test_plan_integrity_june_cycle_detail(seeded: SeedStore) -> None:
    _plan_scenario(seeded)
    june_detail_result = plan_integrity_report(seeded, "2026-06")
    june_cycle = section(june_detail_result, "cycle")
    assert june_cycle["milk_budget_ml"] == 6_500_000
    assert june_cycle["allocated_ml"] == 4_000_000
    assert june_cycle["unallocated_ml"] == 2_500_000
    assert june_cycle["allocated_bp"] == 6154
    assert june_cycle["target_wheels"] == 70
    assert june_cycle["ingredient_shortage_grams"] == 7_500
    assert june_cycle["forecast_units"] == 800
    june_plans = section(june_detail_result, "plans")
    june_by_plan = section(june_plans, "by_plan")
    assert section(june_by_plan, "plan-jun3")["allocated_bp"] == 0
    assert section(june_by_plan, "plan-jun3")["unallocated_ml"] == 1_000_000
    assert section(june_by_plan, "plan-jun3")["milk_per_target_wheel_ml"] == 100_000
    june_reservations = section(june_detail_result, "reservations")
    assert june_reservations["reservations"] == 4
    assert june_reservations["reserved_ml"] == 2_900_000
    june_ingredients = section(june_detail_result, "ingredients")
    assert june_ingredients["lines"] == 4
    assert june_ingredients["required_grams"] == 20_000
    june_seasonal = section(june_detail_result, "seasonal")
    assert june_seasonal["approved"] == 2
    june_forecasts = section(june_detail_result, "forecasts")
    assert june_forecasts["published"] == 2
    assert june_forecasts["confidence_weighted_units"] == 520
    june_previous = section(june_detail_result, "previous")
    assert june_previous["forecast_units"] == 400
    june_gaps = section(june_detail_result, "gaps")
    assert june_gaps["labour_hours_per_plan"] is None
    assert june_gaps["milk_price_assumption_cents"] is None
    assert june_gaps["demand_elasticity_bp"] is None
    assert june_gaps["vat_cleaning_minutes"] is None


def test_plan_integrity_august_cycle_detail(seeded: SeedStore) -> None:
    _august_plan_scenario(seeded)
    august_detail_result = plan_integrity_report(seeded, "2026-08")
    august_cycle = section(august_detail_result, "cycle")
    assert august_cycle["milk_budget_ml"] == 800_000
    assert august_cycle["allocated_ml"] == 800_000
    assert august_cycle["allocated_bp"] == 10_000
    assert august_cycle["target_wheels"] == 8
    august_allocations = section(august_detail_result, "allocations")
    august_milk_dist = section(august_allocations, "milk_per_allocation_ml")
    assert august_milk_dist["count"] == 1
    assert august_milk_dist["total"] == 800_000
    assert august_allocations["allocations_by_vat"] == {"vat-aug": 1}
    august_reservations = section(august_detail_result, "reservations")
    assert august_reservations["reservations_by_status"] == {"reserved": 1}
    august_ingredients = section(august_detail_result, "ingredients")
    august_culture = section(section(august_ingredients, "by_ingredient"), "culture")
    assert august_culture["cover_bp"] == 15_000
    assert august_culture["earliest_needed_on"] == "2026-08-03"
    august_previous = section(august_detail_result, "previous")
    assert august_previous["allocated_ml"] == 0
    assert august_previous["forecast_units"] == 0
    assert august_previous["budget_delta"] == 800_000
    assert august_previous["allocated_delta"] == 800_000
