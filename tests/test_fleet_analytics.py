"""Fleet reliability analytics: prechecks, exceptions, fuel, handovers."""

from __future__ import annotations

from conftest import Cli, SeedStore, seeder
from test_cold_chain import seed_handover, seed_vehicle_check
from test_distribution import seed_run, seed_shipment, seed_vehicle
from test_distribution_fleet import seed_fuel, seed_precheck

from creamline.domain_fleet_analytics import fleet_reliability_report

seed_exception = seeder(
    "delivery_exception",
    {
        "delivery_run": "run-1",
        "customer": "deli",
        "exception_type": "damaged",
        "reported_on": "2026-06-10",
        "units_affected": 2,
        "credit_cents": 1000,
    },
    code="dex-1",
)


def _return_run(seeded: SeedStore, code: str) -> None:
    seeded.move("delivery_run", code, "departed")
    seeded.update("delivery_run", code, return_temperature_mdeg=5200)
    seeded.move("delivery_run", code, "returned")


def _precheck(seeded, code, vehicle="van-1", on="2026-06-10", defects="", **items):
    values = {"vehicle": vehicle, "checked_on": on, "defects": defects}
    seed_precheck(seeded, code, **values, **items)


def _exception(seeded, code, run, kind, on, units, credit):
    values = {"delivery_run": run, "exception_type": kind, "reported_on": on}
    seed_exception(seeded, code, units_affected=units, credit_cents=credit, **values)


def _fuel(seeded, code, vehicle, on, litres, cost, odometer):
    values = {"vehicle": vehicle, "purchased_on": on, "litres_ml": litres}
    seed_fuel(seeded, code, cost_cents=cost, odometer_km=odometer, **values)


def _check(seeded, code, vehicle, on, at, actual, within):
    values = {"vehicle": vehicle, "checked_on": on, "checked_at": at}
    seed_vehicle_check(seeded, code, actual_mdeg=actual, within_band=within, **values)


def _handover(seeded, code, on, from_party, to_party, temp, seal):
    values = {"handed_over_on": on, "from_party": from_party, "to_party": to_party}
    seed_handover(seeded, code, temperature_mdeg=temp, seal_number=seal, **values)


