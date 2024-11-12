"""Fleet depth: excursions, prechecks, exceptions, fuel."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, QA, Cli, SeedStore, refuses, seed_customer, seeder
from test_distribution import seed_run, seed_store_room, seed_vehicle
from test_packaging import seed_lot

from creamline.domain_distribution_fleet import (
    exception_report,
    excursion_report,
    fuel_report,
    precheck_report,
)

seed_excursion = seeder(
    "temperature_excursion",
    {
        "cold_store": "cold-1",
        "started_on": "2026-06-10",
        "started_at": "02:00",
        "ended_on": "2026-06-10",
        "ended_at": "05:30",
        "peak_mdeg": 11000,
        "units_affected": 40,
    },
    code="exc-1",
)
seed_precheck = seeder(
    "vehicle_precheck",
    {
        "vehicle": "van-1",
        "checked_on": "2026-06-10",
        "driver": "mia",
        "fuel_bp": 7500,
        "load_space_mdeg": 3500,
    },
    code="check-1",
)
seed_fuel = seeder(
    "fuel_purchase",
    {
        "vehicle": "van-1",
        "purchased_on": "2026-06-02",
        "litres_ml": 60_000,
        "cost_cents": 9600,
        "odometer_km": 100_000,
    },
    code="fuel-1",
)


def test_excursion_threshold_and_assessment_segregation(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    with refuses("excursion_peak_below_threshold"):
        seed_excursion(seeded, peak_mdeg=8000)
    with refuses("excursion_end_not_after_start"):
        seed_excursion(seeded, ended_at="01:00")
    seed_excursion(seeded)
    with refuses("excursion_no_disposition"):
        seeded.move("temperature_excursion", "exc-1", "assessed", actor=QA)
    seeded.update("temperature_excursion", "exc-1", {"disposition": "quarantined"}, MAKER)
    with refuses("excursion_self_assess"):
        seeded.move("temperature_excursion", "exc-1", "assessed", actor=MAKER)
    assessed = seeded.move("temperature_excursion", "exc-1", "assessed", actor=QA)
    assert assessed["assessed_by"] == QA
    assert assessed["disposition"] == "quarantined"


def test_excursion_report_degree_minutes(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_excursion(seeded)
    seed_excursion(
        seeded,
        "exc-2",
        started_on="2026-06-20",
        started_at="10:00",
        ended_on=None,
        ended_at=None,
        peak_mdeg=9000,
        units_affected=5,
    )
    report = excursion_report(seeded, "2026-06")
    assert report["excursion_count"] == 2
    assert report["open_count"] == 2
    assert report["units_affected"] == 45
    first, second = report["excursions"]  # type: ignore[misc]
    assert first["duration_minutes"] == 210
    assert first["peak_excess_mdeg"] == 3000
    assert first["degree_minutes_mdeg"] == 630_000
    assert second["duration_minutes"] is None
    assert second["degree_minutes_mdeg"] is None
    assert report["by_disposition"] == {"pending_assessment": 2}


def test_precheck_failures_need_written_defects(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    seed_precheck(seeded)
    with refuses("precheck_defects_missing"):
        seed_precheck(seeded, "check-2", refrigeration_ok=0)
    seed_precheck(
        seeded,
        "check-2",
        refrigeration_ok=0,
        tyres_ok=0,
        defects="reefer fan noisy, front left tyre at wear marker",
        load_space_mdeg=9200,
    )
    failures = precheck_report(seeded, date(2026, 6, 15), 30)
    assert [row["code"] for row in failures] == ["check-2"]
    assert failures[0]["failed"] == ["tyres_ok", "refrigeration_ok"]
    assert precheck_report(seeded, date(2026, 8, 1), 30) == []


def test_delivery_exception_units_and_credit_report(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    seed_run(seeded)
    seed_customer(seeded)
    seed_lot(seeded)
    seeded.make(
        "shipment",
        "ship-1",
        delivery_run="run-1",
        customer="deli",
        finished_lot="lot-1",
        units=30,
    )
    exception = {
        "delivery_run": "run-1",
        "customer": "deli",
        "exception_type": "damaged",
        "reported_on": "2026-06-10",
        "units_affected": 4,
        "credit_cents": 3400,
    }
    with refuses("exception_units_exceed_carried"):
        seeded.make("delivery_exception", "exc-x", **{**exception, "units_affected": 31})
    seeded.make("delivery_exception", "dex-1", **exception)
    seeded.make(
        "delivery_exception",
        "dex-2",
        **{**exception, "exception_type": "late", "units_affected": 0, "credit_cents": 500},
    )
    seeded.move("delivery_exception", "dex-2", "resolved")
    report = exception_report(seeded, "2026-06")
    assert report["exception_count"] == 2
    assert report["open_count"] == 1
    assert report["by_type"] == {"damaged": 1, "late": 1}
    assert report["credit_by_customer_cents"] == {"deli": 3900}
    assert report["total_credit_cents"] == 3900


def test_fuel_odometer_and_consumption(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    seed_fuel(seeded)
    with refuses("odometer_backwards"):
        seed_fuel(seeded, "fuel-x", odometer_km=99_999)
    seed_fuel(
        seeded,
        "fuel-2",
        purchased_on="2026-06-20",
        litres_ml=45_000,
        cost_cents=7200,
        odometer_km=100_750,
    )
    report = fuel_report(seeded, "2026-06")
    assert report["total_litres_ml"] == 105_000
    assert report["total_cost_cents"] == 16_800
    vehicle = report["vehicles"][0]  # type: ignore[index]
    assert vehicle["distance_km"] == 750
    assert vehicle["ml_per_km"] == 140
    assert vehicle["cost_cents_per_litre"] == 160
    empty = fuel_report(seeded, "2026-07")
    assert empty["vehicles"] == []


def test_fleet_cli_reports(cli_admin: Cli) -> None:
    distribution = cli_admin.group("distribution")
    excursions = distribution.json("excursion-report", "2026-06")
    assert excursions["excursion_count"] == 0
    prechecks = distribution.json("precheck-failures")
    assert prechecks["count"] == 0
    exceptions = distribution.json("exception-report", "2026-06")
    assert exceptions["total_credit_cents"] == 0
    fuel = distribution.json("fuel-report", "2026-06")
    assert fuel["total_litres_ml"] == 0
