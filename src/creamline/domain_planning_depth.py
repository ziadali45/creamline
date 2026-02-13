"""Forecasts checked against packing, shortages, vat capacity.

A forecast earns its keep when accuracy is measured against lots
actually packed. Ingredient shortages are dated, so ordering is a
calendar not a surprise. Vat reservations sum against real
capacity, so the same vat cannot be promised twice in one day.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    distinct_of,
    due_within,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sorted_by,
)
from creamline.units import period_bounds, ratio_bp


def _forecast_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if values.get("status") != "published":
        return
    store.require_unique(
        "demand_forecast",
        {"style": values.get("style"), "period": values.get("period"), "status": "published"},
        "forecast_already_published",
        f"a published {values.get('style')!r} forecast for {values.get('period')}",
        existing=existing,
    )


def _forecast_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "published":
        _forecast_validate(store, {**record, "status": "published"}, record)


def _ingredient_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    plan = store.get("production_plan", str(values.get("plan")))
    if plan["status"] == "abandoned":
        raise conflict(
            "ingredient_abandoned_plan",
            f"plan {plan['code']!r} is abandoned; its ingredients are moot",
        )
    needed = str(values.get("needed_on"))
    week_start = str(plan["week_start"])
    if needed < week_start:
        raise ValidationError(
            "ingredient_needed_before_plan",
            f"ingredient needed {needed} before plan week starting {week_start}",
        )


def _seasonal_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    if values.get("status") not in (None, "draft", "approved"):
        return
    store.require_unique(
        "seasonal_plan",
        {"season": values.get("season"), "year": values.get("year")},
        "seasonal_plan_duplicate",
        f"a {values.get('season')} {values.get('year')} plan for {values.get('style')!r}",
        existing=existing,
        where=lambda row: (
            row["status"] in ("draft", "approved")
            and str(row["style"]).lower() == str(values.get("style")).lower()
        ),
    )


def _reservation_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    vat = store.get("cheese_vat", str(values.get("vat")))
    if vat["status"] != "active":
        raise conflict(
            "reservation_vat_not_active",
            f"vat {vat['code']!r} is {vat['status']}; it cannot be reserved",
        )
    own = str(existing["code"]) if existing else ""
    siblings = [
        row
        for row in store.all_records(
            "capacity_reservation",
            filters={"vat": values.get("vat"), "reserved_on": values.get("reserved_on")},
        )
        if row["status"] in ("reserved", "used") and str(row["code"]) != own
    ]
    promised = sum(int(row["milk_ml"] or 0) for row in siblings)
    requested = int(values.get("milk_ml") or 0)
    capacity = int(vat["capacity_ml"] or 0)
    if promised + requested > capacity:
        raise conflict(
            "reservation_exceeds_capacity",
            f"vat {vat['code']!r} holds {capacity}ml; {promised}ml already "
            f"reserved that day, so {requested}ml does not fit",
        )


register("demand_forecast", validate=_forecast_validate, before_transition=_forecast_transition)
register("ingredient_requirement", validate=_ingredient_validate)
register("seasonal_plan", validate=_seasonal_validate)
register("capacity_reservation", validate=_reservation_validate)


def packed_units_by_style(store: Store, period: str) -> dict[str, int]:
    """Finished-lot units packed in a period, keyed by lower-cased product.

    Forecast accuracy and capacity planning both judge a style by
    lots packed under its name; the join lives here so the two
    reports cannot drift on what counts as packed (recalled lots
    never count).
    """
    lots = period_rows(store, "finished_lot", "packed_on", period, exclude_statuses=("recalled",))
    packed: dict[str, int] = {}
    for lot in lots:
        style = str(lot["product_name"]).lower()
        packed[style] = packed.get(style, 0) + int(str(lot["units"] or 0))
    return packed


def _forecast_row(forecast: Record, packed: int) -> dict[str, object]:
    forecast_units = int(forecast["forecast_units"] or 0)
    error = forecast_units - packed
    return {
        **pick(forecast, "code", "style", "confidence_bp"),
        "forecast_units": forecast_units,
        "packed_units": packed,
        "error_units": error,
        "error_bp": ratio_bp(abs(error), forecast_units) if forecast_units else 0,
        "within_ten_percent": bool(forecast_units) and abs(error) * 10 <= forecast_units,
    }


def forecast_accuracy(store: Store, period: str) -> dict[str, object]:
    """Published forecasts versus units actually packed, by style.

    Packed units come from finished lots whose product name matches
    the forecast style, packed inside the forecast period. Error is
    signed: positive means over-forecast, negative under.
    """
    forecasts = store.all_records(
        "demand_forecast", filters={"period": period, "status": "published"}
    )
    packed_by_style = packed_units_by_style(store, period)
    rows = [
        _forecast_row(forecast, packed_by_style.get(str(forecast["style"]).lower(), 0))
        for forecast in forecasts
    ]
    total_forecast = sum(int(str(row["forecast_units"])) for row in rows)
    total_packed = sum(int(str(row["packed_units"])) for row in rows)
    forecast_accuracy_figures: dict[str, object] = {
        "styles": sorted_by(rows, "style"),
        "total_forecast_units": total_forecast,
        "total_packed_units": total_packed,
        "overall_error_bp": (
            ratio_bp(abs(total_forecast - total_packed), total_forecast) if total_forecast else 0
        ),
        "styles_within_ten_percent": sum(1 for row in rows if row["within_ten_percent"]),
    }
    return period_report(period, **forecast_accuracy_figures)


def shortage_grams(requirement: Record) -> int:
    """Grams a requirement is short: required minus available, floored at zero."""
    return max(
        0, int(requirement["required_grams"] or 0) - int(requirement["available_grams"] or 0)
    )


def _shortage_row(row: Record, today: date) -> dict[str, object]:
    return {
        **pick(row, "code", "plan", "ingredient", "needed_on", "status"),
        "required_grams": int(row["required_grams"] or 0),
        "available_grams": int(row["available_grams"] or 0),
        "shortage_grams": shortage_grams(row),
        "days_until_needed": (date.fromisoformat(str(row["needed_on"])) - today).days,
    }


def ingredient_shortages(store: Store, today: date) -> dict[str, object]:
    """Unfulfilled ingredient lines short of stock, soonest first."""
    requirements = [
        row
        for row in store.all_records("ingredient_requirement")
        if row["status"] in ("calculated", "ordered")
    ]
    short = sorted(
        (_shortage_row(row, today) for row in requirements if shortage_grams(row) > 0),
        key=lambda row: (str(row["needed_on"]), str(row["ingredient"])),
    )
    ingredient_shortages_figures: dict[str, object] = {
        "shortages": short,
        "shortage_count": len(short),
        "overdue_count": sum(1 for row in short if int(str(row["days_until_needed"])) < 0),
        "due_within_7d": sum(1 for row in short if 0 <= int(str(row["days_until_needed"])) <= 7),
        "total_shortage_grams": sum(int(str(row["shortage_grams"])) for row in short),
        "fulfilled_count": len(
            store.all_records("ingredient_requirement", filters={"status": "fulfilled"})
        ),
    }
    return as_of_report(today, **ingredient_shortages_figures)


def seasonal_capacity(store: Store, year: int) -> dict[str, object]:
    """Approved seasonal plans for a year, milk and revenue summed."""
    plans = [
        row
        for row in store.all_records("seasonal_plan", filters={"year": year})
        if row["status"] == "approved"
    ]
    seasons = {
        season: {
            "plans": len(rows),
            "target_wheels": sum(int(r["target_wheels"] or 0) for r in rows),
            "milk_budget_ml": sum(int(r["milk_budget_ml"] or 0) for r in rows),
            "revenue_cents": sum(int(r["expected_revenue_cents"] or 0) for r in rows),
        }
        for season, rows in grouped_by(plans, "season").items()
    }
    order = {"spring": 0, "summer": 1, "autumn": 2, "winter": 3}
    total_milk = sum(int(p["milk_budget_ml"] or 0) for p in plans)
    total_wheels = sum(int(p["target_wheels"] or 0) for p in plans)
    return {
        "year": year,
        "approved_plans": len(plans),
        "seasons": [
            {"season": season, **totals}
            for season, totals in sorted(seasons.items(), key=lambda kv: order[kv[0]])
        ],
        "target_wheels": total_wheels,
        "milk_budget_ml": total_milk,
        "milk_per_wheel_ml": total_milk // total_wheels if total_wheels else 0,
        "expected_revenue_cents": sum(int(p["expected_revenue_cents"] or 0) for p in plans),
        "draft_plans": len(
            [
                row
                for row in store.all_records("seasonal_plan", filters={"year": year})
                if row["status"] == "draft"
            ]
        ),
    }


def _vat_row(code: str, reservations: list[Record], vat: Record | None) -> dict[str, object]:
    reserved_ml = sum(int(r["milk_ml"] or 0) for r in reservations)
    capacity = int(vat["capacity_ml"] or 0) if vat else 0
    available = capacity * 14
    return {
        "vat": code,
        "reservations": len(reservations),
        "reserved_ml": reserved_ml,
        "days": distinct_of(reservations, "reserved_on"),
        "capacity_ml": capacity,
        "utilisation_bp": ratio_bp(reserved_ml, available) if available else 0,
    }


def vat_utilisation(store: Store, today: date) -> dict[str, object]:
    """Reserved vat capacity over the next fourteen days, by vat."""
    booked = [
        row
        for row in store.all_records("capacity_reservation")
        if row["status"] in ("reserved", "used")
    ]
    reservations = due_within(booked, "reserved_on", today, 14)
    vats = {str(v["code"]): v for v in store.all_records("cheese_vat")}
    vat_groups = sorted(grouped_by(reservations, "vat").items())
    rows = [_vat_row(code, group, vats.get(code)) for code, group in vat_groups]
    purpose_groups = grouped_by(reservations, "purpose")
    vat_utilisation_figures: dict[str, object] = {
        "horizon_days": 14,
        "reservations": len(reservations),
        "reserved_ml": sum(int(r["milk_ml"] or 0) for r in reservations),
        "by_vat": rows,
        "by_purpose": {
            purpose: sum(int(r["milk_ml"] or 0) for r in purpose_groups.get(purpose, []))
            for purpose in ("production", "trial", "cleaning")
        },
    }
    return as_of_report(today, **vat_utilisation_figures)
