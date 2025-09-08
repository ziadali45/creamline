"""Workshop reliability analytics: exact cohort figures for June 2026."""

from __future__ import annotations

from conftest import ADMIN, SeedStore, refuses, seed_equipment
from test_operations import seed_maintenance
from test_operations_plant import seed_downtime
from test_workshop import seed_order
from test_workshop_depth import seed_inspection

from creamline.domain_workshop_analytics import maintenance_reliability_report

# code, equipment, priority, opened, due, completed, final status
ORDERS = [
    ("wo-1", "past-1", "high", "2026-06-02", "2026-06-06", "2026-06-05", "done"),
    ("wo-2", "past-1", "urgent", "2026-06-04", "2026-06-05", "2026-06-09", "done"),
    ("wo-3", "press-1", "normal", "2026-06-10", "2026-06-20", None, "open"),
    ("wo-4", "press-1", "low", "2026-06-25", None, None, "in_progress"),
    ("wo-5", "boiler-1", "normal", "2026-06-12", "2026-06-18", None, "cancelled"),
    ("wo-6", "past-1", "high", "2026-05-28", "2026-06-03", "2026-06-02", "done"),
]
# code, equipment, type, due, interval, cost, done_on, final status
TASKS = [
    ("mt-1", "past-1", "inspect", "2026-06-10", 30, 5000, "2026-06-09", "done"),
    ("mt-2", "past-1", "lubricate", "2026-06-15", 0, 3000, "2026-06-20", "done"),
    ("mt-3", "press-1", "repair", "2026-06-18", 14, 7000, None, "skipped"),
    ("mt-4", "press-1", "calibrate", "2026-06-22", 30, 0, None, "pending"),
    ("mt-5", "boiler-1", "replace", "2026-06-05", 60, 9000, "2026-06-05", "done"),
]
# code, equipment, inspected, result, defects, final status
INSPECTIONS = [
    ("insp-1", "past-1", "2026-06-03", "pass", 0, "verified"),
    ("insp-2", "past-1", "2026-06-17", "defects_found", 3, "verified"),
    ("insp-3", "press-1", "2026-06-20", "unsafe", 2, "verified"),
    ("insp-4", "press-1", "2026-06-24", "defects_found", 1, "verified"),
    ("insp-5", "boiler-1", "2026-06-08", "pass", 0, "recorded"),
    ("insp-6", "boiler-1", "2026-06-09", "pass", 0, "void"),
]
# code, equipment, started, clock, ended, clock, cause, lost ml, final status
DOWNTIME = [
    (
        "down-0",
        "past-1",
        "2026-05-20",
        "08:00",
        "2026-05-20",
        "10:00",
        "breakdown",
        100000,
        "closed",
    ),
    (
        "down-1",
        "past-1",
        "2026-06-10",
        "22:00",
        "2026-06-11",
        "01:30",
        "breakdown",
        250000,
        "closed",
    ),
    (
        "down-2",
        "past-1",
        "2026-06-25",
        "09:00",
        "2026-06-25",
        "11:00",
        "breakdown",
        50000,
        "closed",
    ),
    (
        "down-3",
        "press-1",
        "2026-06-15",
        "06:00",
        "2026-06-15",
        "07:30",
        "breakdown",
        30000,
        "closed",
    ),
    (
        "down-4",
        "press-1",
        "2026-06-16",
        "06:00",
        "2026-06-16",
        "07:00",
        "planned_maintenance",
        0,
        "closed",
    ),
    ("down-5", "boiler-1", "2026-06-28", "05:00", None, None, "breakdown", 0, "open"),
]


def _scenario(seeded: SeedStore) -> None:
    seed_equipment(seeded, "press-1", name="Press 9", kind="press", service_interval_days=30)
    seed_equipment(seeded, "boiler-1", name="Boiler 2", kind="boiler", service_interval_days=60)
    fields = ("equipment", "priority", "opened_on", "due_on")
    for code, *rest, completed, status in ORDERS:
        seed_order(seeded, code, title=f"Job {code}", **dict(zip(fields, rest, strict=True)))
        if status != "open":
            seeded.move("work_order", code, status)
        if completed:
            seeded.update("work_order", code, completed_on=completed)
    fields = ("equipment", "task_type", "due_on", "interval_days", "cost_cents", "done_on")
    for code, *rest, status in TASKS:
        seed_maintenance(seeded, code, **dict(zip(fields, rest, strict=True)))
        if status != "pending":
            seeded.move("maintenance_task", code, status)
    fields = ("equipment", "inspected_on", "result", "defect_count")
    for code, *rest, status in INSPECTIONS:
        notes = None if rest[2] == "pass" else f"findings on {code}"
        seed_inspection(
            seeded,
            code,
            next_due_on="2026-09-30",
            notes=notes,
            **dict(zip(fields, rest, strict=True)),
        )
        if status != "recorded":
            seeded.move("equipment_inspection", code, status, actor=ADMIN)
    fields = ("equipment", "started_on", "started_at", "ended_on", "ended_at", "cause")
    for code, *rest, lost, status in DOWNTIME:
        seed_downtime(seeded, code, production_lost_ml=lost, **dict(zip(fields, rest, strict=True)))
        if status == "closed":
            seeded.move("equipment_downtime", code, "closed")
    # Completion hooks stamp today; restore the June service picture.
    seeded.update("equipment", "past-1", last_serviced_on="2026-03-01")
    seeded.update("equipment", "press-1", last_serviced_on="2026-06-15")
    seeded.update("equipment", "boiler-1", last_serviced_on=None)
    seeded.move("equipment", "press-1", "maintenance")


