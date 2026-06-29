"""Cell builders for plan integrity reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field, per_of


def plan_cells(
    plans: list[Record], allocations: list[Record], requirements: list[Record]
) -> dict[str, object]:
    """One row per plan: budget drawn, ingredients covered."""
    allocations_by_plan = grouped_by(allocations, "plan")
    requirements_by_plan = grouped_by(requirements, "plan")
    plan_rows: dict[str, dict[str, object]] = {}
    for plan in sorted(plans, key=lambda row: str(row["code"])):
        plan_code = str(plan["code"])
        own_allocations = [
            row for row in allocations_by_plan.get(plan_code, []) if row["status"] != "cancelled"
        ]
        own_requirements = requirements_by_plan.get(plan_code, [])
        budget_ml = int_field(plan, "milk_budget_ml")
        allocated_ml = total_of(own_allocations, "milk_ml")
        required_grams = total_of(own_requirements, "required_grams")
        available_grams = total_of(own_requirements, "available_grams")
        plan_rows[plan_code] = {
            "week_start": str(plan["week_start"]),
            "style": str(plan["style"]),
            "status": str(plan["status"]),
            "target_wheels": int_field(plan, "target_wheels"),
            "milk_budget_ml": budget_ml,
            "allocated_ml": allocated_ml,
            "unallocated_ml": budget_ml - allocated_ml,
            "allocated_bp": ratio_bp_or_none(allocated_ml, budget_ml),
            "allocations": len(own_allocations),
            "vats_used": len({str(row["vat"]) for row in own_allocations}),
            "milk_per_target_wheel_ml": per_of(budget_ml, int_field(plan, "target_wheels")),
            "ingredient_lines": len(own_requirements),
            "required_grams": required_grams,
            "available_grams": available_grams,
            "shortage_grams": max(0, required_grams - available_grams),
            "ingredient_cover_bp": ratio_bp_or_none(available_grams, required_grams),
        }
    return {
        "plans": len(plans),
        "plans_by_status": count_by(plans, "status"),
        "plans_by_style": count_by(plans, "style"),
        "target_wheels": total_of(plans, "target_wheels"),
        "milk_budget_ml": total_of(plans, "milk_budget_ml"),
        "by_plan": plan_rows,
        "plans_without_allocations": sorted(
            code for code, row in plan_rows.items() if int(str(row["allocations"])) == 0
        ),
        "plans_fully_allocated": sorted(
            code for code, row in plan_rows.items() if int(str(row["unallocated_ml"])) == 0
        ),
        "allocated_bp": distribution(
            int(str(row["allocated_bp"]))
            for row in plan_rows.values()
            if row["allocated_bp"] is not None
        ),
    }


def allocation_cells(allocations: list[Record], vats: dict[str, Record]) -> dict[str, object]:
    """Vat allocations dated in the period, against vat capacity."""
    live_allocations = [row for row in allocations if row["status"] != "cancelled"]
    made_allocations = [row for row in allocations if row["status"] == "made"]
    by_vat_day: dict[tuple[str, str], int] = {}
    for row in live_allocations:
        key = (str(row["vat"]), str(row["planned_on"]))
        by_vat_day[key] = by_vat_day.get(key, 0) + int_field(row, "milk_ml")
    over_capacity = sorted(
        f"{vat}@{day}"
        for (vat, day), milk_ml in by_vat_day.items()
        if milk_ml > int_field(vats.get(vat, {}), "capacity_ml")
    )
    fill_bp = [
        milk_ml * 10_000 // int_field(vats.get(vat, {}), "capacity_ml")
        for (vat, _day), milk_ml in by_vat_day.items()
        if int_field(vats.get(vat, {}), "capacity_ml")
    ]
    return {
        "allocations": len(allocations),
        "allocations_by_status": count_by(allocations, "status"),
        "allocated_ml": total_of(live_allocations, "milk_ml"),
        "made_ml": total_of(made_allocations, "milk_ml"),
        "cancelled_ml": total_of(
            [row for row in allocations if row["status"] == "cancelled"], "milk_ml"
        ),
        "vat_days": len(by_vat_day),
        "vats_used": len({str(row["vat"]) for row in live_allocations}),
        "over_capacity_vat_days": over_capacity,
        "vat_day_fill_bp": distribution(fill_bp),
        "milk_per_allocation_ml": distribution(
            int_field(row, "milk_ml") for row in live_allocations
        ),
        "allocations_by_vat": count_by(live_allocations, "vat"),
    }


def reservation_cells(
    reservations: list[Record], vats: dict[str, Record], plan_end: date
) -> dict[str, object]:
    """Vat reservations in the period, by purpose and fill."""
    live_reservations = [row for row in reservations if row["status"] != "released"]
    stale_reservations = [
        row
        for row in reservations
        if row["status"] == "reserved"
        and (reserved := date_of(row.get("reserved_on"))) is not None
        and reserved < plan_end
    ]
    by_vat: dict[str, object] = {}
    for vat, group in sorted(grouped_by(live_reservations, "vat").items()):
        vat_capacity = int_field(vats.get(vat, {}), "capacity_ml")
        by_vat[vat] = {
            "reservations": len(group),
            "reserved_ml": total_of(group, "milk_ml"),
            "capacity_ml": vat_capacity,
            "days_reserved": len({str(row["reserved_on"]) for row in group}),
            "purposes": count_by(group, "purpose"),
            "styles": sorted({str(row["style"]) for row in group if row.get("style")}),
        }
    return {
        "reservations": len(reservations),
        "reservations_by_status": count_by(reservations, "status"),
        "reservations_by_purpose": count_by(reservations, "purpose"),
        "reserved_ml": total_of(live_reservations, "milk_ml"),
        "used_ml": total_of([row for row in reservations if row["status"] == "used"], "milk_ml"),
        "released_ml": total_of(
            [row for row in reservations if row["status"] == "released"], "milk_ml"
        ),
        "stale_reserved_codes": sorted(str(row["code"]) for row in stale_reservations),
        "by_vat": by_vat,
    }


def ingredient_cells(requirements: list[Record], plan_end: date) -> dict[str, object]:
    """Ingredient requirements of the period's plans, shortage stated."""
    plan_cells: dict[str, dict[str, object]] = {}
    for ingredient, group in sorted(grouped_by(requirements, "ingredient").items()):
        ingredient_required = total_of(group, "required_grams")
        ingredient_available = total_of(group, "available_grams")
        plan_cells[ingredient] = {
            "lines": len(group),
            "plans": len({str(row["plan"]) for row in group}),
            "required_grams": ingredient_required,
            "available_grams": ingredient_available,
            "shortage_grams": max(0, ingredient_required - ingredient_available),
            "cover_bp": ratio_bp_or_none(ingredient_available, ingredient_required),
            "statuses": count_by(group, "status"),
            "earliest_needed_on": min(str(row["needed_on"]) for row in group),
        }
    overdue_lines = [
        row
        for row in requirements
        if row["status"] in ("calculated", "ordered")
        and (needed := date_of(row.get("needed_on"))) is not None
        and needed < plan_end
    ]
    return {
        "lines": len(requirements),
        "lines_by_status": count_by(requirements, "status"),
        "required_grams": total_of(requirements, "required_grams"),
        "available_grams": total_of(requirements, "available_grams"),
        "shortage_grams": sum(
            max(0, int_field(row, "required_grams") - int_field(row, "available_grams"))
            for row in requirements
        ),
        "by_ingredient": plan_cells,
        "overdue_line_codes": sorted(str(row["code"]) for row in overdue_lines),
        "short_ingredients": sorted(
            name for name, cell in plan_cells.items() if int(str(cell["shortage_grams"])) > 0
        ),
    }


