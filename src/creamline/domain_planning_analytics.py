"""Capacity and forecast analytics: plan against make, vat load, risk.

Plans are confirmed/completed plans whose week starts in the period
(draft/abandoned excluded and counted); actuals are batches started
in the period, completed judging a style, any past planned loading
its vat. Packed units join lots by exact product name. Forecasts are
monthly (MAPE/bias over actual packed, zero-actual named/excluded);
the weekly view is plan budget vs completed-batch milk by ISO week.
Vat utilisation is batch milk over capacity x calendar days.
Ingredient risk is required vs available grams; expiring culture/
rennet lots are name-matched, but doses/ml cannot offset grams.
Bottleneck is closed downtime over period minutes, open named.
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


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _total(rows: list[Record], field: str) -> int:
    return sum(_int(row, field) for row in rows)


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
    rows = []
    for style in sorted(set(plans_by_style) | set(batches_by_style)):
        style_plans = plans_by_style.get(style, [])
        style_batches = batches_by_style.get(style, [])
        budget = _total(style_plans, "milk_budget_ml")
        actual_milk = _total(style_batches, "milk_volume_ml")
        target = _total(style_plans, "target_wheels")
        packed_units = packed.get(style, 0)
        rows.append(
            {
                "style": style,
                "plans": len(style_plans),
                "target_wheels": target,
                "milk_budget_ml": budget,
                "allocated_ml": allocated.get(style, 0),
                "allocation_bp": ratio_bp_or_none(allocated.get(style, 0), budget),
                "completed_batches": len(style_batches),
                "actual_milk_ml": actual_milk,
                "milk_variance_ml": actual_milk - budget,
                "milk_variance_bp": ratio_bp_or_none(actual_milk - budget, budget),
                "actual_cheese_grams": _total(style_batches, "actual_cheese_grams"),
                "packed_units": packed_units,
                "packed_vs_target_bp": ratio_bp_or_none(packed_units, target),
            }
        )
    return rows


def _forecast_cell(forecasts: list[Record], packed: dict[str, int]) -> dict[str, object]:
    rows = []
    for forecast in sorted(forecasts, key=lambda row: str(row["style"]).lower()):
        style = str(forecast["style"]).lower()
        actual = packed.get(style, 0)
        forecast_units = _int(forecast, "forecast_units")
        error = forecast_units - actual
        rows.append(
            {
                "style": style,
                "forecast_units": forecast_units,
                "actual_packed_units": actual,
                "error_units": error,
                "bias_bp": ratio_bp(error, actual) if actual else None,
                "abs_error_bp": ratio_bp(abs(error), actual) if actual else None,
            }
        )
    judged = [row for row in rows if row["abs_error_bp"] is not None]
    total_forecast = sum(int(str(row["forecast_units"])) for row in rows)
    total_actual = sum(int(str(row["actual_packed_units"])) for row in rows)
    return {
        "by_style": rows,
        "mape_bp": (
            sum(int(str(row["abs_error_bp"])) for row in judged) // len(judged) if judged else None
        ),
        "bias_bp": ratio_bp_or_none(total_forecast - total_actual, total_actual),
        "total_actual_packed_units": total_actual,
        "zero_actual_styles": [row["style"] for row in rows if not row["actual_packed_units"]],
    }


def _vat_rows(
    vats: list[Record], batches: list[Record], reservations: list[Record], days: int
) -> list[dict[str, object]]:
    batches_by_vat = grouped_by(batches, "vat")
    reservations_by_vat = grouped_by(reservations, "vat")
    rows = []
    for vat in sorted(vats, key=lambda row: str(row["code"])):
        code = str(vat["code"])
        capacity = _int(vat, "capacity_ml")
        vat_batches = batches_by_vat.get(code, [])
        batch_milk = _total(vat_batches, "milk_volume_ml")
        reserved = _total(reservations_by_vat.get(code, []), "milk_ml")
        rows.append(
            {
                "vat": code,
                "capacity_ml": capacity,
                "batches": len(vat_batches),
                "batch_milk_ml": batch_milk,
                "utilisation_bp": ratio_bp_or_none(batch_milk, capacity * days),
                "mean_fill_bp": ratio_bp_or_none(batch_milk, capacity * len(vat_batches)),
                "reserved_ml": reserved,
                "reserved_bp": ratio_bp_or_none(reserved, capacity * days),
            }
        )
    return rows


def _ingredient_cell(
    requirements: list[Record], cultures: list[Record], rennet: list[Record]
) -> dict[str, object]:
    by_ingredient = grouped_by(requirements, lambda row: str(row["ingredient"]).lower())
    rows = []
    for ingredient in sorted(by_ingredient):
        lines = by_ingredient[ingredient]
        required = _total(lines, "required_grams")
        available = _total(lines, "available_grams")
        rows.append(
            {
                "ingredient": ingredient,
                "required_grams": required,
                "available_grams": available,
                "shortage_grams": sum(shortage_grams(line) for line in lines),
                "coverage_bp": ratio_bp_or_none(available, required),
            }
        )
    at_risk = sorted(
        (row for row in requirements if shortage_grams(row) > 0),
        key=lambda row: (-shortage_grams(row), str(row["needed_on"])),
    )
    expiring = []
    lots = [("starter_culture", lot) for lot in cultures] + [("rennet_lot", lot) for lot in rennet]
    for kind, lot in lots:
        name = str(lot["name"]).lower()
        for ingredient, lines in by_ingredient.items():
            needed = min(str(line["needed_on"]) for line in lines)
            if (ingredient in name or name in ingredient) and str(lot["expires_on"]) < needed:
                expiring.append(
                    {
                        "lot": lot["code"],
                        "kind": kind,
                        "expires_on": lot["expires_on"],
                        "ingredient": ingredient,
                        "needed_on": needed,
                    }
                )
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


def _bottleneck_cell(
    downtimes: list[Record], equipment: list[Record], turnarounds: list[Record], days: int
) -> dict[str, object]:
    closed = [row for row in downtimes if row["status"] == "closed"]
    by_equipment = grouped_by(closed, "equipment")
    rows = []
    for code in sorted(by_equipment):
        events = by_equipment[code]
        minutes = sum(downtime_minutes(event) or 0 for event in events)
        rows.append(
            {
                "equipment": code,
                "events": len(events),
                "downtime_minutes": minutes,
                "downtime_bp": ratio_bp_or_none(minutes, days * 1440),
            }
        )
    rows.sort(key=lambda row: (-int(str(row["downtime_minutes"])), str(row["equipment"])))
    turnaround_by_vat = grouped_by(turnarounds, "vat")
    return {
        "by_equipment": rows,
        "bottleneck_equipment": rows[0]["equipment"] if rows else None,
        "open_downtime": [row["code"] for row in downtimes if row["status"] == "open"],
        "turnaround_minutes_by_vat": {
            vat: _total(events, "downtime_minutes")
            for vat, events in sorted(turnaround_by_vat.items())
        },
        "equipment_without_downtime": len(equipment)
        - len({str(row["equipment"]) for row in downtimes}),
    }


def capacity_forecast_report(store: Store, period: str) -> dict[str, object]:
    """Planned versus actual make, forecast error, vat load, and risk."""
    period_start, period_end = period_bounds(period)
    days = (period_end - period_start).days + 1
    all_plans = period_rows(store, "production_plan", "week_start", period)
    plans = [plan for plan in all_plans if plan["status"] in ("confirmed", "completed")]
    allocations = [
        row for row in store.all_records("plan_allocation") if row["status"] in ("planned", "made")
    ]
    period_batches = period_rows(store, "vat_batch", "started_on", period)
    completed = _only(period_batches, "completed")
    loading = _only(period_batches, *LOAD_STATUSES)
    packed = packed_units_by_style(store, period)
    forecasts = [r for r in store.all_records("demand_forecast") if str(r["period"]) == period]
    published = _only(forecasts, "published")
    vats = _only(store.all_records("cheese_vat"), "active")
    reservations = _only(
        period_rows(store, "capacity_reservation", "reserved_on", period), "reserved", "used"
    )
    requirements = _only(
        period_rows(store, "ingredient_requirement", "needed_on", period),
        "calculated",
        "ordered",
    )
    vat_rows = _vat_rows(vats, loading, reservations, days)
    plans_by_week = grouped_by(plans, lambda plan: str(plan["week_start"]))
    batches_by_week = grouped_by(
        completed,
        lambda batch: str(
            (day := date_of(batch["started_on"]) or period_start) - timedelta(days=day.weekday())
        ),
    )
    return period_report(
        period,
        days=days,
        plans=len(plans),
        excluded_plans=len(all_plans) - len(plans),
        completed_batches=len(completed),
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
            _only(period_rows(store, "equipment_downtime", "started_on", period), "open", "closed"),
            store.all_records("equipment"),
            _only(period_rows(store, "vat_turnaround", "drained_on", period), "logged", "reviewed"),
            days,
        ),
        basis={
            "planned_vs_actual": "confirmed/completed plans vs completed batches by style",
            "forecast": "monthly forecast vs packed; MAPE/bias over actual packed units",
            "vat_utilisation": "batch milk over capacity x calendar days in period",
            "ingredient_risk": "required vs available grams; expiring lots name-matched",
            "bottleneck": "closed downtime minutes over period minutes; open named",
        },
    )
