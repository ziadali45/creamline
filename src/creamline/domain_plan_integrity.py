"""Plan integrity: weekly plans, allocations, and seasons agreed.

Capacity analytics state plan against make; seasonal capacity
sums approved seasons. Neither agrees a weekly plan's budget
with its allocations and ingredient lines, nor reservations
with vat capacity, nor the season with the weeks inside it.
This report makes those agreements for a period. No labour
hours per plan, milk price assumption, or demand elasticity
are recorded: those figures are ``None``.
"""

from __future__ import annotations

from creamline.domain_plan_sections import (
    allocation_cells,
    forecast_cells,
    ingredient_cells,
    plan_cells,
    reservation_cells,
    seasonal_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period, ratio_bp_or_none, total_of
from creamline.units import period_bounds, previous_period

_PLAN_BASIS = {
    "cohort": "plans whose week starts in the period; allocations and reservations "
    "dated in it; forecasts for it",
    "plans": "live allocations draw against the milk budget; cancelled frees milk",
    "allocations": "vat-day milk against the vat's recorded capacity",
    "reservations": "live reservations by purpose; stale means still reserved before period end",
    "ingredients": "required against available grams on the period plans' lines",
    "seasonal": "approved seasonal plans against weekly target wheels in the period",
    "forecasts": "published forecasts weighted by stated confidence",
    "previous": "the same plan, allocation, and forecast derivations over the previous period",
}

_PLAN_GAPS = {
    "labour_hours_per_plan": None,
    "milk_price_assumption_cents": None,
    "demand_elasticity_bp": None,
    "vat_cleaning_minutes": None,
}


def _plan_headline(store: Store, period: str) -> dict[str, int]:
    """Plan budget, allocated milk, and forecast units for a period."""
    headline_plans = in_period(store.all_records("production_plan"), "week_start", period)
    headline_allocations = [
        row
        for row in in_period(store.all_records("plan_allocation"), "planned_on", period)
        if row["status"] != "cancelled"
    ]
    headline_forecasts = [
        row
        for row in store.all_records("demand_forecast")
        if row["period"] == period and row["status"] == "published"
    ]
    return {
        "milk_budget_ml": total_of(headline_plans, "milk_budget_ml"),
        "allocated_ml": total_of(headline_allocations, "milk_ml"),
        "forecast_units": total_of(headline_forecasts, "forecast_units"),
    }


def plan_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Weekly plan, allocation, reservation, and season agreement."""
    _plan_start, plan_end = period_bounds(period)
    plans = in_period(store.all_records("production_plan"), "week_start", period)
    plan_codes = {str(plan["code"]) for plan in plans}
    allocations = in_period(store.all_records("plan_allocation"), "planned_on", period)
    requirements = [
        row for row in store.all_records("ingredient_requirement") if str(row["plan"]) in plan_codes
    ]
    reservations = in_period(store.all_records("capacity_reservation"), "reserved_on", period)
    seasonal = store.all_records("seasonal_plan")
    forecasts = [row for row in store.all_records("demand_forecast") if row["period"] == period]
    vats = {str(row["code"]): row for row in store.all_records("cheese_vat")}
    headline = _plan_headline(store, period)
    previous = _plan_headline(store, previous_period(period))
    plan_section = plan_cells(plans, allocations, requirements)
    ingredient_section = ingredient_cells(requirements, plan_end)
    plan_sections: dict[str, object] = {
        "plans": plan_section,
        "allocations": allocation_cells(allocations, vats),
        "reservations": reservation_cells(reservations, vats, plan_end),
        "ingredients": ingredient_section,
        "seasonal": seasonal_cells(seasonal, plans),
        "forecasts": forecast_cells(forecasts),
        "cycle": {
            "milk_budget_ml": headline["milk_budget_ml"],
            "allocated_ml": headline["allocated_ml"],
            "unallocated_ml": headline["milk_budget_ml"] - headline["allocated_ml"],
            "allocated_bp": ratio_bp_or_none(headline["allocated_ml"], headline["milk_budget_ml"]),
            "target_wheels": plan_section["target_wheels"],
            "ingredient_shortage_grams": ingredient_section["shortage_grams"],
            "forecast_units": headline["forecast_units"],
            "forecast_per_target_wheel_x100": (
                headline["forecast_units"] * 100 // int(str(plan_section["target_wheels"]))
                if int(str(plan_section["target_wheels"]))
                else None
            ),
        },
        "previous": previous_section(
            period,
            previous,
            budget_delta=headline["milk_budget_ml"] - previous["milk_budget_ml"],
            allocated_delta=headline["allocated_ml"] - previous["allocated_ml"],
        ),
    }
    return analytics_report(period, _PLAN_BASIS, plan_sections, gaps=dict(_PLAN_GAPS))
