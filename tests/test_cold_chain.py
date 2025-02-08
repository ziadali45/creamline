"""Cold-chain depth: loggers, readings, assessments, checks, handovers."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, refuses, seed_customer, seeder
from test_distribution import seed_run, seed_store_room, seed_vehicle
from test_packaging import seed_lot

from creamline.domain_cold_chain_reports import (
    assessment_register,
    calibration_due,
    handover_report,
    logger_health,
    reading_compliance,
    vehicle_check_report,
)

seed_logger = seeder(
    "temperature_logger",
    {
        "serial": "LOG-001",
        "cold_store": "cold-1",
        "calibrated_on": "2026-01-15",
        "calibration_due_on": "2026-07-15",
        "offset_mdeg": -300,
        "interval_minutes": 15,
    },
    code="logger-1",
)
seed_reading = seeder(
    "logger_reading",
    {
        "logger": "logger-1",
        "recorded_on": "2026-06-02",
        "recorded_at": "08:00",
        "temperature_mdeg": 4600,
        "corrected_mdeg": 4300,
    },
    code="read-1",
)
seed_excursion = seeder(
    "temperature_excursion",
    {
        "cold_store": "cold-1",
        "started_on": "2026-06-02",
        "started_at": "09:00",
        "ended_on": "2026-06-02",
        "ended_at": "15:00",
        "peak_mdeg": 11200,
        "units_affected": 120,
    },
    code="exc-1",
)
seed_assessment = seeder(
    "excursion_assessment",
    {
        "excursion": "exc-1",
        "assessed_on": "2026-06-03",
        "mean_kinetic_mdeg": 6800,
        "minutes_above_limit": 300,
        "product_at_risk_grams": 480_000,
        "product_disposition": "shorten_shelf_life",
        "rationale": "MKT stayed under 7C; shelf life halved",
    },
    code="assess-1",
)
seed_vehicle_check = seeder(
    "vehicle_temperature_check",
    {
        "vehicle": "van-1",
        "checked_on": "2026-06-10",
        "checked_at": "06:30",
        "setpoint_mdeg": 4000,
        "actual_mdeg": 5200,
        "within_band": 1,
        "checker": "mia",
    },
    code="vcheck-1",
)
seed_handover = seeder(
    "cold_chain_handover",
    {
        "shipment": "ship-1",
        "handed_over_on": "2026-06-10",
        "from_party": "Creamline dispatch",
        "to_party": "Northgate Logistics",
        "temperature_mdeg": 5100,
        "seal_number": "SEAL-88",
    },
    code="hand-1",
)


def test_logger_calibration_window(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    with refuses("logger_calibration_due_not_after"):
        seed_logger(seeded, "logger-bad", calibration_due_on="2026-01-15")
    seed_logger(seeded)
    health = logger_health(seeded, date(2026, 6, 20))
    assert health["live_loggers"] == 1
    assert health["due_within_30_days"] == ["logger-1"]
    assert health["calibration_overdue"] == []
    assert health["silent_loggers"] == ["logger-1"]
    due = calibration_due(seeded, date(2026, 6, 20), 30)
    assert due[0]["code"] == "logger-1"
    assert due[0]["days_to_due"] == 25
    overdue = logger_health(seeded, date(2026, 7, 20))
    assert overdue["calibration_overdue"] == ["logger-1"]


def test_reading_correction_matches_offset(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_logger(seeded)
    with refuses("cold_chain_time_shape"):
        seed_reading(seeded, "read-time", recorded_at="8am")
    with refuses("reading_correction_mismatch"):
        seed_reading(seeded, "read-lie", corrected_mdeg=4600)
    seed_reading(seeded)
    seed_reading(
        seeded,
        "read-warm",
        recorded_at="09:00",
        temperature_mdeg=8600,
        corrected_mdeg=8300,
    )
    seed_reading(
        seeded, "read-2", recorded_on="2026-06-03", temperature_mdeg=4400, corrected_mdeg=4100
    )
    report = reading_compliance(seeded, "2026-06")
    assert report["readings"] == 3
    assert report["warm_readings"] == 1
    assert report["compliance_bp"] == 6667
    cell = report["by_store"]["cold-1"]
    assert cell["peak_corrected_mdeg"] == 8300
    assert report["warm"][0]["code"] == "read-warm"
    health = logger_health(seeded, date(2026, 6, 20))
    assert health["warm_readings"] == 1
    assert health["silent_loggers"] == []
    assert health["loggers"][0]["latest_reading"]["code"] == "read-2"


def test_reading_past_calibration_and_retired(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_logger(seeded)
    with refuses("reading_past_calibration_due"):
        seed_reading(seeded, "read-late", recorded_on="2026-07-16")
    seeded.transition("temperature_logger", "logger-1", "retired", QA)
    with refuses("reading_from_retired_logger"):
        seed_reading(seeded, "read-dead")
    health = logger_health(seeded, date(2026, 6, 20))
    assert health["live_loggers"] == 0


def test_assessment_release_needs_rationale(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_excursion(seeded)
    with refuses("assessment_before_excursion"):
        seed_assessment(seeded, "assess-early", assessed_on="2026-06-01")
    with refuses("assessment_mkt_above_peak"):
        seed_assessment(seeded, "assess-hot", mean_kinetic_mdeg=12000)
    with refuses("assessment_release_rationale_missing"):
        seed_assessment(seeded, "assess-release", product_disposition="release", rationale="")
    seed_assessment(seeded)
    with refuses("assessment_already_open"):
        seed_assessment(seeded, "assess-again")
    with refuses("segregation_of_duties"):
        seeded.transition("excursion_assessment", "assess-1", "approved", MAKER)
    seeded.transition("excursion_assessment", "assess-1", "approved", ADMIN)
    register = assessment_register(seeded, date(2026, 6, 10))
    assert register["by_disposition"] == {"shorten_shelf_life": 1}
    assert register["product_at_risk_grams"] == 480_000
    assert register["destroy_grams"] == 0
    assert register["awaiting_approval"] == 0
    assert register["open_excursions_without_assessment"] == []
    assert register["assessments"][0]["peak_mdeg"] == 11200


def test_unassessed_open_excursion_surfaces(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_excursion(seeded)
    register = assessment_register(seeded, date(2026, 6, 10))
    assert register["open_excursions_without_assessment"] == ["exc-1"]


def test_vehicle_check_band_arithmetic(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    with refuses("vehicle_check_band_mismatch"):
        seed_vehicle_check(seeded, "vcheck-lie", actual_mdeg=7500, within_band=1)
    with refuses("vehicle_check_band_mismatch"):
        seed_vehicle_check(seeded, "vcheck-shy", actual_mdeg=5200, within_band=0)
    seed_vehicle_check(seeded)
    seed_vehicle_check(seeded, "vcheck-warm", checked_at="07:15", actual_mdeg=7500, within_band=0)
    seed_vehicle_check(seeded, "vcheck-2", checked_on="2026-06-11", actual_mdeg=4300, within_band=1)
    seeded.transition("vehicle_temperature_check", "vcheck-1", "verified", QA)
    report = vehicle_check_report(seeded, "2026-06")
    assert report["checks"] == 3
    assert report["within_band"] == 2
    assert report["within_band_bp"] == 6667
    assert report["by_vehicle"]["van-1"]["registration"] == "ABC-123"
    assert report["by_vehicle"]["van-1"]["latest"] == "within"
    assert report["vehicles_latest_outside"] == []


def _shipment(seeded: SeedStore) -> None:
    seed_vehicle(seeded)
    seed_run(seeded)
    seed_lot(seeded, units=30)
    seed_customer(seeded)
    seeded.make(
        "shipment",
        "ship-1",
        delivery_run="run-1",
        customer="deli",
        finished_lot="lot-1",
        units=12,
    )


def test_handover_warm_cannot_confirm(seeded: SeedStore) -> None:
    _shipment(seeded)
    with refuses("handover_same_party"):
        seed_handover(seeded, "hand-self", to_party="creamline dispatch")
    seed_handover(seeded)
    confirmed = seeded.transition("cold_chain_handover", "hand-1", "confirmed", QA)
    assert confirmed["status"] == "confirmed"
    seed_handover(
        seeded,
        "hand-warm",
        temperature_mdeg=9400,
        seal_number="",
        to_party="City Cold Logistics",
    )
    with refuses("handover_too_warm_to_confirm"):
        seeded.transition("cold_chain_handover", "hand-warm", "confirmed", QA)
    with refuses("handover_dispute_note_missing"):
        seeded.transition("cold_chain_handover", "hand-warm", "disputed", MAKER)
    seeded.update(
        "cold_chain_handover",
        "hand-warm",
        {"dispute_note": "arrived at 9.4C; product quarantined pending assessment"},
        MAKER,
    )
    seeded.transition("cold_chain_handover", "hand-warm", "disputed", MAKER)
    report = handover_report(seeded, "2026-06")
    assert report["handovers"] == 2
    assert report["warm_handovers"] == 1
    assert report["warmest_mdeg"] == 9400
    assert report["disputed"] == 1
    assert report["unsealed"] == 1
    assert report["warm_shipments"] == ["ship-1"]
    assert report["by_party"]["Creamline dispatch"] == {"handovers": 2, "warm": 1}
    resolved = seeded.transition("cold_chain_handover", "hand-warm", "resolved", QA)
    assert resolved["status"] == "resolved"


def test_cold_chain_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    cli.add("distribution", "cold-store", "cold-1", name="Cold Store 1", capacity_pallets=40)
    cli.add(
        "distribution",
        "temperature-logger",
        "logger-1",
        serial="LOG-001",
        cold_store="cold-1",
        calibrated_on="2026-01-15",
        calibration_due_on="2027-06-15",
        offset_mdeg=-300,
        interval_minutes=15,
    )
    cli.add(
        "distribution",
        "logger-reading",
        "read-1",
        logger="logger-1",
        recorded_on="2026-06-02",
        recorded_at="08:00",
        temperature_mdeg=4600,
        corrected_mdeg=4300,
    )
    health = cli.json("distribution", "logger-health")
    assert health["live_loggers"] == 1
    assert health["silent_loggers"] == []
    compliance = cli.json("distribution", "reading-compliance", "2026-06")
    assert compliance["compliance_bp"] == 10000
    register = cli.json("distribution", "assessment-register")
    assert register["assessments"] == []
    checks = cli.json("distribution", "vehicle-checks", "2026-06")
    assert checks["checks"] == 0
    handovers = cli.json("distribution", "handovers", "2026-06")
    assert handovers["handovers"] == 0
    due = cli.json("distribution", "calibration-due")
    assert due["count"] == 0
