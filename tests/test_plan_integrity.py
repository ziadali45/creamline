"""Plan integrity: exact budget, allocation, and season figures."""

from __future__ import annotations

from conftest import QA, SeedStore, section, seed_vat

from creamline.domain_plan_integrity import plan_integrity_report

_PLANS = (
    ("plan-may", "2026-05-04", "cheddar", 30, 3_000_000, "confirmed"),
    ("plan-jun1", "2026-06-01", "cheddar", 40, 4_000_000, "confirmed"),
    ("plan-jun2", "2026-06-08", "brie", 20, 1_500_000, "confirmed"),
    ("plan-jun3", "2026-06-15", "cheddar", 10, 1_000_000, "draft"),
)
_ALLOCATIONS = (
    ("alloc-may", "plan-may", "vat-1", "2026-05-05", 2_000_000, "made"),
    ("alloc-1", "plan-jun1", "vat-1", "2026-06-02", 1_500_000, "made"),
    ("alloc-2", "plan-jun1", "vat-2", "2026-06-03", 1_000_000, "planned"),
    ("alloc-3", "plan-jun1", "vat-1", "2026-06-04", 500_000, "cancelled"),
    ("alloc-4", "plan-jun2", "vat-2", "2026-06-09", 1_000_000, "planned"),
    ("alloc-5", "plan-jun2", "vat-1", "2026-06-10", 500_000, "made"),
)
_RESERVATIONS = (
    ("res-1", "vat-1", "2026-06-02", 1_500_000, "production", "cheddar", "used"),
    ("res-2", "vat-2", "2026-06-09", 800_000, "trial", "brie", "reserved"),
    ("res-3", "vat-1", "2026-06-20", 400_000, "cleaning", None, "released"),
    ("res-4", "vat-2", "2026-06-29", 600_000, "production", "brie", "reserved"),
)
_REQUIREMENTS = (
    ("req-1", "plan-jun1", "culture", 5_000, 3_500, "2026-06-02", "ordered"),
    ("req-2", "plan-jun1", "rennet", 2_000, 2_000, "2026-06-01", "fulfilled"),
    ("req-3", "plan-jun2", "culture", 3_000, 3_000, "2026-06-09", "calculated"),
    ("req-4", "plan-jun2", "salt", 10_000, 4_000, "2026-06-08", "ordered"),
)
_SEASONAL = (
    ("season-cheddar", "summer", 2026, "cheddar", 400, 40_000_000, 32_000_000, "approved"),
    ("season-brie", "summer", 2026, "brie", 200, 15_000_000, 12_000_000, "approved"),
    ("season-autumn", "autumn", 2026, "cheddar", 300, 30_000_000, 24_000_000, "draft"),
)
_FORECASTS = (
    ("fc-may", "cheddar", "2026-05", 400, 9000, "published"),
    ("fc-cheddar", "cheddar", "2026-06", 500, 8000, "published"),
    ("fc-brie", "brie", "2026-06", 300, 4000, "published"),
    ("fc-gouda", "gouda", "2026-06", 100, 6000, "draft"),
)


def _plan_scenario(seeded: SeedStore) -> None:
    seed_vat(seeded)
    seed_vat(seeded, "vat-2", name="Vat 2", capacity_ml=1_000_000)
    for code, week, style, wheels, budget, status in _PLANS:
        seeded.make("production_plan", code, week_start=week, style=style,
            target_wheels=wheels, milk_budget_ml=budget)  # fmt: skip
        if status != "draft":
            seeded.move("production_plan", code, status, actor=QA)
    for code, plan, vat, planned, milk, status in _ALLOCATIONS:
        seeded.make("plan_allocation", code, plan=plan, vat=vat, planned_on=planned,
            milk_ml=milk)  # fmt: skip
        if status != "planned":
            seeded.move("plan_allocation", code, status, actor=QA)
    for code, vat, reserved, milk, purpose, style, status in _RESERVATIONS:
        seeded.make("capacity_reservation", code, vat=vat, reserved_on=reserved, milk_ml=milk,
            purpose=purpose, style=style)  # fmt: skip
        if status != "reserved":
            seeded.move("capacity_reservation", code, status, actor=QA)
    for code, plan, ingredient, required, available, needed, status in _REQUIREMENTS:
        seeded.make("ingredient_requirement", code, plan=plan, ingredient=ingredient,
            required_grams=required, available_grams=available, needed_on=needed)  # fmt: skip
        if status == "ordered":
            seeded.move("ingredient_requirement", code, "ordered", actor=QA)
        elif status == "fulfilled":
            seeded.move("ingredient_requirement", code, "ordered", actor=QA)
            seeded.move("ingredient_requirement", code, "fulfilled", actor=QA)
    for code, season, year, style, wheels, budget, revenue, status in _SEASONAL:
        seeded.make("seasonal_plan", code, season=season, year=year, style=style,
            target_wheels=wheels, milk_budget_ml=budget,
            expected_revenue_cents=revenue)  # fmt: skip
        if status != "draft":
            seeded.move("seasonal_plan", code, status, actor=QA)
    for code, style, period, units, confidence, status in _FORECASTS:
        seeded.make("demand_forecast", code, style=style, period=period, forecast_units=units,
            confidence_bp=confidence, based_on="order book")  # fmt: skip
        if status != "draft":
            seeded.move("demand_forecast", code, status, actor=QA)


