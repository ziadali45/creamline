"""Route reconciliation edges: empty periods, overload, warm returns, CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_packaging import seed_lot

from creamline.domain_route_reconciliation import route_reconciliation_report


def test_route_reconciliation_empty_period(seeded: SeedStore) -> None:
    empty_result = route_reconciliation_report(seeded, "2026-06")
    runs = section(empty_result, "runs")
    assert runs["runs"] == 0
    assert runs["by_run"] == {}
    stops = section(empty_result, "stops")
    assert stops["stops"] == 0
    assert stops["planned_units"] == 0
    assert stops["fill_bp"] is None
    assert stops["sequence_gaps"] == 0
    assert section(stops, "planned_per_stop")["mean"] is None
    shipments = section(empty_result, "shipments")
    assert shipments["carried_units"] == 0
    assert shipments["value_per_carried_unit_cents"] is None
    assert shipments["overloaded_run_codes"] == []
    pairs = section(empty_result, "reconciliation")
    assert pairs["run_customer_pairs"] == 0
    assert pairs["matched_bp"] is None
    exceptions = section(empty_result, "exceptions")
    assert exceptions["exceptions"] == 0
    assert exceptions["credit_per_affected_unit_cents"] is None
    cycle = section(empty_result, "cycle")
    assert cycle["credit_per_shortfall_unit_cents"] is None
    assert cycle["carried_over_planned_bp"] is None
    previous = section(empty_result, "previous")
    assert previous["planned_units"] == 0
    assert previous["planned_delta"] == 0
    gaps = section(empty_result, "gaps")
    assert gaps["stop_service_minutes"] is None
    assert gaps["driver_hours"] is None


def _july_scenario(seeded: SeedStore) -> None:
    seeded.make("vehicle", "bike-1", registration="BK-7", kind="cargo_bike",
        capacity_grams=4_000)  # fmt: skip
    seeded.make("customer", "bistro", name="Bistro Co")
    seeded.make("customer", "hotel", name="Hotel Co")
    seed_lot(seeded, "lot-j", units=60, unit_weight_grams=900, unit_price_cents=1_200,
        packed_on="2026-07-01", expires_on="2026-09-29")  # fmt: skip
    seeded.make("delivery_run", "run-j1", vehicle="bike-1", run_on="2026-07-03", driver="ana",
        route_name="old town", departed_at="07:00", returned_at="11:30",
        return_temperature_mdeg=9_400)  # fmt: skip
    seeded.make("delivery_run", "run-j2", vehicle="bike-1", run_on="2026-07-04", driver="ana",
        route_name="old town")  # fmt: skip
    seeded.make("route_stop", "jstop-1", delivery_run="run-j1", customer="bistro", sequence=1,
        planned_units=8, delivered_units=8, arrived_at="07:40")  # fmt: skip
    seeded.move("route_stop", "jstop-1", "delivered")
    seeded.make("route_stop", "jstop-2", delivery_run="run-j1", customer="hotel", sequence=2,
        planned_units=4, delivered_units=1, arrived_at="08:05")  # fmt: skip
    seeded.move("route_stop", "jstop-2", "delivered")
    seeded.make("route_stop", "jstop-3", delivery_run="run-j2", customer="bistro", sequence=1,
        planned_units=6, delivered_units=0)  # fmt: skip
    seeded.make("shipment", "jship-1", delivery_run="run-j1", customer="bistro",
        finished_lot="lot-j", units=8, delivered_on="2026-07-03")  # fmt: skip
    seeded.move("shipment", "jship-1", "delivered")
    seeded.make("shipment", "jship-2", delivery_run="run-j1", customer="hotel",
        finished_lot="lot-j", units=4, delivered_on="2026-07-05")  # fmt: skip
    seeded.move("shipment", "jship-2", "returned")
    seeded.make("delivery_exception", "jexc-1", delivery_run="run-j1", customer="hotel",
        exception_type="temperature", reported_on="2026-07-03", units_affected=3,
        credit_cents=1_800)  # fmt: skip
    seeded.move("delivery_exception", "jexc-1", "resolved")
    seeded.move("delivery_run", "run-j1", "departed")
    seeded.move("delivery_run", "run-j1", "returned")
    seeded.move("delivery_run", "run-j2", "cancelled")


def test_route_reconciliation_july_overload_and_warm_return(seeded: SeedStore) -> None:
    _july_scenario(seeded)
    july_result = route_reconciliation_report(seeded, "2026-07")
    runs = section(july_result, "runs")
    assert runs["runs"] == 2
    assert runs["runs_by_status"] == {"cancelled": 1, "returned": 1}
    assert runs["warm_return_run_codes"] == ["run-j1"]
    return_temp = section(runs, "return_temperature_mdeg")
    assert return_temp["count"] == 1
    assert return_temp["max"] == 9_400
    stops = section(july_result, "stops")
    assert stops["planned_units"] == 18
    assert stops["delivered_units"] == 9
    assert stops["fill_bp"] == 5000
    assert stops["pending_stops"] == 1
    assert stops["pending_planned_units"] == 6
    assert stops["arrival_inversions"] == 0
    between = section(stops, "minutes_between_arrivals")
    assert between["count"] == 1
    assert between["total"] == 25
    shipments = section(july_result, "shipments")
    assert shipments["carried_units"] == 12
    assert shipments["carried_grams"] == 10_800
    assert shipments["returned_units"] == 4
    assert shipments["overloaded_run_codes"] == ["run-j1"]
    capacity = section(shipments, "capacity_use_bp_per_run")
    assert capacity["max"] == 27_000
    assert shipments["late_landing_codes"] == []
    pairs = section(july_result, "reconciliation")
    assert pairs["matched_pairs"] == 2
    assert pairs["stop_without_shipment_units"] == 6
    assert pairs["absolute_variance_units"] == 6
    exceptions = section(july_result, "exceptions")
    assert exceptions["resolved_exceptions"] == 1
    assert exceptions["resolved_without_resolution_codes"] == ["jexc-1"]
    assert exceptions["credit_per_affected_unit_cents"] == 600
    assert exceptions["short_customers_without_exception"] == ["bistro"]
    cycle = section(july_result, "cycle")
    assert cycle["credit_per_shortfall_unit_cents"] == 200
    assert cycle["carried_over_planned_bp"] == 6667


def test_route_reconciliation_cli(cli_admin: Cli) -> None:
    distribution = cli_admin.group("distribution")
    report = distribution.json("route-reconciliation", "2026-06")
    assert report["period"] == "2026-06"
    assert report["runs"]["runs"] == 0
    assert report["stops"]["planned_units"] == 0
    assert report["reconciliation"]["run_customer_pairs"] == 0
    assert report["gaps"]["route_distance_km"] is None
    text = distribution.ok("route-reconciliation", "2026-06").out
    assert "route_distance_km" in text


def test_route_reconciliation_july_drivers_vehicles_routes(seeded: SeedStore) -> None:
    _july_scenario(seeded)
    july_result = route_reconciliation_report(seeded, "2026-07")
    drivers = section(july_result, "drivers")
    assert section(drivers, "ana")["runs"] == 2
    assert section(drivers, "ana")["vehicles"] == 1
    assert section(drivers, "ana")["stops"] == 3
    assert section(drivers, "ana")["planned_units"] == 18
    assert section(drivers, "ana")["delivered_units"] == 9
    assert section(drivers, "ana")["fill_bp"] == 5000
    assert section(drivers, "ana")["carried_units"] == 12
    assert section(drivers, "ana")["warm_returns"] == 1
    vehicles = section(july_result, "vehicles")
    assert section(vehicles, "bike-1")["runs"] == 2
    assert section(vehicles, "bike-1")["drivers"] == 1
    assert section(vehicles, "bike-1")["capacity_grams"] == 4_000
    assert section(vehicles, "bike-1")["carried_grams"] == 10_800
    assert section(vehicles, "bike-1")["carried_units"] == 12
    assert section(vehicles, "bike-1")["grams_per_run"] == 5_400
    routes = section(july_result, "routes")
    assert section(routes, "old town")["runs"] == 2
    assert section(routes, "old town")["stops"] == 3
    assert section(routes, "old town")["shortfall_units"] == 9
    assert section(routes, "old town")["fill_bp"] == 5000
    assert section(routes, "old town")["exceptions"] == 1
    assert section(routes, "old town")["exception_credit_cents"] == 1_800
    customers = section(july_result, "customers")
    assert section(customers, "bistro")["planned_units"] == 14
    assert section(customers, "bistro")["delivered_units"] == 8
    assert section(customers, "hotel")["shortfall_units"] == 3
    assert section(customers, "hotel")["fill_bp"] == 2500