def seasonal_cells(seasonal: list[Record], plans: list[Record]) -> dict[str, object]:
    """Approved seasonal plans against the period's weekly plans."""
    approved = [row for row in seasonal if row["status"] == "approved"]
    weekly_by_style: dict[str, int] = {}
    for plan in plans:
        style = str(plan["style"])
        weekly_by_style[style] = weekly_by_style.get(style, 0) + int_field(plan, "target_wheels")
    plan_cells: dict[str, object] = {}
    for row in sorted(approved, key=lambda item: str(item["code"])):
        style = str(row["style"])
        seasonal_wheels = int_field(row, "target_wheels")
        plan_cells[str(row["code"])] = {
            "season": str(row["season"]),
            "year": int_field(row, "year"),
            "style": style,
            "target_wheels": seasonal_wheels,
            "milk_budget_ml": int_field(row, "milk_budget_ml"),
            "expected_revenue_cents": int_field(row, "expected_revenue_cents"),
            "revenue_per_wheel_cents": per_of(
                int_field(row, "expected_revenue_cents"), seasonal_wheels
            ),
            "milk_per_wheel_ml": per_of(int_field(row, "milk_budget_ml"), seasonal_wheels),
            "weekly_target_wheels_in_period": weekly_by_style.get(style, 0),
            "weekly_share_of_season_bp": ratio_bp_or_none(
                weekly_by_style.get(style, 0), seasonal_wheels
            ),
        }
    return {
        "seasonal_plans": len(seasonal),
        "seasonal_by_status": count_by(seasonal, "status"),
        "approved": len(approved),
        "approved_target_wheels": total_of(approved, "target_wheels"),
        "approved_milk_budget_ml": total_of(approved, "milk_budget_ml"),
        "approved_expected_revenue_cents": total_of(approved, "expected_revenue_cents"),
        "by_seasonal_plan": plan_cells,
        "styles_without_seasonal_plan": sorted(
            {str(plan["style"]) for plan in plans} - {str(row["style"]) for row in approved}
        ),
    }


def forecast_cells(forecasts: list[Record]) -> dict[str, object]:
    """Published demand forecasts, confidence-weighted."""
    published = [row for row in forecasts if row["status"] == "published"]
    weighted_units = sum(
        int_field(row, "forecast_units") * int_field(row, "confidence_bp") // 10_000
        for row in published
    )
    plan_cells: dict[str, object] = {}
    for style, group in sorted(grouped_by(published, "style").items()):
        style_units = total_of(group, "forecast_units")
        plan_cells[style] = {
            "forecasts": len(group),
            "forecast_units": style_units,
            "confidence_bp": distribution(int_field(row, "confidence_bp") for row in group),
            "weighted_units": sum(
                int_field(row, "forecast_units") * int_field(row, "confidence_bp") // 10_000
                for row in group
            ),
            "evidence_stated": sum(1 for row in group if row.get("based_on")),
        }
    return {
        "forecasts": len(forecasts),
        "forecasts_by_status": count_by(forecasts, "status"),
        "published": len(published),
        "forecast_units": total_of(published, "forecast_units"),
        "confidence_weighted_units": weighted_units,
        "by_style": plan_cells,
        "low_confidence_codes": sorted(
            str(row["code"]) for row in published if int_field(row, "confidence_bp") < 5000
        ),
    }
