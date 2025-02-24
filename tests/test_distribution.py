"""Distribution area: excursions, vehicle readiness, runs, shipments."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import MAKER, Cli, SeedStore, refuses, seed_customer, seeder
from test_packaging import seed_lot

seed_store_room = seeder(
    "cold_store",
    {"name": "Cold Store 1", "capacity_pallets": 40, "target_mdeg": 4000},
    code="cold-1",
)


seed_vehicle = seeder(
    "vehicle",
    {"registration": "ABC-123", "kind": "refrigerated_van", "capacity_grams": 800_000},
    code="van-1",
)


_seed_run = seeder(
    "delivery_run",
    {"vehicle": "van-1", "run_on": "2026-06-10", "driver": "mia", "route_name": "north loop"},
    code="run-1",
)


def seed_run(seeded: SeedStore, code: str | None = None, **overrides: object) -> None:
    """Seed a delivery run, ensuring its vehicle exists first."""
    if seeded.find("vehicle", str(overrides.get("vehicle", "van-1"))) is None:
        seed_vehicle(seeded, str(overrides.get("vehicle", "van-1")))
    _seed_run(seeded, code, **overrides)


_seed_shipment = seeder(
    "shipment",
    {"delivery_run": "run-1", "customer": "deli", "finished_lot": "lot-1", "units": 12},
    code="ship-1",
)


def seed_shipment(seeded: SeedStore, code: str | None = None, **overrides: object) -> None:
    """Seed a shipment, ensuring run, customer, and lot exist first."""
    if seeded.find("delivery_run", "run-1") is None:
        seed_run(seeded)
    if seeded.find("customer", "deli") is None:
        seed_customer(seeded)
    if seeded.find("finished_lot", "lot-1") is None:
        seed_lot(seeded)
    _seed_shipment(seeded, code, **overrides)


def test_excursion_log_needs_corrective_action(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    log = {"cold_store": "cold-1", "logged_on": "2026-06-10", "logger": "mia"}
    seeded.make("temperature_log", "log-1", temperature_mdeg=4500, **log)
    seeded.make("temperature_log", "log-2", temperature_mdeg=8000, **log)
    with refuses("excursion_action_required"):
        seeded.make("temperature_log", "log-3", temperature_mdeg=9500, **log)
    seeded.make(
        "temperature_log",
        "log-3",
        temperature_mdeg=9500,
        corrective_action="moved pallets to cold-2, engineer called",
        **log,
    )
    assert seeded.get("temperature_log", "log-3")["status"] == "recorded"


def test_run_needs_active_vehicle_and_return_temperature(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    seeded.move("vehicle", "van-1", "maintenance")
    with refuses("vehicle_not_active"):
        seed_run(seeded)
    seeded.move("vehicle", "van-1", "active")
    seed_run(seeded)
    seeded.move("delivery_run", "run-1", "departed")
    with refuses("return_temperature_required"):
        seeded.move("delivery_run", "run-1", "returned")
    seeded.update("delivery_run", "run-1", {"return_temperature_mdeg": 5200}, MAKER)
    assert seeded.move("delivery_run", "run-1", "returned")["status"] == "returned"


def test_shipment_units_bounded_by_lot(seeded: SeedStore) -> None:
    seed_run(seeded)
    seed_lot(seeded, units=30)
    seed_customer(seeded)
    shipment = {"delivery_run": "run-1", "customer": "deli", "finished_lot": "lot-1"}
    with refuses("shipment_exceeds_lot"):
        seeded.make("shipment", "ship-x", units=31, **shipment)
    seeded.make("shipment", "ship-1", units=30, **shipment)
    seeded.move("shipment", "ship-1", "delivered")
    assert seeded.get("shipment", "ship-1")["status"] == "delivered"


def test_distribution_cli(cli_admin: Cli) -> None:
    distribution_cli = cli_admin.group("distribution")
    today = date.today()
    distribution_cli.add("cold-store", "cold-1", name="Cold Store 1", capacity_pallets=40)
    distribution_cli.add(
        "temperature-log",
        "log-1",
        cold_store="cold-1",
        logged_on=today.isoformat(),
        temperature_mdeg=9800,
        corrective_action="door seal replaced",
    )
    distribution_cli.add(
        "temperature-log",
        "log-old",
        cold_store="cold-1",
        logged_on=(today - timedelta(days=30)).isoformat(),
        temperature_mdeg=9900,
        corrective_action="compressor serviced",
    )
    report = distribution_cli.json("excursions", "--within-days", "7")
    assert report["count"] == 1
    assert report["excursions"][0]["code"] == "log-1"
    distribution_cli.add("vehicle", "van-1", registration="ABC-123", kind="refrigerated_van")
    distribution_cli.add(
        "delivery-run", "run-1", vehicle="van-1", run_on=today.isoformat(), driver="mia"
    )
    sheet = distribution_cli.json("run-sheet", "run-1")
    assert sheet["total_units"] == 0
    assert sheet["return_excursion"] is False
    summary = distribution_cli.json("summary")
    assert summary["excursions_7d"] == 1
    assert summary["vehicles_by_status"]["active"] == 1


seed_stop = seeder(
    "route_stop", {"delivery_run": "run-1", "customer": "deli", "sequence": 1, "planned_units": 24}
)


def test_route_stop_sequence_and_delivery_totals(seeded: SeedStore) -> None:
    seed_run(seeded)
    seed_customer(seeded)
    seed_customer(seeded, "cafe", name="Cafe Co")
    seed_stop(seeded, "stop-1")
    with refuses("stop_sequence_taken"):
        seed_stop(seeded, "stop-2", customer="cafe")
    seed_stop(seeded, "stop-2", customer="cafe", sequence=2, planned_units=12)
    with refuses("stop_over_delivered"):
        seeded.update("route_stop", "stop-1", {"delivered_units": 25}, MAKER)
    seeded.update("route_stop", "stop-1", {"delivered_units": 24}, MAKER)
    seeded.move("route_stop", "stop-1", "delivered")
    seeded.move("route_stop", "stop-2", "skipped")
    from creamline.domain_distribution import route_sheet

    sheet = route_sheet(seeded, "run-1")
    assert sheet["planned_units"] == 36
    assert sheet["delivered_units"] == 24
    assert sheet["stops_delivered"] == 1
    assert sheet["stops_skipped"] == 1
    # Skipped stop frees its sequence.
    seed_stop(seeded, "stop-3", customer="cafe", sequence=2, planned_units=6)


def test_route_stop_refused_on_closed_run(seeded: SeedStore) -> None:
    seed_run(seeded)
    seed_customer(seeded)
    seeded.move("delivery_run", "run-1", "cancelled")
    with refuses("run_closed"):
        seed_stop(seeded, "stop-1")


def test_route_sheet_cli(cli_admin: Cli) -> None:
    distribution_cli = cli_admin.group("distribution")
    distribution_cli.add(
        "vehicle", "van-1", registration="ABC-123", kind="refrigerated_van", capacity_grams=800000
    )
    distribution_cli.add(
        "delivery-run", "run-1", vehicle="van-1", run_on="2026-06-10", driver="mia"
    )
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    distribution_cli.add(
        "route-stop", "stop-1", delivery_run="run-1", customer="deli", sequence=1, planned_units=24
    )
    sheet = distribution_cli.json("route-sheet", "run-1")
    assert sheet["planned_units"] == 24
    assert sheet["stops"][0]["customer"] == "deli"