def _seed_fleet(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    seed_vehicle(seeded, "van-2", registration="XYZ-9")
    seed_vehicle(seeded, "van-3", registration="VAN-3")
    seed_precheck(seeded)
    _precheck(seeded, "check-2", defects="reefer noisy, tyre worn", tyres_ok=0, refrigeration_ok=0)
    _precheck(
        seeded, "check-3", on="2026-06-12", defects="reefer short-cycling", refrigeration_ok=0
    )
    _precheck(seeded, "check-4", vehicle="van-2", defects="tail light out", lights_ok=0)
    _precheck(seeded, "check-5", vehicle="van-2", on="2026-06-11")
    seed_run(seeded)
    seed_run(seeded, "run-2", run_on="2026-06-12")
    seed_run(seeded, "run-3", vehicle="van-2", run_on="2026-06-15")
    seed_run(seeded, "run-4", vehicle="van-2", run_on="2026-06-16")
    for code in ("run-1", "run-2", "run-4"):
        _return_run(seeded, code)
    seed_shipment(seeded)
    seed_exception(seeded)
    _exception(seeded, "dex-2", "run-1", "late", "2026-06-10", 0, 500)
    _exception(seeded, "dex-3", "run-2", "temperature", "2026-06-12", 1, 2000)
    seed_fuel(seeded)
    _fuel(seeded, "fuel-2", "van-1", "2026-06-21", 44_000, 7040, 100_700)
    _fuel(seeded, "fuel-3", "van-2", "2026-06-05", 30_000, 4800, 50_000)
    _fuel(seeded, "fuel-4", "van-3", "2026-06-07", 10_000, 1600, 1000)
    seed_vehicle_check(seeded)
    _check(seeded, "vcheck-2", "van-1", "2026-06-10", "07:15", 7500, 0)
    _check(seeded, "vcheck-3", "van-2", "2026-06-11", "06:30", 4300, 1)
    seed_handover(seeded)
    _handover(
        seeded, "hand-2", "2026-06-12", "Northgate Logistics", "City Cold Logistics", 9400, ""
    )
    _handover(seeded, "hand-3", "2026-06-15", "City Cold Logistics", "Deli Co", 4800, "SEAL-91")


def test_fleet_reliability_exact_figures(seeded: SeedStore) -> None:
    _seed_fleet(seeded)
    report = fleet_reliability_report(seeded, "2026-06")
    prechecks = report["prechecks"]  # type: ignore[attr-defined]
    assert prechecks["checks"] == 5
    assert prechecks["failed"] == 3
    assert prechecks["pass_bp"] == 4000
    assert prechecks["failure_items"] == {
        "tyres_ok": 1,
        "refrigeration_ok": 2,
        "lights_ok": 1,
    }
    van1 = prechecks["by_vehicle"]["van-1"]
    assert van1["checks"] == 3
    assert van1["passed"] == 1
    assert van1["failed"] == 2
    assert van1["pass_bp"] == 3333
    assert van1["repeat_failure"] is True
    assert prechecks["by_vehicle"]["van-2"]["repeat_failure"] is False
    assert prechecks["repeat_failure_vehicles"] == ["van-1"]

    exceptions = report["exceptions"]  # type: ignore[attr-defined]
    assert exceptions["exceptions"] == 3
    assert exceptions["by_type"] == {"damaged": 1, "late": 1, "temperature": 1}
    assert exceptions["by_vehicle"] == {"van-1": 3}
    assert exceptions["by_run"] == {"run-1": 2, "run-2": 1}
    assert exceptions["unknown_run_exceptions"] == 0
    assert exceptions["units_affected"] == 3
    assert exceptions["credit_cents"] == 3500
    assert exceptions["runs_in_period"] == 4
    assert exceptions["runs_by_status"] == {"returned": 3, "planned": 1}
    assert exceptions["completed_runs"] == 3
    assert exceptions["exception_rate_per_completed_run_bp"] == 10000

    fuel = report["fuel"]  # type: ignore[attr-defined]
    by_vehicle = {row["vehicle"]: row for row in fuel["by_vehicle"]}
    assert by_vehicle["van-1"]["distance_km"] == 700
    assert by_vehicle["van-1"]["ml_per_km"] == 148
    assert by_vehicle["van-1"]["cost_cents_per_km"] == 23  # 16640 // 700
    assert by_vehicle["van-1"]["cost_cents_per_completed_run"] == 8320
    assert by_vehicle["van-1"]["litres_ml_per_completed_run"] == 52000
    assert by_vehicle["van-2"]["distance_km"] == 0
    assert by_vehicle["van-2"]["cost_cents_per_km"] is None
    assert by_vehicle["van-2"]["cost_cents_per_completed_run"] == 4800
    assert by_vehicle["van-3"]["cost_cents_per_completed_run"] is None
    assert fuel["total_cost_cents"] == 23040
    assert fuel["total_litres_ml"] == 144000
    assert fuel["single_purchase_vehicles"] == ["van-2", "van-3"]
    assert fuel["vehicles_without_completed_runs"] == ["van-3"]

    checks = report["vehicle_temperature_checks"]  # type: ignore[attr-defined]
    assert checks["checks"] == 3
    assert checks["out_of_band"] == 1
    assert checks["out_of_band_bp"] == 3333
    assert checks["by_vehicle"]["van-1"]["out_of_band_bp"] == 5000
    assert checks["by_vehicle"]["van-1"]["mean_abs_deviation_mdeg"] == 2350
    assert checks["by_vehicle"]["van-2"]["mean_abs_deviation_mdeg"] == 300
    assert checks["vehicles_latest_outside"] == ["van-1"]

    handovers = report["handovers"]  # type: ignore[attr-defined]
    assert handovers["handovers"] == 3
    assert handovers["warm_handovers"] == 1
    assert handovers["missing_temperature_handovers"] == 0
    assert handovers["temperature_mdeg"]["mean"] == 6433
    assert handovers["temperature_mdeg"]["median"] == 5100
    assert handovers["temperature_mdeg"]["max"] == 9400
    assert handovers["by_party"]["Northgate Logistics"] == {"handovers": 2, "warm": 1}
    assert handovers["by_party"]["City Cold Logistics"] == {"handovers": 2, "warm": 1}
    assert handovers["by_party"]["Deli Co"] == {"handovers": 1, "warm": 0}
    assert handovers["successive_gap_days"] == {
        "count": 2,
        "total": 5,
        "mean": 2,
        "median": 2,
        "min": 2,
        "max": 3,
    }
    assert handovers["successive_gap_minutes"]["mean"] == 3600
    assert handovers["successive_gap_minutes"]["median"] == 3600
    assert handovers["successive_gap_minutes"]["max"] == 4320
    assert handovers["shipments_with_multiple_handovers"] == 1
    assert handovers["first_handover_lag_days"]["mean"] == 0
    assert handovers["negative_lag_handovers"] == 0
    assert handovers["unknown_shipment_handovers"] == 0
    assert handovers["warm_shipments"] == ["ship-1"]


def test_fleet_reliability_empty_period(seeded: SeedStore) -> None:
    empty = fleet_reliability_report(seeded, "2026-06")
    assert empty["prechecks"]["pass_bp"] is None  # type: ignore[index]
    assert empty["exceptions"]["exception_rate_per_completed_run_bp"] is None  # type: ignore[index]
    assert empty["handovers"]["successive_gap_days"]["count"] == 0  # type: ignore[index]


def test_fleet_reliability_command_through_cli(cli_admin: Cli) -> None:
    report = cli_admin.group("distribution").json("fleet-reliability", "2026-06")
    assert report["prechecks"]["checks"] == 0
    assert report["fuel"]["by_vehicle"] == []
