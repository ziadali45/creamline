"""Capacity and forecast analytics: plan against make, vat load, risk.

Plans are confirmed/completed plans whose week starts in the period (draft and
abandoned excluded); actuals are batches started in the period, completed
judging a style, any past planned loading its vat. Packed units join lots by
exact product name; forecasts are monthly (MAPE/bias over actual packed,
zero-actual named/excluded), weekly view is plan budget vs completed-batch
milk by ISO week. Vat utilisation is batch milk over capacity x calendar
days; ingredient risk is required vs available grams, expiring lots
name-matched but doses/ml cannot offset grams; bottleneck is closed downtime
over period minutes, open stoppages named, turnaround alongside.
"""

from __future__ import annotations

from datetime import timedelta

from creamline.declarations import Record
from creamline.domain_operations_plant import downtime_minutes
from creamline.domain_planning_depth import packed_units_by_style, shortage_grams
from creamline.store_api import Store
from creamline.summaries import grouped_by, period_report, period_rows, ratio_bp_or_none
from creamline.units import date_of, period_bounds, ratio_bp

LOAD_STATUSES = ("filling", "ripening", "cutting", "cooking", "draining", "completed")


def _total(rows: list[Record], field: str) -> int:
    return sum(int(str(row[field] or 0)) for row in rows)


def _only(rows: list[Record], *statuses: str) -> list[Record]:
    return [row for row in rows if row["status"] in statuses]


def _style_rows(
    plans: list[Record],
    allocations: list[Record],
    batches: list[Record],
    packed: dict[str, int],
) -> list[dict[str, object]]:
    plan_style = {str(plan["code"]): str(plan["style"]).lower() for plan in plans}
    known = [a for a in allocations if str(a["plan"]) in plan_style]
    allocated = {
        style: _total(rows, "milk_ml")
        for style, rows in grouped_by(known, lambda a: plan_style[str(a["plan"])]).items()
    }
    plans_by_style = grouped_by(plans, lambda plan: str(plan["style"]).lower())
    batches_by_style = grouped_by(batches, lambda batch: str(batch["cheese_style"]).lower())
    return [
        _style_row(
            style,
            plans_by_style.get(style, []),
            batches_by_style.get(style, []),
            allocated.get(style, 0),
            packed.get(style, 0),
        )
        for style in sorted(set(plans_by_style) | set(batches_by_style))
    ]


def _style_row(
    style: str,
    style_plans: list[Record],
    style_batches: list[Record],
    allocated_ml: int,
    packed_units: int,
) -> dict[str, object]:
    budget = _total(style_plans, "milk_budget_ml")
    actual_milk = _total(style_batches, "milk_volume_ml")
    target = _total(style_plans, "target_wheels")
    return {
        "style": style,
        "target_wheels": target,
        "milk_budget_ml": budget,
        "allocated_ml": allocated_ml,
        "allocation_bp": ratio_bp_or_none(allocated_ml, budget),
        "completed_batches": len(style_batches),
        "actual_milk_ml": actual_milk,
        "milk_variance_ml": actual_milk - budget,
        "milk_variance_bp": ratio_bp_or_none(actual_milk - budget, budget),
        "actual_cheese_grams": _total(style_batches, "actual_cheese_grams"),
        "packed_units": packed_units,
        "packed_vs_target_bp": ratio_bp_or_none(packed_units, target),
    }


def _forecast_style_row(forecast: Record, actual: int) -> dict[str, object]:
    forecast_units = int(str(forecast["forecast_units"] or 0))
    error = forecast_units - actual
    return {
        "style": str(forecast["style"]).lower(),
        "forecast_units": forecast_units,
        "actual_packed_units": actual,
        "error_units": error,
        "bias_bp": ratio_bp(error, actual) if actual else None,
        "abs_error_bp": ratio_bp(abs(error), actual) if actual else None,
    }