def test_reliability_exact_figures(seeded: SeedStore) -> None:
    _scenario(seeded)
    report = maintenance_reliability_report(seeded, "2026-06")
    orders = report["work_orders"]  # type: ignore[assignment]
    assert orders["count"] == 5  # May wo-6 is outside the opened cohort
    assert orders["by_status"] == {"cancelled": 1, "done": 2, "in_progress": 1, "open": 1}
    assert (orders["completion_bp"], orders["cancelled_bp"]) == (4000, 2000)
    assert orders["cycle_days"] == {
        "count": 2,
        "total": 8,
        "mean": 4,
        "median": 4,
        "min": 3,
        "max": 5,
    }
    assert (orders["due_judged"], orders["on_time_bp"]) == (2, 5000)
    assert orders["late_days"]["total"] == 4  # type: ignore[index]
    assert orders["without_due_on"] == ["wo-4"]
    assert orders["open_age_buckets"] == {"0_7": 1, "8_30": 1, "31_90": 0, "91_plus": 0}
    assert orders["overdue_open"] == ["wo-3"]
    assert orders["repeat_equipment"] == ["past-1", "press-1"]
    assert orders["labour_hours"] is None and orders["failure_mode"] is None
    by_priority = {cell["priority"]: cell for cell in orders["by_priority"]}  # type: ignore[attr-defined]
    assert by_priority["high"]["completion_bp"] == 10000
    assert by_priority["normal"] == {
        "priority": "normal",
        "count": 2,
        "done": 0,
        "completion_bp": 0,
        "cycle_days": {
            "count": 0,
            "total": 0,
            "mean": None,
            "median": None,
            "min": None,
            "max": None,
        },
    }
    tasks = report["maintenance_tasks"]  # type: ignore[assignment]
    assert tasks["by_status"] == {"done": 3, "pending": 1, "skipped": 1}
    assert (tasks["done_bp_of_concluded"], tasks["on_time_bp"]) == (7500, 6667)
    assert tasks["late_days"]["total"] == 5  # type: ignore[index]
    assert tasks["cost_cents_done"] == 17000
    assert tasks["cost_by_type"] == {"inspect": 5000, "lubricate": 3000, "replace": 9000}
    assert tasks["cost_by_equipment"] == {"boiler-1": 9000, "past-1": 8000}
    assert (tasks["interval_done"], tasks["successor_scheduled_bp"]) == (2, 10000)
    assert tasks["successor_missing"] == []
    inspections = report["inspections"]  # type: ignore[assignment]
    assert (inspections["verified"], inspections["unverified"], inspections["void"]) == (4, 1, 1)
    assert inspections["by_result"] == {"defects_found": 2, "pass": 1, "unsafe": 1}
    assert inspections["pass_bp"] == 2500
    assert inspections["defects"]["total"] == 6  # type: ignore[index]
    assert inspections["defects_per_100_inspections"] == 150
    assert inspections["unsafe"] == ["insp-3"]
    assert inspections["repeat_faulty_equipment"] == ["press-1"]
    breakdowns = report["breakdowns"]  # type: ignore[assignment]
    assert breakdowns["closed_breakdowns"] == 3  # planned maintenance excluded
    assert breakdowns["repair_minutes"]["total"] == 420  # type: ignore[index]
    assert breakdowns["repair_minutes"]["median"] == 120  # type: ignore[index]
    assert breakdowns["production_lost_ml"] == 330000
    assert breakdowns["gap_days_since_previous"]["total"] == 36  # 21 + 15  # type: ignore[index]
    assert breakdowns["repeat_equipment"] == ["past-1"]
    assert breakdowns["open_downtime"] == ["down-5"]
    assert breakdowns["scheduled_hours_availability_bp"] is None
    service = report["service"]  # type: ignore[assignment]
    assert service["live_equipment"] == 3
    assert service["in_maintenance"] == ["press-1"]
    assert service["never_serviced"] == ["boiler-1"]
    assert service["days_since_service"]["total"] == 136  # 121 + 15  # type: ignore[index]
    assert service["service_overdue"] == ["past-1"]  # 2026-03-01 + 90d < 2026-06-30


def test_reliability_empty_period_and_bad_period(seeded: SeedStore) -> None:
    report = maintenance_reliability_report(seeded, "2026-06")
    assert report["work_orders"]["count"] == 0  # type: ignore[index]
    assert report["work_orders"]["completion_bp"] is None  # type: ignore[index]
    assert report["inspections"]["defects_per_100_inspections"] is None  # type: ignore[index]
    assert report["breakdowns"]["gap_days_since_previous"]["count"] == 0  # type: ignore[index]
    assert "labour hours" in report["basis"]["gaps_none"]  # type: ignore[index]
    with refuses("invalid_period"):
        maintenance_reliability_report(seeded, "2026-13")
