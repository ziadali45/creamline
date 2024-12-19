"""Forecasts checked against packing, shortages, vat capacity.

A forecast earns its keep when accuracy is measured against lots
actually packed. Ingredient shortages are dated, so ordering is a
calendar not a surprise. Vat reservations sum against real
capacity, so the same vat cannot be promised twice in one day.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import period_bounds, ratio_bp


def _forecast_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if values.get("status") != "published":
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "demand_forecast",
            filters={"style": values.get("style"), "period": values.get("period")},
        )
        if row["status"] == "published" and str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "forecast_already_published",
            f"forecast {rivals[0]['code']!r} already publishes "
            f"{values.get('style')} for {values.get('period')}; supersede it first",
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
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "seasonal_plan",
            filters={"season": values.get("season"), "year": values.get("year")},
        )
        if row["status"] in ("draft", "approved")
        and str(row["style"]).lower() == str(values.get("style")).lower()
        and str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "seasonal_plan_duplicate",
            f"{values.get('season')} {values.get('year')} already plans "
            f"{values.get('style')} as {rivals[0]['code']!r}",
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


register(
    "demand_forecast",
    validate=_forecast_validate,
    before_transition=_forecast_transition,
)
register("ingredient_requirement", validate=_ingredient_validate)
register("seasonal_plan", validate=_seasonal_validate)
register("capacity_reservation", validate=_reservation_validate)


def forecast_accuracy(store: Store, period: str) -> dict[str, object]:
    """Published forecasts versus units actually packed, by style.

    Packed units come from finished lots whose product name matches
    the forecast style, packed inside the forecast period. Error is
    signed: positive means over-forecast, negative under.
    """
    start, end = period_bounds(period)
    forecasts = [
        row
        for row in store.all_records(
            "demand_forecast", filters={"period": period, "status": "published"}
        )
    ]
    lots = [
        lot
        for lot in store.all_records("finished_lot")
        if lot["status"] != "recalled"
        and start.isoformat() <= str(lot["packed_on"]) <= end.isoformat()
    ]
    rows: list[dict[str, object]] = []
    for forecast in forecasts:
        packed = sum(
            int(lot["units"] or 0)
            for lot in lots
            if str(lot["product_name"]).lower() == str(forecast["style"]).lower()
        )
        forecast_units = int(forecast["forecast_units"] or 0)
        error = forecast_units - packed
        rows.append(
            {
                **pick(forecast, "code", "style", "confidence_bp"),
                "forecast_units": forecast_units,
                "packed_units": packed,
                "error_units": error,
                "error_bp": ratio_bp(abs(error), forecast_units) if forecast_units else 0,
                "within_ten_percent": bool(forecast_units) and abs(error) * 10 <= forecast_units,
            }
        )
    total_forecast = sum(int(str(row["forecast_units"])) for row in rows)
    total_packed = sum(int(str(row["packed_units"])) for row in rows)
    return {
        "period": period,
        "styles": sorted(rows, key=lambda row: str(row["style"])),
        "total_forecast_units": total_forecast,
        "total_packed_units": total_packed,
        "overall_error_bp": (
            ratio_bp(abs(total_forecast - total_packed), total_forecast) if total_forecast else 0
        ),
        "styles_within_ten_percent": sum(1 for row in rows if row["within_ten_percent"]),
    }


def ingredient_shortages(store: Store, today: date) -> dict[str, object]:
    """Unfulfilled ingredient lines short of stock, soonest first."""
    requirements = [
        row
        for row in store.all_records("ingredient_requirement")
        if row["status"] in ("calculated", "ordered")
    ]
    short = []
    for row in requirements:
        shortage = int(row["required_grams"] or 0) - int(row["available_grams"] or 0)
        if shortage > 0:
            short.append(
                {
                    **pick(row, "code", "plan", "ingredient", "needed_on", "status"),
                    "required_grams": int(row["required_grams"] or 0),
                    "available_grams": int(row["available_grams"] or 0),
                    "shortage_grams": shortage,
                    "days_until_needed": (date.fromisoformat(str(row["needed_on"])) - today).days,
                }
            )
    short.sort(key=lambda row: (str(row["needed_on"]), str(row["ingredient"])))
    return {
        "as_of": today.isoformat(),
        "shortages": short,
        "shortage_count": len(short),
        "overdue_count": sum(1 for row in short if int(str(row["days_until_needed"])) < 0),
        "due_within_7d": sum(1 for row in short if 0 <= int(str(row["days_until_needed"])) <= 7),
        "total_shortage_grams": sum(int(str(row["shortage_grams"])) for row in short),
        "fulfilled_count": len(
            store.all_records("ingredient_requirement", filters={"status": "fulfilled"})
        ),
    }


def seasonal_capacity(store: Store, year: int) -> dict[str, object]:
    """Approved seasonal plans for a year, milk and revenue summed."""
    plans = [
        row
        for row in store.all_records("seasonal_plan", filters={"year": year})
        if row["status"] == "approved"
    ]
    seasons: dict[str, dict[str, int]] = {}
    for plan in plans:
        bucket = seasons.setdefault(
            str(plan["season"]),
            {"plans": 0, "target_wheels": 0, "milk_budget_ml": 0, "revenue_cents": 0},
        )
        bucket["plans"] += 1
        bucket["target_wheels"] += int(plan["target_wheels"] or 0)
        bucket["milk_budget_ml"] += int(plan["milk_budget_ml"] or 0)
        bucket["revenue_cents"] += int(plan["expected_revenue_cents"] or 0)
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


def vat_utilisation(store: Store, today: date) -> dict[str, object]:
    """Reserved vat capacity over the next fourteen days, by vat."""
    horizon = (today + timedelta(days=14)).isoformat()
    reservations = [
        row
        for row in store.all_records("capacity_reservation")
        if row["status"] in ("reserved", "used")
        and today.isoformat() <= str(row["reserved_on"]) <= horizon
    ]
    vats = {str(v["code"]): v for v in store.all_records("cheese_vat")}
    per_vat: dict[str, dict[str, int]] = {}
    for row in reservations:
        bucket = per_vat.setdefault(
            str(row["vat"]), {"reservations": 0, "reserved_ml": 0, "days": 0}
        )
        bucket["reservations"] += 1
        bucket["reserved_ml"] += int(row["milk_ml"] or 0)
    for code, bucket in per_vat.items():
        bucket["days"] = len({str(r["reserved_on"]) for r in reservations if str(r["vat"]) == code})
    rows = []
    for code, totals in sorted(per_vat.items()):
        capacity = int(vats[code]["capacity_ml"] or 0) if code in vats else 0
        available = capacity * 14
        rows.append(
            {
                "vat": code,
                **totals,
                "capacity_ml": capacity,
                "utilisation_bp": ratio_bp(totals["reserved_ml"], available) if available else 0,
            }
        )
    return {
        "as_of": today.isoformat(),
        "horizon_days": 14,
        "reservations": len(reservations),
        "reserved_ml": sum(int(r["milk_ml"] or 0) for r in reservations),
        "by_vat": rows,
        "by_purpose": {
            purpose: sum(int(r["milk_ml"] or 0) for r in reservations if r["purpose"] == purpose)
            for purpose in ("production", "trial", "cleaning")
        },
    }