def _forecast_cell(forecasts: list[Record], packed: dict[str, int]) -> dict[str, object]:
    rows = [
        _forecast_style_row(forecast, packed.get(str(forecast["style"]).lower(), 0))
        for forecast in sorted(forecasts, key=lambda row: str(row["style"]).lower())
    ]
    errors = [int(str(row["abs_error_bp"])) for row in rows if row["abs_error_bp"] is not None]
    total_forecast = sum(int(str(row["forecast_units"])) for row in rows)
    total_actual = sum(int(str(row["actual_packed_units"])) for row in rows)
    return {
        "by_style": rows,
        "mape_bp": sum(errors) // len(errors) if errors else None,
        "bias_bp": ratio_bp_or_none(total_forecast - total_actual, total_actual),
        "zero_actual_styles": [row["style"] for row in rows if not row["actual_packed_units"]],
    }


def _vat_row(
    vat: Record, vat_batches: list[Record], reserved_ml: int, days: int
) -> dict[str, object]:
    capacity = int(str(vat["capacity_ml"] or 0))
    batch_milk = _total(vat_batches, "milk_volume_ml")
    return {
        "vat": vat["code"],
        "batches": len(vat_batches),
        "batch_milk_ml": batch_milk,
        "utilisation_bp": ratio_bp_or_none(batch_milk, capacity * days),
        "mean_fill_bp": ratio_bp_or_none(batch_milk, capacity * len(vat_batches)),
        "reserved_bp": ratio_bp_or_none(reserved_ml, capacity * days),
    }


def _vat_rows(
    vats: list[Record], batches: list[Record], reservations: list[Record], days: int
) -> list[dict[str, object]]:
    batches_by_vat = grouped_by(batches, "vat")
    reservations_by_vat = grouped_by(reservations, "vat")
    return [
        _vat_row(
            vat,
            batches_by_vat.get(str(vat["code"]), []),
            _total(reservations_by_vat.get(str(vat["code"]), []), "milk_ml"),
            days,
        )
        for vat in sorted(vats, key=lambda row: str(row["code"]))
    ]


def _ingredient_row(ingredient: str, lines: list[Record]) -> dict[str, object]:
    required = _total(lines, "required_grams")
    available = _total(lines, "available_grams")
    return {
        "ingredient": ingredient,
        "required_grams": required,
        "available_grams": available,
        "shortage_grams": sum(shortage_grams(line) for line in lines),
        "coverage_bp": ratio_bp_or_none(available, required),
    }


def _expiring_row(kind: str, lot: Record, ingredient: str, needed_on: str) -> dict[str, object]:
    return {
        "lot": lot["code"],
        "kind": kind,
        "expires_on": lot["expires_on"],
        "ingredient": ingredient,
        "needed_on": needed_on,
    }


def _ingredient_cell(
    requirements: list[Record], cultures: list[Record], rennet: list[Record]
) -> dict[str, object]:
    by_ingredient = grouped_by(requirements, lambda row: str(row["ingredient"]).lower())
    rows = [
        _ingredient_row(ingredient, by_ingredient[ingredient])
        for ingredient in sorted(by_ingredient)
    ]
    at_risk = sorted(
        (row for row in requirements if shortage_grams(row) > 0),
        key=lambda row: (-shortage_grams(row), str(row["needed_on"])),
    )
    lots = [("starter_culture", lot) for lot in cultures] + [("rennet_lot", lot) for lot in rennet]
    expiring = [
        _expiring_row(kind, lot, ingredient, needed)
        for kind, lot in lots
        for ingredient, lines in by_ingredient.items()
        if (needed := min(str(line["needed_on"]) for line in lines))
        and (ingredient in str(lot["name"]).lower() or str(lot["name"]).lower() in ingredient)
        and str(lot["expires_on"]) < needed
    ]
    return {
        "by_ingredient": rows,
        "at_risk": [
            {
                "requirement": row["code"],
                "ingredient": row["ingredient"],
                "needed_on": row["needed_on"],
                "shortage_grams": shortage_grams(row),
            }
            for row in at_risk
        ],
        "total_shortage_grams": sum(int(str(row["shortage_grams"])) for row in rows),
        "expiring_before_use": expiring,
    }


