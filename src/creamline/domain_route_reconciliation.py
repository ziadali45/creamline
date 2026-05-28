"""Route reconciliation: stops, shipments, and exceptions agreed.

The route sheet states one run; the exception report states
problems; neither agrees the three records of the same delivery.
This report reconciles, for the runs of a period, what the stops
promised, what the shipments carried, and what the exceptions
credited, per run and per customer. No route distance, stop
service time, or fuel per run is recorded: those figures are
``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_route_fleet_cells import driver_cells, route_name_cells, vehicle_cells
from creamline.domain_route_sections import (
    customer_stop_cells,
    exception_cells,
    reconciliation_cells,
    shipment_cells,
    stop_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import int_field, period_bounds, previous_period

_ROUTE_BASIS = {
    "cohort": "runs dated in the period; their stops, shipments, and exceptions as they stand",
    "stops": "planned against delivered units; sequence and arrival order within each run",
    "shipments": "carried units weighed and valued at the finished lot's recorded figures",
    "reconciliation": "stop promise against shipment units per run-customer pair",
    "exceptions": "credits and affected units against the customers left short",
    "previous": "the same planned, delivered, and carried derivations over the previous period",
}

_ROUTE_GAPS = {
    "route_distance_km": None,
    "stop_service_minutes": None,
    "fuel_per_run_ml": None,
    "driver_hours": None,
}


def _route_cohort(
    store: Store, period: str
) -> tuple[list[Record], list[Record], list[Record], list[Record]]:
    """Runs of a period with their stops, shipments, and exceptions."""
    route_runs = in_period(store.all_records("delivery_run"), "run_on", period)
    run_codes = {str(run["code"]) for run in route_runs}
    route_stops = [
        s for s in store.all_records("route_stop") if str(s["delivery_run"]) in run_codes
    ]
    route_shipments = [
        s for s in store.all_records("shipment") if str(s["delivery_run"]) in run_codes
    ]
    route_exceptions = [
        e for e in store.all_records("delivery_exception") if str(e["delivery_run"]) in run_codes
    ]
    return route_runs, route_stops, route_shipments, route_exceptions


def _route_headline(store: Store, period: str) -> dict[str, int]:
    """Planned, delivered, and carried totals for one period."""
    _runs, headline_stops, headline_shipments, _exceptions = _route_cohort(store, period)
    return {
        "planned_units": sum(int_field(s, "planned_units") for s in headline_stops),
        "delivered_units": sum(int_field(s, "delivered_units") for s in headline_stops),
        "carried_units": sum(int_field(s, "units") for s in headline_shipments),
    }


def _run_cells(
    runs: list[Record], stops: list[Record], shipments: list[Record]
) -> dict[str, object]:
    """One row per run: promise, carriage, and return temperature."""
    stops_by_run = grouped_by(stops, "delivery_run")
    shipments_by_run = grouped_by(shipments, "delivery_run")
    run_rows: dict[str, object] = {}
    for run in sorted(runs, key=lambda row: str(row["code"])):
        run_code = str(run["code"])
        own_stops = stops_by_run.get(run_code, [])
        own_shipments = shipments_by_run.get(run_code, [])
        run_planned = sum(int_field(s, "planned_units") for s in own_stops)
        run_delivered = sum(int_field(s, "delivered_units") for s in own_stops)
        run_rows[run_code] = {
            "run_on": str(run["run_on"]),
            "vehicle": str(run["vehicle"]),
            "driver": str(run["driver"]),
            "status": str(run["status"]),
            "stops": len(own_stops),
            "planned_units": run_planned,
            "delivered_units": run_delivered,
            "fill_bp": ratio_bp_or_none(run_delivered, run_planned),
            "shipments": len(own_shipments),
            "carried_units": sum(int_field(s, "units") for s in own_shipments),
            "return_temperature_mdeg": run.get("return_temperature_mdeg"),
        }
    return run_rows


def route_reconciliation_report(store: Store, period: str) -> dict[str, object]:
    """Stop, shipment, and exception agreement for a period's runs."""
    _route_start, route_end = period_bounds(period)
    runs, stops, shipments, exceptions = _route_cohort(store, period)
    lots = {str(row["code"]): row for row in store.all_records("finished_lot")}
    vehicles = {str(row["code"]): row for row in store.all_records("vehicle")}
    runs_by_code = {str(run["code"]): run for run in runs}
    stop_section = stop_cells(stops)
    shipment_section = shipment_cells(shipments, lots, runs_by_code, vehicles)
    exception_section = exception_cells(exceptions, stops, route_end)
    headline = _route_headline(store, period)
    previous = _route_headline(store, previous_period(period))
    warm_returns = [
        run
        for run in runs
        if run.get("return_temperature_mdeg") is not None
        and int_field(run, "return_temperature_mdeg") > 8000
    ]
    route_sections: dict[str, object] = {
        "runs": {
            "runs": len(runs),
            "runs_by_status": count_by(runs, "status"),
            "runs_by_vehicle": count_by(runs, "vehicle"),
            "runs_by_driver": count_by(runs, "driver"),
            "routes": count_by(runs, "route_name"),
            "runs_without_stops": sorted(
                str(run["code"])
                for run in runs
                if str(run["code"]) not in {str(s["delivery_run"]) for s in stops}
            ),
            "runs_without_shipments": sorted(
                str(run["code"])
                for run in runs
                if str(run["code"]) not in {str(s["delivery_run"]) for s in shipments}
            ),
            "warm_return_run_codes": sorted(str(run["code"]) for run in warm_returns),
            "return_temperature_mdeg": distribution(
                int_field(run, "return_temperature_mdeg")
                for run in runs
                if run.get("return_temperature_mdeg") is not None
            ),
            "by_run": _run_cells(runs, stops, shipments),
        },
        "stops": stop_section,
        "customers": customer_stop_cells(stops),
        "drivers": driver_cells(runs, stops, shipments),
        "vehicles": vehicle_cells(runs, stops, shipments, lots, vehicles),
        "routes": route_name_cells(runs, stops, exceptions),
        "shipments": shipment_section,
        "reconciliation": reconciliation_cells(stops, shipments),
        "exceptions": exception_section,
        "cycle": {
            "planned_units": headline["planned_units"],
            "delivered_units": headline["delivered_units"],
            "carried_units": headline["carried_units"],
            "shortfall_units": headline["planned_units"] - headline["delivered_units"],
            "exception_credit_cents": exception_section["credit_cents"],
            "credit_per_shortfall_unit_cents": (
                int(str(exception_section["credit_cents"]))
                // (headline["planned_units"] - headline["delivered_units"])
                if headline["planned_units"] > headline["delivered_units"]
                else None
            ),
            "carried_over_planned_bp": ratio_bp_or_none(
                headline["carried_units"], headline["planned_units"]
            ),
        },
        "previous": previous_section(
            period,
            previous,
            planned_delta=headline["planned_units"] - previous["planned_units"],
            delivered_delta=headline["delivered_units"] - previous["delivered_units"],
        ),
    }
    return analytics_report(period, _ROUTE_BASIS, route_sections, gaps=dict(_ROUTE_GAPS))
