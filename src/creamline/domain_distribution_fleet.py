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
from creamline.domain_cold_chain_analytics import (
    THRESHOLD_MDEG,
    degree_minutes_mdeg,
    excursion_duration_minutes,
    peak_excess_mdeg,
)
from creamline.domain_fleet_analytics import failed_precheck_items, fuel_cell
from creamline.errors import conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import minutes_of_day


def _excursion_validate(store: Store, values: Record, existing: Record | None) -> None:
    minutes_of_day(values.get("started_at"), "started_at")
    if values.get("ended_at"):
        minutes_of_day(values.get("ended_at"), "ended_at")
    if int(values.get("peak_mdeg") or 0) <= THRESHOLD_MDEG:
        raise conflict(
            "excursion_peak_below_threshold",
            f"peak {values.get('peak_mdeg')} mdeg does not exceed the "
            f"{THRESHOLD_MDEG} mdeg excursion threshold; "
            "record it as a temperature log instead",
        )
    minutes = excursion_duration_minutes(values)
    if minutes is not None and minutes <= 0:
        raise conflict(
            "excursion_end_not_after_start",
            "excursion ends at or before it starts; check the logger clock",
        )


def _excursion_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "assessed":
        return
    if excursion_duration_minutes(record) is None:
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


def _excursion_row(row: Record) -> dict[str, object]:
    return {
        **pick(row, "code", "cold_store", "started_on", "peak_mdeg", "status"),
        **pick(row, "units_affected", "disposition"),
        "duration_minutes": excursion_duration_minutes(row),
        "peak_excess_mdeg": peak_excess_mdeg(row),
        "degree_minutes_mdeg": degree_minutes_mdeg(row),
    }


def excursion_report(store: Store, period: str) -> dict[str, object]:
    """Excursions starting in a month, severity as degree-minutes.

    Degree-minutes multiply peak excess over the threshold by
    duration: a short spike and a long warm soak with the same
    peak are different events for the stock, and the report says
    so in one comparable integer (milli-degree minutes).
    """
    excursions = period_rows(
        store, "temperature_excursion", "started_on", period, exclude_statuses=("void",)
    )
    rows = [_excursion_row(row) for row in excursions]
    rows.sort(key=lambda row: (str(row["started_on"]), str(row["code"])))
    excursion_report_figures: dict[str, object] = {
        "excursions": rows,
        "excursion_count": len(rows),
        "open_count": count_where(rows, "status", "open"),
        "by_disposition": count_by(excursions, "disposition"),
        "units_affected": sum(int(row["units_affected"] or 0) for row in excursions),
    }
    return period_report(period, **excursion_report_figures)


def _precheck_validate(store: Store, values: Record, existing: Record | None) -> None:
    failed = failed_precheck_items(values)
    if failed and not str(values.get("defects") or "").strip():
        raise conflict(
            "precheck_defects_missing",
            f"precheck failed {', '.join(failed)} without written defects; "
            "record what is wrong before the vehicle is used",
        )


def _precheck_row(row: Record) -> dict[str, object] | None:
    failed = failed_precheck_items(row)
    if not failed:
        return None
    return {
        **pick(row, "code", "vehicle", "checked_on", "driver", "defects"),
        "failed": failed,
        "load_space_mdeg": row["load_space_mdeg"],
    }


def precheck_report(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Prechecks in a recent window with any failed item."""
    since = (today - timedelta(days=within_days)).isoformat()
    prechecks = store.all_records("vehicle_precheck", filters={"status": "recorded"})
    rows = [
        built
        for row in prechecks
        if str(row["checked_on"]) >= since and (built := _precheck_row(row)) is not None
    ]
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
    exceptions = period_rows(
        store, "delivery_exception", "reported_on", period, exclude_statuses=("void",)
    )
    fields = ("code", "delivery_run", "customer", "exception_type", "reported_on", "status")
    rows = [pick(row, *fields, "units_affected", "credit_cents") for row in exceptions]
    credit_by_customer = sum_by(exceptions, "customer", "credit_cents")
    rows.sort(key=lambda row: (str(row["reported_on"]), str(row["code"])))
    exception_report_figures: dict[str, object] = {
        "exceptions": rows,
        "exception_count": len(rows),
        "open_count": count_where(rows, "status", "open"),
        "by_type": count_by(exceptions, "exception_type"),
        "credit_by_customer_cents": credit_by_customer,
        "total_credit_cents": sum(credit_by_customer.values()),
    }
    return period_report(period, **exception_report_figures)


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


def _vehicle_fuel_row(vehicle: str, purchases: list[Record]) -> dict[str, object]:
    row = {"vehicle": vehicle, **fuel_cell(purchases)}
    row.pop("cost_cents_per_km")  # fleet reliability states per-km; this report never did
    return row


def fuel_report(store: Store, period: str) -> dict[str, object]:
    """Fuel bought in a month per vehicle, with distance covered.

    Distance is last minus first odometer inside the period, so a
    vehicle with one purchase reports no consumption rate rather
    than a rate over zero kilometres.
    """
    purchases = period_rows(
        store, "fuel_purchase", "purchased_on", period, only_statuses=("recorded",)
    )
    per_vehicle = grouped_by(purchases, "vehicle")
    rows = [_vehicle_fuel_row(vehicle, per_vehicle[vehicle]) for vehicle in sorted(per_vehicle)]
    fuel_report_figures: dict[str, object] = {
        "vehicles": rows,
        "total_litres_ml": sum(int(str(row["litres_ml"])) for row in rows),
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in rows),
    }
    return period_report(period, **fuel_report_figures)


register(
    "temperature_excursion",
    validate=_excursion_validate,
    before_transition=_excursion_before_transition,
)
register("vehicle_precheck", validate=_precheck_validate)
register("delivery_exception", validate_create=_exception_validate)
register("fuel_purchase", validate_create=_fuel_validate)
