"""Plant depth: chemical dosing, downtime, boiler logs."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, Cli, SeedStore, make, refuses, seeder

from creamline.domain_operations_plant import (
    achieved_concentration_bp,
    boiler_report,
    chemical_stock_report,
    downtime_minutes,
    downtime_report,
)

seed_lot = seeder(
    "cip_chemical_lot",
    {
        "chemical": "caustic",
        "supplier": "ChemCo",
        "received_on": "2026-06-01",
        "quantity_ml": 100_000,
        "concentration_bp": 5000,
        "expires_on": "2026-12-01",
    },
    code="caustic-1",
)
seed_dose = seeder(
    "chemical_dose",
    {
        "cip_cycle": "cip-1",
        "chemical_lot": "caustic-1",
        "dosed_ml": 20_000,
        "solution_volume_ml": 500_000,
        "target_concentration_bp": 200,
    },
    code="dose-1",
)
seed_downtime = seeder(
    "equipment_downtime",
    {
        "equipment": "past-1",
        "started_on": "2026-06-10",
        "started_at": "22:00",
        "cause": "breakdown",
        "production_lost_ml": 250_000,
    },
    code="down-1",
)


def seed_plant(seeded: SeedStore) -> None:
    make(seeded, "equipment", "past-1", name="Pasteuriser 1", kind="pasteuriser")
    make(
        seeded,
        "cip_cycle",
        "cip-1",
        equipment="past-1",
        cycle_on="2026-06-10",
        caustic_bp=200,
        temperature_mdeg=75_000,
        duration_minutes=30,
        rinse_ph_centi=720,
    )


def test_chemical_lot_expiry_must_follow_receipt(seeded: SeedStore) -> None:
    with refuses("chemical_expiry_not_after_receipt"):
        seed_lot(seeded, expires_on="2026-06-01")
    seed_lot(seeded)
    assert seeded.get("cip_chemical_lot", "caustic-1")["status"] == "active"


def test_dose_concentration_band_and_lot_cap(seeded: SeedStore) -> None:
    seed_plant(seeded)
    seed_lot(seeded)
    lot = seeded.get("cip_chemical_lot", "caustic-1")
    assert achieved_concentration_bp(lot, 20_000, 500_000) == 200
    with refuses("dose_concentration_out_of_band"):
        seed_dose(seeded, dosed_ml=10_000)  # achieves 100bp against 200 target
    seed_dose(seeded)
    seed_dose(seeded, "dose-2")
    with refuses("dose_exceeds_lot"):
        seed_dose(seeded, "dose-3", dosed_ml=90_000, solution_volume_ml=2_250_000)
    report = chemical_stock_report(seeded, date(2026, 11, 15))
    assert report["remaining_by_chemical_ml"] == {"caustic": 60_000}
    assert report["expiring_soon"] == ["caustic-1"]
    assert report["expired"] == []
    later = chemical_stock_report(seeded, date(2026, 12, 15))
    assert later["expired"] == ["caustic-1"]


def test_lot_depletes_at_zero_and_void_restores(seeded: SeedStore) -> None:
    seed_plant(seeded)
    seed_lot(seeded, "caustic-small", quantity_ml=20_000)
    seed_dose(seeded, chemical_lot="caustic-small")
    assert seeded.get("cip_chemical_lot", "caustic-small")["status"] == "depleted"
    with refuses("chemical_lot_not_active"):
        seed_dose(seeded, "dose-2", chemical_lot="caustic-small")
    seeded.move("chemical_dose", "dose-1", "void")
    assert seeded.get("cip_chemical_lot", "caustic-small")["status"] == "active"
    report = chemical_stock_report(seeded, date(2026, 6, 15))
    assert report["remaining_by_chemical_ml"] == {"caustic": 20_000}


def test_downtime_lifecycle_and_duration(seeded: SeedStore) -> None:
    seed_plant(seeded)
    seed_downtime(seeded)
    with refuses("downtime_already_open"):
        seed_downtime(seeded, "down-2", started_at="23:00")
    with refuses("downtime_no_end"):
        seeded.move("equipment_downtime", "down-1", "closed")
    with refuses("downtime_end_not_after_start"):
        seeded.update(
            "equipment_downtime",
            "down-1",
            {"ended_on": "2026-06-10", "ended_at": "21:00"},
            MAKER,
        )
    seeded.update(
        "equipment_downtime",
        "down-1",
        {"ended_on": "2026-06-11", "ended_at": "01:30"},
        MAKER,
    )
    closed = seeded.move("equipment_downtime", "down-1", "closed")
    assert downtime_minutes(closed) == 210  # 22:00 to 01:30 next day
    seed_downtime(
        seeded,
        "down-2",
        started_on="2026-06-12",
        started_at="06:00",
        ended_on="2026-06-12",
        ended_at="06:45",
        cause="cleaning",
        production_lost_ml=0,
    )
    seeded.move("equipment_downtime", "down-2", "closed")
    report = downtime_report(seeded, "2026-06")
    assert report["stoppage_count"] == 2
    assert report["total_minutes"] == 255
    assert report["minutes_by_cause"] == {"breakdown": 210, "cleaning": 45}
    assert report["minutes_by_equipment"] == {"past-1": 255}
    assert report["production_lost_ml"] == 250_000
    assert report["open_count"] == 0
    empty = downtime_report(seeded, "2026-07")
    assert empty["total_minutes"] == 0


def test_boiler_logs_and_band_flags(seeded: SeedStore) -> None:
    seed_plant(seeded)
    make(seeded, "equipment", "boiler-1", name="Boiler 1", kind="boiler")
    log = {
        "equipment": "boiler-1",
        "logged_on": "2026-06-10",
        "pressure_kpa": 800,
        "water_level_bp": 5500,
        "blowdown_minutes": 5,
        "treatment_ml": 250,
    }
    with refuses("boiler_log_wrong_equipment"):
        seeded.make("boiler_log", "blog-x", **{**log, "equipment": "past-1"})
    seeded.make("boiler_log", "blog-1", **log)
    seeded.make(
        "boiler_log",
        "blog-2",
        **{**log, "logged_on": "2026-06-11", "pressure_kpa": 1200, "water_level_bp": 2000},
    )
    seeded.make(
        "boiler_log",
        "blog-old",
        **{**log, "logged_on": "2026-01-01", "pressure_kpa": 100},
    )
    flags = boiler_report(seeded, date(2026, 6, 15), 30)
    assert [row["code"] for row in flags] == ["blog-2"]
    assert flags[0]["flags"] == ["pressure_high", "water_level_low"]


def test_plant_cli_reports(cli_admin: Cli) -> None:
    operations = cli_admin.group("operations")
    stock = operations.json("chemical-stock", "--on", "2026-06-15")
    assert stock["lot_count"] == 0
    downtime = operations.json("downtime-report", "2026-06")
    assert downtime["total_minutes"] == 0
    flags = operations.json("boiler-flags")
    assert flags["count"] == 0
