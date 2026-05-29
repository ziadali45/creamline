"""Route reconciliation: exact stop, shipment, and exception figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_packaging import seed_lot

from creamline.domain_route_reconciliation import route_reconciliation_report

_VEHICLES = (
    ("van-a", "AA-101", "refrigerated_van", 100_000),
    ("van-b", "BB-202", "refrigerated_truck", 50_000),
)
_CUSTOMERS = (("deli", "Deli Co"), ("cafe", "Cafe Co"), ("grocer", "Grocer Co"))
_RUNS = (
    ("run-0", "van-a", "2026-05-15", "mia", "north loop"),
    ("run-1", "van-a", "2026-06-10", "mia", "north loop"),
    ("run-2", "van-b", "2026-06-12", "sam", "south loop"),
    ("run-3", "van-a", "2026-06-20", "mia", "north loop"),
)
_STOPS = (
    ("stop-0", "run-0", "deli", 1, 10, 9, "08:00", "delivered"),
    ("stop-1", "run-1", "deli", 1, 20, 20, "08:30", "delivered"),
    ("stop-2", "run-1", "cafe", 2, 10, 7, "08:10", "delivered"),
    ("stop-3", "run-1", "grocer", 4, 12, 0, None, "skipped"),
    ("stop-4", "run-2", "deli", 1, 15, 15, None, "delivered"),
    ("stop-5", "run-2", "cafe", 2, 5, 5, "09:00", "delivered"),
)
_SHIPMENTS = (
    ("ship-0", "run-0", "deli", "lot-a", 9, "2026-05-15", "delivered"),
    ("ship-1", "run-1", "deli", "lot-a", 20, "2026-06-10", "delivered"),
    ("ship-2", "run-1", "cafe", "lot-a", 8, "2026-06-11", "delivered"),
    ("ship-3", "run-2", "deli", "lot-b", 15, "2026-06-12", "delivered"),
    ("ship-4", "run-2", "grocer", "lot-a", 6, None, "loaded"),
)
_EXCEPTIONS = (
    ("exc-1", "run-1", "cafe", "short", "2026-06-11", 3, 900, None, "open"),
    ("exc-2", "run-1", "grocer", "refused", "2026-06-10", 12, 0, "refused at door", "resolved"),
    ("exc-3", "run-2", "deli", "damaged", "2026-06-13", 2, 500, None, "open"),
)


def _route_scenario(seeded: SeedStore) -> None:
    for code, registration, kind, capacity in _VEHICLES:
        seeded.make("vehicle", code, registration=registration, kind=kind, capacity_grams=capacity)
    for code, name in _CUSTOMERS:
        seeded.make("customer", code, name=name)
    seed_lot(seeded, "lot-a", units=100, unit_weight_grams=500, unit_price_cents=850,
        packed_on="2026-06-01", expires_on="2026-08-30")  # fmt: skip
    seed_lot(seeded, "lot-b", units=80, unit_weight_grams=250, unit_price_cents=400,
        packed_on="2026-03-07", expires_on="2026-06-05")  # fmt: skip
    for code, vehicle, run_on, driver, route_name in _RUNS:
        seeded.make("delivery_run", code, vehicle=vehicle, run_on=run_on, driver=driver,
            route_name=route_name)  # fmt: skip
    for code, run, customer, sequence, planned, delivered, arrived, status in _STOPS:
        seeded.make("route_stop", code, delivery_run=run, customer=customer, sequence=sequence,
            planned_units=planned, delivered_units=delivered, arrived_at=arrived)  # fmt: skip
        seeded.move("route_stop", code, status)
    for code, run, customer, lot, units, delivered_on, status in _SHIPMENTS:
        seeded.make("shipment", code, delivery_run=run, customer=customer, finished_lot=lot,
            units=units, delivered_on=delivered_on)  # fmt: skip
        if status != "loaded":
            seeded.move("shipment", code, status)
    for code, run, customer, kind, reported, affected, credit, resolution, status in _EXCEPTIONS:
        seeded.make("delivery_exception", code, delivery_run=run, customer=customer,
            exception_type=kind, reported_on=reported, units_affected=affected,
            credit_cents=credit, resolution=resolution)  # fmt: skip
        if status != "open":
            seeded.move("delivery_exception", code, status)


def test_route_reconciliation_runs_and_stops(seeded: SeedStore) -> None:
    _route_scenario(seeded)
    route_result = route_reconciliation_report(seeded, "2026-06")
    runs = section(route_result, "runs")
    assert runs["runs"] == 3
    assert runs["runs_by_vehicle"] == {"van-a": 2, "van-b": 1}
    assert runs["runs_by_driver"] == {"mia": 2, "sam": 1}
    assert runs["routes"] == {"north loop": 2, "south loop": 1}
    assert runs["runs_without_stops"] == ["run-3"]
    assert runs["runs_without_shipments"] == ["run-3"]
    assert runs["warm_return_run_codes"] == []
    by_run = section(runs, "by_run")
    assert section(by_run, "run-1")["planned_units"] == 42
    assert section(by_run, "run-1")["delivered_units"] == 27
    assert section(by_run, "run-1")["fill_bp"] == 6429
    assert section(by_run, "run-1")["carried_units"] == 28
    assert section(by_run, "run-2")["fill_bp"] == 10000
    assert section(by_run, "run-3")["stops"] == 0
    assert section(by_run, "run-3")["fill_bp"] is None
    stops = section(route_result, "stops")
    assert stops["stops"] == 5
    assert stops["stops_by_status"] == {"delivered": 4, "skipped": 1}
    assert stops["planned_units"] == 62
    assert stops["delivered_units"] == 47
    assert stops["shortfall_units"] == 15
    assert stops["fill_bp"] == 7581
    assert stops["full_stops"] == 3
    assert stops["short_stops"] == 2
    assert stops["short_stop_codes"] == ["stop-2", "stop-3"]
    assert stops["skipped_planned_units"] == 12
    assert stops["pending_stops"] == 0
    assert stops["runs_with_stops"] == 2
    assert stops["sequence_gaps"] == 1
    assert stops["arrivals_stamped"] == 3
    assert stops["delivered_without_arrival_codes"] == ["stop-4"]
    assert stops["arrival_inversions"] == 1
    assert stops["customers_served"] == 3
    assert stops["repeat_customer_stops"] == 2
    planned_dist = section(stops, "planned_per_stop")
    assert planned_dist["count"] == 5
    assert planned_dist["total"] == 62
    assert planned_dist["median"] == 12
    assert planned_dist["min"] == 5
    assert planned_dist["max"] == 20
    customers = section(route_result, "customers")
    assert section(customers, "deli")["planned_units"] == 35
    assert section(customers, "deli")["fill_bp"] == 10000
    assert section(customers, "cafe")["delivered_units"] == 12
    assert section(customers, "cafe")["shortfall_units"] == 3
    assert section(customers, "cafe")["fill_bp"] == 8000
    assert section(customers, "grocer")["skipped"] == 1
    assert section(customers, "grocer")["fill_bp"] == 0


def test_route_reconciliation_shipments_and_pairs(seeded: SeedStore) -> None:
    _route_scenario(seeded)
    route_result = route_reconciliation_report(seeded, "2026-06")
    shipments = section(route_result, "shipments")
    assert shipments["shipments"] == 4
    assert shipments["shipments_by_status"] == {"delivered": 3, "loaded": 1}
    assert shipments["carried_units"] == 49
    assert shipments["delivered_shipment_units"] == 43
    assert shipments["loaded_units"] == 6
    assert shipments["returned_units"] == 0
    assert shipments["carried_grams"] == 20_750
    assert shipments["carried_value_cents"] == 34_900
    assert shipments["value_per_carried_unit_cents"] == 712
    assert shipments["grams_per_carried_unit"] == 423
    assert shipments["lots_carried"] == 2
    assert shipments["expired_lot_shipment_codes"] == ["ship-3"]
    assert shipments["expired_lot_units"] == 15
    assert shipments["overloaded_run_codes"] == []
    assert shipments["same_day_deliveries"] == 2
    assert shipments["late_landing_codes"] == ["ship-2"]
    lag = section(shipments, "delivery_lag_days")
    assert lag["count"] == 3
    assert lag["total"] == 1
    assert lag["max"] == 1
    capacity = section(shipments, "capacity_use_bp_per_run")
    assert capacity["count"] == 2
    assert capacity["max"] == 1400
    pairs = section(route_result, "reconciliation")
    assert pairs["run_customer_pairs"] == 6
    assert pairs["matched_pairs"] == 2
    assert pairs["over_shipped_pairs"] == 1
    assert pairs["over_shipped_units"] == 6
    assert pairs["under_shipped_pairs"] == 1
    assert pairs["under_shipped_units"] == 2
    assert pairs["stop_without_shipment_pairs"] == 2
    assert pairs["stop_without_shipment_units"] == 17
    assert pairs["shipment_without_stop_pairs"] == 1
    assert pairs["shipment_without_stop_units"] == 6
    assert pairs["handed_over_shipped_pairs"] == 1
    assert pairs["absolute_variance_units"] == 25
    assert pairs["matched_bp"] == 3333


def test_route_reconciliation_exceptions_cycle_previous(seeded: SeedStore) -> None:
    _route_scenario(seeded)
    route_result = route_reconciliation_report(seeded, "2026-06")
    exceptions = section(route_result, "exceptions")
    assert exceptions["exceptions"] == 3
    assert exceptions["exceptions_by_type"] == {"damaged": 1, "refused": 1, "short": 1}
    assert exceptions["units_affected"] == 17
    assert exceptions["credit_cents"] == 1400
    assert exceptions["credit_per_affected_unit_cents"] == 82
    assert exceptions["open_exceptions"] == 2
    assert exceptions["open_credit_cents"] == 1400
    assert exceptions["resolved_without_resolution_codes"] == []
    assert exceptions["short_customers_with_exception"] == 2
    assert exceptions["short_customers_without_exception"] == []
    assert exceptions["exception_customers_without_shortfall"] == ["deli"]
    assert exceptions["credit_by_type_cents"] == {"damaged": 500, "refused": 0, "short": 900}
    open_age = section(exceptions, "open_age_days_at_period_end")
    assert open_age["count"] == 2
    assert open_age["max"] == 19
    cycle = section(route_result, "cycle")
    assert cycle["planned_units"] == 62
    assert cycle["delivered_units"] == 47
    assert cycle["carried_units"] == 49
    assert cycle["shortfall_units"] == 15
    assert cycle["exception_credit_cents"] == 1400
    assert cycle["credit_per_shortfall_unit_cents"] == 93
    assert cycle["carried_over_planned_bp"] == 7903
    previous = section(route_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["planned_units"] == 10
    assert previous["delivered_units"] == 9
    assert previous["carried_units"] == 9
    assert previous["planned_delta"] == 52
    assert previous["delivered_delta"] == 38
    gaps = section(route_result, "gaps")
    assert gaps["route_distance_km"] is None
    assert gaps["fuel_per_run_ml"] is None
    basis = section(route_result, "basis")
    assert set(basis) == {
        "cohort",
        "stops",
        "shipments",
        "reconciliation",
        "exceptions",
        "previous",
    }


def test_route_reconciliation_drivers_vehicles_routes(seeded: SeedStore) -> None:
    _route_scenario(seeded)
    route_result = route_reconciliation_report(seeded, "2026-06")
    drivers = section(route_result, "drivers")
    assert section(drivers, "mia")["runs"] == 2
    assert section(drivers, "mia")["stops"] == 3
    assert section(drivers, "mia")["planned_units"] == 42
    assert section(drivers, "mia")["delivered_units"] == 27
    assert section(drivers, "mia")["fill_bp"] == 6429
    assert section(drivers, "mia")["carried_units"] == 28
    assert section(drivers, "mia")["warm_returns"] == 0
    assert section(drivers, "sam")["runs"] == 1
    assert section(drivers, "sam")["planned_units"] == 20
    assert section(drivers, "sam")["fill_bp"] == 10000
    assert section(drivers, "sam")["carried_units"] == 21
    vehicles = section(route_result, "vehicles")
    assert section(vehicles, "van-a")["runs"] == 2
    assert section(vehicles, "van-a")["capacity_grams"] == 100_000
    assert section(vehicles, "van-a")["carried_grams"] == 14_000
    assert section(vehicles, "van-a")["grams_per_run"] == 7_000
    assert section(vehicles, "van-b")["carried_grams"] == 6_750
    assert section(vehicles, "van-b")["grams_per_run"] == 6_750
    assert section(vehicles, "van-b")["fill_bp"] == 10000
    routes = section(route_result, "routes")
    assert section(routes, "north loop")["runs"] == 2
    assert section(routes, "north loop")["planned_units"] == 42
    assert section(routes, "north loop")["shortfall_units"] == 15
    assert section(routes, "north loop")["exceptions"] == 2
    assert section(routes, "north loop")["exception_credit_cents"] == 900
    assert section(routes, "south loop")["runs"] == 1
    assert section(routes, "south loop")["fill_bp"] == 10000
    assert section(routes, "south loop")["exception_credit_cents"] == 500


def test_route_reconciliation_distributions(seeded: SeedStore) -> None:
    _route_scenario(seeded)
    route_result = route_reconciliation_report(seeded, "2026-06")
    stops = section(route_result, "stops")
    per_run = section(stops, "stops_per_run")
    assert per_run["count"] == 2
    assert per_run["total"] == 5
    assert per_run["min"] == 2
    assert per_run["max"] == 3
    delivered_dist = section(stops, "delivered_per_stop")
    assert delivered_dist["total"] == 47
    assert delivered_dist["median"] == 7
    shortfall_dist = section(stops, "shortfall_per_short_stop")
    assert shortfall_dist["count"] == 2
    assert shortfall_dist["total"] == 15
    assert shortfall_dist["min"] == 3
    assert shortfall_dist["max"] == 12
    last_sequence = section(stops, "last_sequence_per_run")
    assert last_sequence["max"] == 4
    arrivals = section(stops, "first_arrival_minute")
    assert arrivals["count"] == 3
    assert arrivals["min"] == 490
    assert arrivals["max"] == 540
    pairs = section(route_result, "reconciliation")
    variance = section(pairs, "pair_variance_units")
    assert variance["count"] == 6
    assert variance["total"] == -13
    assert variance["min"] == -12
    assert variance["max"] == 6
