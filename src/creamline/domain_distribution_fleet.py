"""Fleet and cold-chain exception rules.

An excursion is defined by the same 8.000 C line the temperature
log uses, so the two records cannot disagree about what counts.
Assessment is segregated from opening. A failed precheck item
must carry written defects. Delivery exceptions cannot affect
more units than the run carried for that customer. Fuel odometer
readings never go backwards, which is what makes consumption per
kilometre a measurement rather than a guess.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, minutes_of_day, period_bounds

EXCURSION_THRESHOLD_MDEG = 8000


def _span_minutes(record: Record) -> int | None:
    started_on = date_of(record.get("started_on"))
    ended_on = date_of(record.get("ended_on"))
    if started_on is None or ended_on is None or not record.get("ended_at"):
        return None
    start = minutes_of_day(record.get("started_at"), "started_at")
    end = minutes_of_day(record.get("ended_at"), "ended_at")
    return (ended_on - started_on).days * 1440 + (end - start)


def _excursion_validate(store: Store, values: Record, existing: Record | None) -> None:
    minutes_of_day(values.get("started_at"), "started_at")
    if values.get("ended_at"):
        minutes_of_day(values.get("ended_at"), "ended_at")
    if int(values.get("peak_mdeg") or 0) <= EXCURSION_THRESHOLD_MDEG:
        raise conflict(
            "excursion_peak_below_threshold",
            f"peak {values.get('peak_mdeg')} mdeg does not exceed the "
            f"{EXCURSION_THRESHOLD_MDEG} mdeg excursion threshold; "
            "record it as a temperature log instead",
        )
    minutes = _span_minutes(values)
    if minutes is not None and minutes <= 0:
        raise conflict(
            "excursion_end_not_after_start",
            "excursion ends at or before it starts; check the logger clock",
        )


def _excursion_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "assessed":
        return
    if _span_minutes(record) is None:
        raise conflict(
            "excursion_still_open_ended",
            f"excursion {record['code']!r} has no end time; an ongoing "
            "excursion cannot be assessed",
        )
    if record["disposition"] == "pending_assessment":
        raise conflict(
            "excursion_no_disposition",
            f"excursion {record['code']!r} still awaits a disposition for its affected units",
        )
    if actor == str(record["created_by"]):
        raise conflict(
            "excursion_self_assess",
            f"excursion {record['code']!r} was opened by "
            f"{record['created_by']!r}; assessment needs a second actor",
        )
    store.adjust(
        "temperature_excursion",
        str(record["code"]),
        {"assessed_by": actor},
        actor,
        "excursion_assessed",
        str(record["disposition"]),
    )


def excursion_report(store: Store, period: str) -> dict[str, object]:
    """Excursions starting in a month, severity as degree-minutes.

    Degree-minutes multiply peak excess over the threshold by
    duration: a short spike and a long warm soak with the same
    peak are different events for the stock, and the report says
    so in one comparable integer (milli-degree minutes).
    """
    start, end = period_bounds(period)
    rows: list[dict[str, object]] = []
    by_disposition: dict[str, int] = {}
    units_affected = 0
    excursions = [
        row
        for row in store.all_records("temperature_excursion")
        if row["status"] != "void"
        and start.isoformat() <= str(row["started_on"]) <= end.isoformat()
    ]
    for row in excursions:
        minutes = _span_minutes(row)
        excess = int(row["peak_mdeg"] or 0) - EXCURSION_THRESHOLD_MDEG
        rows.append(
            {
                **pick(row, "code", "cold_store", "started_on", "peak_mdeg", "status"),
                "duration_minutes": minutes,
                "peak_excess_mdeg": excess,
                "degree_minutes_mdeg": excess * minutes if minutes is not None else None,
                "units_affected": row["units_affected"],
                "disposition": row["disposition"],
            }
        )
        by_disposition[str(row["disposition"])] = by_disposition.get(str(row["disposition"]), 0) + 1
        units_affected += int(row["units_affected"] or 0)
    rows.sort(key=lambda row: (str(row["started_on"]), str(row["code"])))
    return {
        "period": period,
        "excursions": rows,
        "excursion_count": len(rows),
        "open_count": sum(1 for row in rows if row["status"] == "open"),
        "by_disposition": by_disposition,
        "units_affected": units_affected,
    }


def _precheck_validate(store: Store, values: Record, existing: Record | None) -> None:
    failed = [
        name
        for name in ("tyres_ok", "lights_ok", "refrigeration_ok")
        if not int(values.get(name) or 0)
    ]
    if failed and not str(values.get("defects") or "").strip():
        raise conflict(
            "precheck_defects_missing",
            f"precheck failed {', '.join(failed)} without written defects; "
            "record what is wrong before the vehicle is used",
        )


def precheck_report(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Prechecks in a recent window with any failed item."""
    since = (today - timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = []
    prechecks = store.all_records("vehicle_precheck", filters={"status": "recorded"})
    for row in [r for r in prechecks if str(r["checked_on"]) >= since]:
        failed = [
            name
            for name in ("tyres_ok", "lights_ok", "refrigeration_ok")
            if not int(row[name] or 0)
        ]
        if failed:
            rows.append(
                {
                    **pick(row, "code", "vehicle", "checked_on", "driver", "defects"),
                    "failed": failed,
                    "load_space_mdeg": row["load_space_mdeg"],
                }
            )
    rows.sort(key=lambda row: (str(row["checked_on"]), str(row["code"])))
    return rows


def _exception_validate(store: Store, values: Record) -> None:
    carried = store.sum_column(
        "shipment",
        "units",
        filters={
            "delivery_run": str(values.get("delivery_run")),
            "customer": str(values.get("customer")),
        },
    )
    affected = int(values.get("units_affected") or 0)
    if carried and affected > carried:
        raise conflict(
            "exception_units_exceed_carried",
            f"exception affects {affected} units; the run carried {carried} for this customer",
        )


def exception_report(store: Store, period: str) -> dict[str, object]:
    """Delivery exceptions in a month by type, customer, and credit."""
    start, end = period_bounds(period)
    rows: list[dict[str, object]] = []
    by_type: dict[str, int] = {}
    credit_by_customer: dict[str, int] = {}
    exceptions = [
        row
        for row in store.all_records("delivery_exception")
        if row["status"] != "void"
        and start.isoformat() <= str(row["reported_on"]) <= end.isoformat()
    ]
    for row in exceptions:
        rows.append(
            {
                **pick(
                    row,
                    "code",
                    "delivery_run",
                    "customer",
                    "exception_type",
                    "reported_on",
                    "status",
                ),
                "units_affected": row["units_affected"],
                "credit_cents": row["credit_cents"],
            }
        )
        by_type[str(row["exception_type"])] = by_type.get(str(row["exception_type"]), 0) + 1
        customer = str(row["customer"])
        credit_by_customer[customer] = credit_by_customer.get(customer, 0) + int(
            row["credit_cents"] or 0
        )
    rows.sort(key=lambda row: (str(row["reported_on"]), str(row["code"])))
    return {
        "period": period,
        "exceptions": rows,
        "exception_count": len(rows),
        "open_count": sum(1 for row in rows if row["status"] == "open"),
        "by_type": by_type,
        "credit_by_customer_cents": credit_by_customer,
        "total_credit_cents": sum(credit_by_customer.values()),
    }


def _fuel_validate(store: Store, values: Record) -> None:
    vehicle = str(values.get("vehicle"))
    odometer = int(values.get("odometer_km") or 0)
    latest = max(
        (
            int(row["odometer_km"] or 0)
            for row in store.all_records(
                "fuel_purchase", filters={"vehicle": vehicle, "status": "recorded"}
            )
        ),
        default=None,
    )
    if latest is not None and odometer < latest:
        raise conflict(
            "odometer_backwards",
            f"odometer {odometer}km is below the last recorded {latest}km for vehicle {vehicle!r}",
        )


def fuel_report(store: Store, period: str) -> dict[str, object]:
    """Fuel bought in a month per vehicle, with distance covered.

    Distance is last minus first odometer inside the period, so a
    vehicle with one purchase reports no consumption rate rather
    than a rate over zero kilometres.
    """
    start, end = period_bounds(period)
    per_vehicle: dict[str, list[Record]] = {}
    for row in store.all_records("fuel_purchase", filters={"status": "recorded"}):
        if start.isoformat() <= str(row["purchased_on"]) <= end.isoformat():
            per_vehicle.setdefault(str(row["vehicle"]), []).append(row)
    rows: list[dict[str, object]] = []
    for vehicle in sorted(per_vehicle):
        purchases = sorted(
            per_vehicle[vehicle],
            key=lambda row: (str(row["purchased_on"]), int(row["odometer_km"] or 0)),
        )
        litres_ml = sum(int(row["litres_ml"] or 0) for row in purchases)
        cost = sum(int(row["cost_cents"] or 0) for row in purchases)
        distance = int(purchases[-1]["odometer_km"] or 0) - int(purchases[0]["odometer_km"] or 0)
        rows.append(
            {
                "vehicle": vehicle,
                "purchases": len(purchases),
                "litres_ml": litres_ml,
                "cost_cents": cost,
                "distance_km": distance,
                "ml_per_km": litres_ml // distance if distance > 0 else None,
                "cost_cents_per_litre": cost * 1000 // litres_ml if litres_ml else None,
            }
        )
    return {
        "period": period,
        "vehicles": rows,
        "total_litres_ml": sum(int(str(row["litres_ml"])) for row in rows),
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in rows),
    }


register(
    "temperature_excursion",
    validate=_excursion_validate,
    before_transition=_excursion_before_transition,
)
register("vehicle_precheck", validate=_precheck_validate)
register("delivery_exception", validate_create=_exception_validate)
register("fuel_purchase", validate_create=_fuel_validate)
