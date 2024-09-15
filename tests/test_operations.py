"""Operations area: CIP compliance, maintenance recurrence, shifts, utilities."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import MAKER, QA, Cli, SeedStore, refuses, seeder

from creamline.domain_operations import cip_failures, operations_summary

COMPLIANT = {
    "caustic_bp": 200,
    "temperature_mdeg": 75_000,
    "duration_minutes": 30,
    "rinse_ph_centi": 700,
}


seed_equipment = seeder(
    "equipment",
    {
        "name": "Pasteuriser 1",
        "kind": "pasteuriser",
        "location": "make room",
        "service_interval_days": 90,
    },
    code="past-1",
)


seed_cycle = seeder(
    "cip_cycle", {"equipment": "past-1", "cycle_on": "2026-06-01", **COMPLIANT}, code="cip-1"
)


seed_maintenance = seeder(
    "maintenance_task",
    {
        "equipment": "past-1",
        "task_type": "inspect",
        "due_on": "2026-06-10",
        "interval_days": 30,
    },
)


seed_utility = seeder(
    "utility_reading",
    {
        "utility": "electricity_kwh",
        "reading_on": "2026-06-01",
        "quantity": 1200,
        "cost_cents": 18_000,
    },
)


def test_compliant_cip_verifies_with_second_actor(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seed_cycle(seeded)
    assert cip_failures(seeded.get("cip_cycle", "cip-1")) == []
    # Segregation: the creator may not verify their own cycle.
    with refuses("segregation_of_duties"):
        seeded.move("cip_cycle", "cip-1", "verified", actor=MAKER)
    verified = seeded.move("cip_cycle", "cip-1", "verified", actor=QA)
    assert verified["status"] == "verified"


@pytest.mark.parametrize(
    ("field", "value", "fragment"),
    [
        ("caustic_bp", 100, "caustic"),
        ("caustic_bp", 300, "caustic"),
        ("temperature_mdeg", 65_000, "temperature"),
        ("duration_minutes", 10, "duration"),
        ("rinse_ph_centi", 900, "rinse pH"),
        ("rinse_ph_centi", None, "rinse pH"),
    ],
)
def test_cip_band_failures_are_named_and_block_verification(
    seeded: SeedStore, field: str, value: object, fragment: str
) -> None:
    seed_equipment(seeded)
    seed_cycle(seeded, **{field: value})
    failures = cip_failures(seeded.get("cip_cycle", "cip-1"))
    assert len(failures) == 1 and fragment in failures[0]
    with refuses("cip_noncompliant") as caught:
        seeded.move("cip_cycle", "cip-1", "verified", actor=QA)
    assert fragment in str(caught.value)
    assert seeded.get("cip_cycle", "cip-1")["status"] == "recorded"


def test_maintenance_recurrence_stamps_equipment(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seed_maintenance(seeded, "cal-1", task_type="calibrate", cost_cents=12_500)
    seeded.move("maintenance_task", "cal-1", "done")
    done = seeded.get("maintenance_task", "cal-1")
    assert done["done_on"] == date.today().isoformat()
    assert seeded.get("equipment", "past-1")["last_serviced_on"] == date.today().isoformat()
    pending = seeded.all_records("maintenance_task", filters={"status": "pending"})
    assert [row["code"] for row in pending] == ["past-1-calibrate-2"]
    assert pending[0]["due_on"] == "2026-07-10"  # cadence from due date


def test_retired_equipment_gets_no_recurrence(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seed_maintenance(seeded, "fix-1", task_type="repair")
    seeded.move("equipment", "past-1", "retired")
    seeded.move("maintenance_task", "fix-1", "done")
    assert seeded.all_records("maintenance_task", filters={"status": "pending"}) == []
    assert seeded.get("equipment", "past-1")["last_serviced_on"] is None


def test_shift_overlap_and_window_rules(seeded: SeedStore) -> None:
    shift = {"staff_name": "mia", "role": "maker", "shift_on": "2026-06-02"}
    seeded.make("shift", "s-1", starts_at="05:00", ends_at="13:00", **shift)
    seeded.make("shift", "s-2", starts_at="13:00", ends_at="17:00", **shift)  # adjacent
    with refuses("shift_overlap"):
        seeded.make("shift", "s-3", starts_at="12:00", ends_at="14:00", **shift)
    with refuses("shift_window"):
        seeded.make("shift", "s-4", starts_at="22:00", ends_at="06:00", **shift)
    with refuses("invalid_time"):
        seeded.make("shift", "s-5", starts_at="5am", ends_at="13:00", **shift)
    # Another person, same window: fine. Cancelled shifts free the slot.
    seeded.make(
        "shift",
        "s-6",
        staff_name="quinn",
        role="qa",
        shift_on="2026-06-02",
        starts_at="05:00",
        ends_at="13:00",
    )
    seeded.move("shift", "s-1", "cancelled")
    seeded.make("shift", "s-7", starts_at="06:00", ends_at="12:00", **shift)


def test_operations_summary_aggregates(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seed_cycle(seeded)
    seed_cycle(seeded, "cip-2", caustic_bp=100)
    seed_maintenance(seeded, "insp-1", due_on="2026-06-01", interval_days=0)
    seed_utility(seeded, "elec-1")
    seed_utility(seeded, "water-1", utility="water_litres", quantity=50_000, cost_cents=4_500)
    summary = operations_summary(seeded, date(2026, 6, 2))
    assert summary["cip_cycles"] == 2
    assert summary["cip_compliant_bp"] == 5000
    assert summary["maintenance_due_count"] == 1
    assert summary["utility_cost_cents"] == 22_500
    utilities = summary["utilities"]
    assert isinstance(utilities, dict)
    assert utilities["electricity_kwh"] == {"quantity": 1200, "cost_cents": 18_000}


def test_operations_cli(cli_admin: Cli) -> None:
    cli_admin.add("operations", "equipment", "past-1", name="Pasteuriser 1", kind="pasteuriser")
    cli_admin.add(
        "operations",
        "cip-cycle",
        "cip-1",
        equipment="past-1",
        cycle_on="2026-06-01",
        caustic_bp=100,
        temperature_mdeg=75_000,
        duration_minutes=30,
        rinse_ph_centi=700,
    )
    check = cli_admin.json("operations", "cip-check", "cip-1")
    assert check["compliant"] is False
    assert "caustic" in check["failures"][0]
    cli_admin.add(
        "operations",
        "utility-reading",
        "elec-1",
        utility="electricity_kwh",
        reading_on="2026-06-01",
        quantity=100,
        cost_cents=1500,
    )
    cli_admin.add(
        "operations",
        "utility-reading",
        "elec-2",
        utility="electricity_kwh",
        reading_on="2026-07-01",
        quantity=200,
        cost_cents=3000,
    )
    june = cli_admin.json(
        "operations", "utility-costs", "--from", "2026-06-01", "--to", "2026-06-30"
    )
    assert june["total_cost_cents"] == 1500
    due = cli_admin.json("operations", "maintenance-due", "--on", "2026-06-02")
    assert due["count"] == 0
    summary = cli_admin.json("operations", "summary")
    assert summary["equipment_by_status"]["active"] == 1
    missing = cli_admin.run("operations", "cip-check", "ghost")
    assert missing.code == 1


seed_shift = seeder(
    "shift",
    {
        "staff_name": "Mia Maker",
        "role": "maker",
        "shift_on": "2026-06-08",
        "starts_at": "06:00",
        "ends_at": "14:00",
    },
)


def test_labour_cost_prices_named_staff_only(seeded: SeedStore) -> None:
    seeded.make(
        "staff_member",
        "mia",
        name="Mia Maker",
        role="maker",
        started_on="2025-03-01",
        hourly_rate_cents=1800,
    )
    seed_shift(
        seeded,
        "shift-1",
        staff_name="Mia Maker",
        shift_on="2026-06-08",
        starts_at="06:00",
        ends_at="14:00",
    )
    seed_shift(
        seeded,
        "shift-2",
        staff_name="Mia Maker",
        shift_on="2026-06-09",
        starts_at="06:00",
        ends_at="10:30",
    )
    seed_shift(
        seeded,
        "shift-3",
        staff_name="Agency Temp",
        shift_on="2026-06-09",
        starts_at="06:00",
        ends_at="14:00",
    )
    seed_shift(
        seeded,
        "shift-4",
        staff_name="Mia Maker",
        shift_on="2026-07-01",
        starts_at="06:00",
        ends_at="14:00",
    )
    for code in ("shift-1", "shift-2", "shift-3", "shift-4"):
        seeded.move("shift", code, "worked")
    from creamline.domain_operations import labour_cost

    result = labour_cost(seeded, "2026-06")
    people = {row["staff_name"]: row for row in result["people"]}  # type: ignore[union-attr]
    assert people["Mia Maker"]["minutes"] == 480 + 270
    assert people["Mia Maker"]["cost_cents"] == 750 * 1800 // 60
    assert people["Agency Temp"]["cost_cents"] is None
    assert result["unpriced_names"] == ["Agency Temp"]
    assert result["total_cost_cents"] == 22500
    with refuses("invalid_period"):
        labour_cost(seeded, "June 2026")


seed_calibration = seeder(
    "calibration_record",
    {
        "equipment": "past-1",
        "calibrated_on": "2026-01-15",
        "due_on": "2026-07-15",
        "result": "pass",
        "certificate_reference": "CAL-100",
    },
)


def test_calibration_status_latest_wins(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seeded.make("equipment", "scale-1", name="Scale 1", kind="other")
    seeded.make("equipment", "ph-1", name="pH meter", kind="other")
    with refuses("calibration_window"):
        seed_calibration(seeded, "cal-bad", due_on="2026-01-15")
    seed_calibration(seeded, "cal-1")
    seed_calibration(
        seeded,
        "cal-2",
        equipment="scale-1",
        calibrated_on="2025-06-01",
        due_on="2025-12-01",
    )
    seed_calibration(
        seeded,
        "cal-3",
        equipment="ph-1",
        calibrated_on="2026-06-01",
        due_on="2026-12-01",
        result="fail",
    )
    from creamline.domain_operations import calibration_status

    status = calibration_status(seeded, date(2026, 6, 20))
    assert [row["equipment"] for row in status["overdue"]] == ["scale-1"]  # type: ignore[union-attr]
    assert [row["equipment"] for row in status["failed"]] == ["ph-1"]  # type: ignore[union-attr]
    assert status["uncalibrated_equipment"] == []
    assert status["calibrated_count"] == 1
    # A newer pass supersedes the failure.
    seed_calibration(
        seeded,
        "cal-4",
        equipment="ph-1",
        calibrated_on="2026-06-10",
        due_on="2026-12-10",
        result="adjusted",
    )
    status = calibration_status(seeded, date(2026, 6, 20))
    assert status["failed"] == []
    assert status["calibrated_count"] == 2