def _equipment_row(code: str, events: list[Record], days: int) -> dict[str, object]:
    minutes = sum(downtime_minutes(event) or 0 for event in events)
    return {
        "equipment": code,
        "downtime_minutes": minutes,
        "downtime_bp": ratio_bp_or_none(minutes, days * 1440),
    }


def _bottleneck_cell(
    downtimes: list[Record], equipment: list[Record], turnarounds: list[Record], days: int
) -> dict[str, object]:
    closed = [row for row in downtimes if row["status"] == "closed"]
    by_equipment = grouped_by(closed, "equipment")
    rows = sorted(
        (_equipment_row(code, by_equipment[code], days) for code in by_equipment),
        key=lambda row: (-int(str(row["downtime_minutes"])), str(row["equipment"])),
    )
    by_vat = grouped_by(turnarounds, "vat")
    return {
        "by_equipment": rows,
        "bottleneck_equipment": rows[0]["equipment"] if rows else None,
        "open_downtime": [row["code"] for row in downtimes if row["status"] == "open"],
        "turnaround_minutes_by_vat": {
            vat: _total(events, "downtime_minutes") for vat, events in sorted(by_vat.items())
        },
        "equipment_without_downtime": len(equipment)
        - len({str(r["equipment"]) for r in downtimes}),
    }


def capacity_forecast_report(store: Store, period: str) -> dict[str, object]:
    """Planned versus actual make, forecast error, vat load, and risk."""
    period_start, period_end = period_bounds(period)
    days = (period_end - period_start).days + 1

    def scan(entity: str, field: str) -> list[Record]:
        return period_rows(store, entity, field, period)

    all_plans = scan("production_plan", "week_start")
    plans = _only(all_plans, "confirmed", "completed")
    allocations = _only(store.all_records("plan_allocation"), "planned", "made")
    period_batches = scan("vat_batch", "started_on")
    completed = _only(period_batches, "completed")
    loading = _only(period_batches, *LOAD_STATUSES)
    packed = packed_units_by_style(store, period)
    published = _only(
        [r for r in store.all_records("demand_forecast") if str(r["period"]) == period],
        "published",
    )
    vats = _only(store.all_records("cheese_vat"), "active")
    reservations = _only(scan("capacity_reservation", "reserved_on"), "reserved", "used")
    requirements = _only(scan("ingredient_requirement", "needed_on"), "calculated", "ordered")
    vat_rows = _vat_rows(vats, loading, reservations, days)
    plans_by_week = grouped_by(plans, lambda plan: str(plan["week_start"]))

    def monday(batch: Record) -> str:
        day = date_of(batch["started_on"]) or period_start
        return str(day - timedelta(days=day.weekday()))

    batches_by_week = grouped_by(completed, monday)
    return period_report(
        period,
        days=days,
        plans=len(plans),
        by_style=_style_rows(plans, allocations, completed, packed),
        by_week=[
            {
                "week_start": week,
                "planned_budget_ml": _total(plans_by_week.get(week, []), "milk_budget_ml"),
                "actual_milk_ml": _total(batches_by_week.get(week, []), "milk_volume_ml"),
                "variance_bp": ratio_bp_or_none(
                    _total(batches_by_week.get(week, []), "milk_volume_ml")
                    - _total(plans_by_week.get(week, []), "milk_budget_ml"),
                    _total(plans_by_week.get(week, []), "milk_budget_ml"),
                ),
            }
            for week in sorted(set(plans_by_week) | set(batches_by_week))
        ],
        forecast=_forecast_cell(published, packed),
        vats=vat_rows,
        idle_vats=[row["vat"] for row in vat_rows if not row["batches"]],
        ingredients=_ingredient_cell(
            requirements,
            _only(store.all_records("starter_culture"), "active"),
            _only(store.all_records("rennet_lot"), "active"),
        ),
        bottleneck=_bottleneck_cell(
            _only(scan("equipment_downtime", "started_on"), "open", "closed"),
            store.all_records("equipment"),
            _only(scan("vat_turnaround", "drained_on"), "logged", "reviewed"),
            days,
        ),
    )