def test_plan_integrity_plans_and_allocations(seeded: SeedStore) -> None:
    _plan_scenario(seeded)
    june_plan_result = plan_integrity_report(seeded, "2026-06")
    plans = section(june_plan_result, "plans")
    assert plans["plans"] == 3
    assert plans["plans_by_status"] == {"confirmed": 2, "draft": 1}
    assert plans["plans_by_style"] == {"brie": 1, "cheddar": 2}
    assert plans["target_wheels"] == 70
    assert plans["milk_budget_ml"] == 6_500_000
    assert plans["plans_without_allocations"] == ["plan-jun3"]
    assert plans["plans_fully_allocated"] == ["plan-jun2"]
    by_plan = section(plans, "by_plan")
    jun1 = section(by_plan, "plan-jun1")
    assert jun1["allocated_ml"] == 2_500_000
    assert jun1["unallocated_ml"] == 1_500_000
    assert jun1["allocated_bp"] == 6250
    assert jun1["allocations"] == 2
    assert jun1["vats_used"] == 2
    assert jun1["milk_per_target_wheel_ml"] == 100_000
    assert jun1["required_grams"] == 7_000
    assert jun1["available_grams"] == 5_500
    assert jun1["shortage_grams"] == 1_500
    assert jun1["ingredient_cover_bp"] == 7857
    jun2 = section(by_plan, "plan-jun2")
    assert jun2["allocated_bp"] == 10_000
    assert jun2["shortage_grams"] == 6_000
    assert jun2["ingredient_cover_bp"] == 5385
    jun3 = section(by_plan, "plan-jun3")
    assert jun3["allocated_ml"] == 0
    assert jun3["ingredient_lines"] == 0
    assert jun3["ingredient_cover_bp"] is None
    allocated_dist = section(plans, "allocated_bp")
    assert allocated_dist["count"] == 3
    assert allocated_dist["median"] == 6250
    allocations = section(june_plan_result, "allocations")
    assert allocations["allocations"] == 5
    assert allocations["allocations_by_status"] == {
        "cancelled": 1,
        "made": 2,
        "planned": 2,
    }
    assert allocations["allocated_ml"] == 4_000_000
    assert allocations["made_ml"] == 2_000_000
    assert allocations["cancelled_ml"] == 500_000
    assert allocations["vat_days"] == 4
    assert allocations["vats_used"] == 2
    assert allocations["over_capacity_vat_days"] == []
    fill_dist = section(allocations, "vat_day_fill_bp")
    assert fill_dist["count"] == 4
    assert fill_dist["max"] == 10_000
    assert fill_dist["min"] == 2500


