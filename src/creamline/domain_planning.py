"""Planning domain rules: budget-bound vat allocations.

Allocations exist only under confirmed plans, fall inside the
plan week, fit the vat, and sum live against the milk budget.
Completion reports allocated versus budget and wheels targeted.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import merged_summary, pick
from creamline.units import date_of


def allocated_ml(store: Store, plan_code: str) -> int:
    return sum(
        int(row["milk_ml"] or 0)
        for row in store.all_records("plan_allocation", filters={"plan": plan_code})
        if row["status"] in ("planned", "made")
    )


def _allocation_validate(store: Store, values: Record, existing: Record | None) -> None:
    plan = store.find("production_plan", str(values.get("plan")))
    if plan is None:
        return
    if existing is None:
        require_status(plan, "confirmed", "plan_not_confirmed", "confirm before allocating")
    week_start = date_of(plan["week_start"])
    planned = date_of(values.get("planned_on"))
    if week_start and planned and not (week_start <= planned <= week_start + timedelta(days=6)):
        raise conflict(
            "allocation_outside_week",
            f"allocation on {planned} falls outside plan week "
            f"{week_start} to {week_start + timedelta(days=6)}",
        )
    vat = store.find("cheese_vat", str(values.get("vat")))
    if vat is not None and int(values.get("milk_ml") or 0) > int(vat["capacity_ml"] or 0):
        raise conflict(
            "allocation_exceeds_vat",
            f"allocation {values.get('milk_ml')} ml exceeds vat "
            f"{vat['code']!r} capacity {vat['capacity_ml']} ml",
        )
    live = allocated_ml(store, str(plan["code"]))
    if existing is not None and existing["status"] in ("planned", "made"):
        live -= int(existing["milk_ml"] or 0)
    if live + int(values.get("milk_ml") or 0) > int(plan["milk_budget_ml"] or 0):
        raise conflict(
            "plan_budget_exceeded",
            f"allocations would reach {live + int(values.get('milk_ml') or 0)} ml "
            f"against plan budget {plan['milk_budget_ml']} ml",
        )


def plan_position(store: Store, plan_code: str) -> dict[str, object]:
    plan = store.get("production_plan", plan_code)
    budget = int(plan["milk_budget_ml"] or 0)
    live = [
        row
        for row in store.all_records("plan_allocation", filters={"plan": plan_code})
        if row["status"] in ("planned", "made")
    ]
    allocated = sum(int(row["milk_ml"] or 0) for row in live)
    rows = [pick(row, "code", "vat", "planned_on", "milk_ml", "status") for row in live]
    rows.sort(key=lambda row: (str(row["planned_on"]), str(row["code"])))
    return {
        "plan": plan["code"],
        **pick(plan, "style", "status", "week_start", "target_wheels"),
        "milk_budget_ml": budget,
        "allocated_ml": allocated,
        "remaining_ml": budget - allocated,
        "allocations": rows,
    }


def planning_summary(store: Store, today: date) -> dict[str, object]:
    confirmed = store.all_records("production_plan", filters={"status": "confirmed"})
    confirmed_codes = {str(row["code"]) for row in confirmed}
    allocated = sum(
        int(row["milk_ml"] or 0)
        for row in store.all_records("plan_allocation")
        if row["status"] in ("planned", "made") and str(row["plan"]) in confirmed_codes
    )
    return merged_summary(
        store,
        {
            "confirmed_budget_ml": sum(int(row["milk_budget_ml"] or 0) for row in confirmed),
            "confirmed_allocated_ml": allocated,
            "target_wheels": sum(int(row["target_wheels"] or 0) for row in confirmed),
        },
        plans="production_plan",
        allocations="plan_allocation",
    )


register("plan_allocation", validate=_allocation_validate)
