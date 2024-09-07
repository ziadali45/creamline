"""Distribution domain rules: excursions, vehicle readiness, shipments.

A temperature log above 8.000 C is an excursion and must carry a
corrective action. A delivery run needs an active vehicle, and
returning needs the load-space temperature as cold-chain proof.
Shipment units may not exceed the finished lot they draw from.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary

if TYPE_CHECKING:
    from creamline.store import Store

EXCURSION_LIMIT_MDEG = 8000


def is_excursion(temperature_mdeg: Value) -> bool:
    return isinstance(temperature_mdeg, int) and temperature_mdeg > EXCURSION_LIMIT_MDEG


def _temperature_log_validate(store: Store, values: Record, existing: Record | None) -> None:
    if (
        is_excursion(values.get("temperature_mdeg"))
        and not str(values.get("corrective_action") or "").strip()
    ):
        raise ValidationError(
            "excursion_action_required",
            f"temperature {values.get('temperature_mdeg')} mdeg is above the "
            f"{EXCURSION_LIMIT_MDEG} mdeg excursion limit; record the "
            "corrective action taken",
        )


def _run_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    vehicle = store.find("vehicle", str(values.get("vehicle")))
    if vehicle is not None and vehicle["status"] != "active":
        raise conflict(
            "vehicle_not_active",
            f"vehicle {vehicle['code']!r} is {vehicle['status']}, not active",
        )


def _run_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "returned" and record.get("return_temperature_mdeg") is None:
        raise conflict(
            "return_temperature_required",
            f"run {record['code']!r} cannot return without the load-space temperature on return",
        )


def _shipment_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    lot = store.find("finished_lot", str(values.get("finished_lot")))
    if lot is None:
        return
    if int(values.get("units") or 0) > int(lot["units"] or 0):
        raise conflict(
            "shipment_exceeds_lot",
            f"shipment of {values.get('units')} units exceeds lot "
            f"{lot['code']!r} with {lot['units']} units",
        )


def excursions(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Excursion logs in the window, newest first."""
    since = (today - timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "cold_store": row["cold_store"],
            "logged_on": row["logged_on"],
            "temperature_mdeg": row["temperature_mdeg"],
            "corrective_action": row["corrective_action"],
        }
        for row in store.all_records("temperature_log", filters={"status": "recorded"})
        if str(row["logged_on"]) >= since and is_excursion(row["temperature_mdeg"])
    ]
    return sorted(rows, key=lambda row: str(row["logged_on"]), reverse=True)


def run_sheet(store: Store, code: str) -> dict[str, object]:
    run = store.get("delivery_run", code)
    shipments = store.all_records("shipment", filters={"delivery_run": code})
    return {
        "run": code,
        "vehicle": run["vehicle"],
        "driver": run["driver"],
        "status": run["status"],
        "return_temperature_mdeg": run["return_temperature_mdeg"],
        "return_excursion": is_excursion(run["return_temperature_mdeg"]),
        "shipments": [
            {
                "code": row["code"],
                "customer": row["customer"],
                "finished_lot": row["finished_lot"],
                "units": row["units"],
                "status": row["status"],
            }
            for row in shipments
        ],
        "total_units": sum(int(row["units"] or 0) for row in shipments),
        "delivered_units": sum(
            int(row["units"] or 0) for row in shipments if row["status"] == "delivered"
        ),
    }


def distribution_summary(store: Store, today: date) -> dict[str, object]:
    recent = excursions(store, today, 7)
    return merged_summary(
        store,
        {
            "excursions_7d": len(recent),
            "units_delivered": sum(
                int(row["units"] or 0)
                for row in store.all_records("shipment", filters={"status": "delivered"})
            ),
        },
        cold_stores="cold_store",
        vehicles="vehicle",
        runs="delivery_run",
        shipments="shipment",
    )


def _route_stop_validate(store: Store, values: Record, existing: Record | None) -> None:
    run = store.find("delivery_run", str(values.get("delivery_run")))
    if (
        existing is None
        and run is not None
        and run["status"]
        in (
            "returned",
            "cancelled",
        )
    ):
        raise conflict(
            "run_closed",
            f"delivery run {run['code']!r} is {run['status']}; "
            "stops are planned before the round closes",
        )
    code = store.conflicting_code(
        "route_stop",
        {
            "delivery_run": values.get("delivery_run"),
            "sequence": values.get("sequence"),
        },
        exclude_statuses=("skipped",),
        existing_code=str(existing["code"]) if existing else None,
    )
    if code is not None:
        raise conflict(
            "stop_sequence_taken",
            f"run {values.get('delivery_run')!r} already has stop {code!r} "
            f"at sequence {values.get('sequence')}",
        )
    if int(values.get("delivered_units") or 0) > int(values.get("planned_units") or 0):
        raise conflict(
            "stop_over_delivered",
            f"delivered {values.get('delivered_units')} units exceeds planned "
            f"{values.get('planned_units')} for this stop",
        )


def route_sheet(store: Store, run_code: str) -> dict[str, object]:
    """Stops for one run in sequence order with delivery totals."""
    run = store.get("delivery_run", run_code)
    stops = [
        {
            "code": row["code"],
            "sequence": row["sequence"],
            "customer": row["customer"],
            "planned_units": row["planned_units"],
            "delivered_units": row["delivered_units"],
            "status": row["status"],
            "arrived_at": row["arrived_at"],
        }
        for row in store.all_records("route_stop", filters={"delivery_run": run_code})
    ]
    stops.sort(key=lambda row: int(str(row["sequence"])))
    return {
        "run": run["code"],
        "run_on": run["run_on"],
        "status": run["status"],
        "stops": stops,
        "planned_units": sum(int(str(row["planned_units"])) for row in stops),
        "delivered_units": sum(
            int(str(row["delivered_units"])) for row in stops if row["status"] == "delivered"
        ),
        "stops_delivered": sum(1 for row in stops if row["status"] == "delivered"),
        "stops_skipped": sum(1 for row in stops if row["status"] == "skipped"),
    }


register("temperature_log", Hooks(validate=_temperature_log_validate))
register(
    "delivery_run",
    Hooks(validate=_run_validate, before_transition=_run_before_transition),
)
register("shipment", Hooks(validate=_shipment_validate))
register("route_stop", Hooks(validate=_route_stop_validate))
