"""Driver and vehicle cells for route reconciliation reporting."""

from __future__ import annotations

from creamline.declarations import Record
from creamline.summaries import grouped_by, ratio_bp_or_none, total_of
from creamline.units import int_field, per_of


def driver_cells(
    runs: list[Record], stops: list[Record], shipments: list[Record]
) -> dict[str, object]:
    """Promise and carriage stated per driver across the period."""
    run_driver = {str(run["code"]): str(run["driver"]) for run in runs}
    route_cells: dict[str, object] = {}
    for driver, group in sorted(grouped_by(runs, "driver").items()):
        driver_stops = [s for s in stops if run_driver.get(str(s["delivery_run"])) == driver]
        driver_shipments = [
            s for s in shipments if run_driver.get(str(s["delivery_run"])) == driver
        ]
        driver_planned = total_of(driver_stops, "planned_units")
        driver_delivered = total_of(driver_stops, "delivered_units")
        route_cells[driver] = {
            "runs": len(group),
            "vehicles": len({str(run["vehicle"]) for run in group}),
            "stops": len(driver_stops),
            "planned_units": driver_planned,
            "delivered_units": driver_delivered,
            "fill_bp": ratio_bp_or_none(driver_delivered, driver_planned),
            "carried_units": total_of(driver_shipments, "units"),
            "warm_returns": sum(
                1
                for run in group
                if run.get("return_temperature_mdeg") is not None
                and int_field(run, "return_temperature_mdeg") > 8000
            ),
        }
    return route_cells


def vehicle_cells(
    runs: list[Record],
    stops: list[Record],
    shipments: list[Record],
    lots: dict[str, Record],
    vehicles: dict[str, Record],
) -> dict[str, object]:
    """Load against capacity stated per vehicle across the period."""
    run_vehicle = {str(run["code"]): str(run["vehicle"]) for run in runs}
    route_cells: dict[str, object] = {}
    for vehicle_code, group in sorted(grouped_by(runs, "vehicle").items()):
        vehicle_stops = [
            s for s in stops if run_vehicle.get(str(s["delivery_run"])) == vehicle_code
        ]
        vehicle_shipments = [
            s for s in shipments if run_vehicle.get(str(s["delivery_run"])) == vehicle_code
        ]
        vehicle_grams = sum(
            int_field(s, "units")
            * int_field(lots.get(str(s["finished_lot"]), {}), "unit_weight_grams")
            for s in vehicle_shipments
        )
        vehicle_capacity = int_field(vehicles.get(vehicle_code, {}), "capacity_grams")
        vehicle_planned = total_of(vehicle_stops, "planned_units")
        vehicle_delivered = total_of(vehicle_stops, "delivered_units")
        route_cells[vehicle_code] = {
            "runs": len(group),
            "drivers": len({str(run["driver"]) for run in group}),
            "capacity_grams": vehicle_capacity,
            "carried_grams": vehicle_grams,
            "carried_units": total_of(vehicle_shipments, "units"),
            "planned_units": vehicle_planned,
            "delivered_units": vehicle_delivered,
            "fill_bp": ratio_bp_or_none(vehicle_delivered, vehicle_planned),
            "grams_per_run": per_of(vehicle_grams, len(group)),
        }
    return route_cells


def route_name_cells(
    runs: list[Record], stops: list[Record], exceptions: list[Record]
) -> dict[str, object]:
    """Promise, fill, and credit stated per named route."""
    run_route = {str(run["code"]): str(run["route_name"] or "unnamed") for run in runs}
    route_cells: dict[str, object] = {}
    for route_name in sorted(set(run_route.values())):
        route_runs = [run for run in runs if run_route[str(run["code"])] == route_name]
        route_stops = [s for s in stops if run_route.get(str(s["delivery_run"])) == route_name]
        route_exceptions = [
            e for e in exceptions if run_route.get(str(e["delivery_run"])) == route_name
        ]
        route_planned = total_of(route_stops, "planned_units")
        route_delivered = total_of(route_stops, "delivered_units")
        route_cells[route_name] = {
            "runs": len(route_runs),
            "drivers": len({str(run["driver"]) for run in route_runs}),
            "vehicles": len({str(run["vehicle"]) for run in route_runs}),
            "stops": len(route_stops),
            "planned_units": route_planned,
            "delivered_units": route_delivered,
            "shortfall_units": route_planned - route_delivered,
            "fill_bp": ratio_bp_or_none(route_delivered, route_planned),
            "exceptions": len(route_exceptions),
            "exception_credit_cents": total_of(route_exceptions, "credit_cents"),
        }
    return route_cells