def test_plan_integrity_reservations_and_ingredients(seeded: SeedStore) -> None:
    _plan_scenario(seeded)
    june_plan_result = plan_integrity_report(seeded, "2026-06")
    reservations = section(june_plan_result, "reservations")
    assert reservations["reservations"] == 4
    assert reservations["reservations_by_status"] == {
        "released": 1,
        "reserved": 2,
        "used": 1,
    }
    assert reservations["reservations_by_purpose"] == {
        "cleaning": 1,
        "production": 2,
        "trial": 1,
    }
    assert reservations["reserved_ml"] == 2_900_000
    assert reservations["used_ml"] == 1_500_000
    assert reservations["released_ml"] == 400_000
    assert reservations["stale_reserved_codes"] == ["res-2", "res-4"]
    by_vat = section(reservations, "by_vat")
    assert section(by_vat, "vat-1")["reservations"] == 1
    assert section(by_vat, "vat-1")["reserved_ml"] == 1_500_000
    assert section(by_vat, "vat-1")["capacity_ml"] == 2_000_000
    assert section(by_vat, "vat-2")["reservations"] == 2
    assert section(by_vat, "vat-2")["reserved_ml"] == 1_400_000
    assert section(by_vat, "vat-2")["days_reserved"] == 2
    assert section(by_vat, "vat-2")["styles"] == ["brie"]
    ingredients = section(june_plan_result, "ingredients")
    assert ingredients["lines"] == 4
    assert ingredients["lines_by_status"] == {
        "calculated": 1,
        "fulfilled": 1,
        "ordered": 2,
    }
    assert ingredients["required_grams"] == 20_000
    assert ingredients["available_grams"] == 12_500
    assert ingredients["shortage_grams"] == 7_500
    assert ingredients["overdue_line_codes"] == ["req-1", "req-3", "req-4"]
    assert ingredients["short_ingredients"] == ["culture", "salt"]
    by_ingredient = section(ingredients, "by_ingredient")
    culture = section(by_ingredient, "culture")
    assert culture["lines"] == 2
    assert culture["plans"] == 2
    assert culture["required_grams"] == 8_000
    assert culture["available_grams"] == 6_500
    assert culture["shortage_grams"] == 1_500
    assert culture["cover_bp"] == 8125
    assert culture["earliest_needed_on"] == "2026-06-02"
    salt = section(by_ingredient, "salt")
    assert salt["shortage_grams"] == 6_000
    assert salt["cover_bp"] == 4000
    rennet = section(by_ingredient, "rennet")
    assert rennet["shortage_grams"] == 0
    assert rennet["cover_bp"] == 10_000


def test_plan_integrity_seasonal_forecasts_cycle(seeded: SeedStore) -> None:
    _plan_scenario(seeded)
    june_plan_result = plan_integrity_report(seeded, "2026-06")
    seasonal = section(june_plan_result, "seasonal")
    assert seasonal["seasonal_plans"] == 3
    assert seasonal["seasonal_by_status"] == {"approved": 2, "draft": 1}
    assert seasonal["approved"] == 2
    assert seasonal["approved_target_wheels"] == 600
    assert seasonal["approved_milk_budget_ml"] == 55_000_000
    assert seasonal["approved_expected_revenue_cents"] == 44_000_000
    assert seasonal["styles_without_seasonal_plan"] == []
    by_seasonal = section(seasonal, "by_seasonal_plan")
    cheddar_season = section(by_seasonal, "season-cheddar")
    assert cheddar_season["revenue_per_wheel_cents"] == 80_000
    assert cheddar_season["milk_per_wheel_ml"] == 100_000
    assert cheddar_season["weekly_target_wheels_in_period"] == 50
    assert cheddar_season["weekly_share_of_season_bp"] == 1250
    brie_season = section(by_seasonal, "season-brie")
    assert brie_season["weekly_target_wheels_in_period"] == 20
    assert brie_season["weekly_share_of_season_bp"] == 1000
    forecasts = section(june_plan_result, "forecasts")
    assert forecasts["forecasts"] == 3
    assert forecasts["forecasts_by_status"] == {"draft": 1, "published": 2}
    assert forecasts["published"] == 2
    assert forecasts["forecast_units"] == 800
    assert forecasts["confidence_weighted_units"] == 520
    assert forecasts["low_confidence_codes"] == ["fc-brie"]
    by_style = section(forecasts, "by_style")
    assert section(by_style, "cheddar")["weighted_units"] == 400
    assert section(by_style, "cheddar")["evidence_stated"] == 1
    assert section(by_style, "brie")["weighted_units"] == 120
    cycle = section(june_plan_result, "cycle")
    assert cycle["milk_budget_ml"] == 6_500_000
    assert cycle["allocated_ml"] == 4_000_000
    assert cycle["unallocated_ml"] == 2_500_000
    assert cycle["allocated_bp"] == 6154
    assert cycle["target_wheels"] == 70
    assert cycle["ingredient_shortage_grams"] == 7_500
    assert cycle["forecast_units"] == 800
    assert cycle["forecast_per_target_wheel_x100"] == 1142
    previous = section(june_plan_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["milk_budget_ml"] == 3_000_000
    assert previous["allocated_ml"] == 2_000_000
    assert previous["forecast_units"] == 400
    assert previous["budget_delta"] == 3_500_000
    assert previous["allocated_delta"] == 2_000_000
    gaps = section(june_plan_result, "gaps")
    assert gaps["labour_hours_per_plan"] is None
    assert gaps["demand_elasticity_bp"] is None
    basis = section(june_plan_result, "basis")
    assert set(basis) == {
        "cohort",
        "plans",
        "allocations",
        "reservations",
        "ingredients",
        "seasonal",
        "forecasts",
        "previous",
    }
