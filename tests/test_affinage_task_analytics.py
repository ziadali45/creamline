"""Affinage task analytics: completion, lateness, recurrence exact."""

from __future__ import annotations

from conftest import Cli, SeedStore, make, refuses, seeder
from test_aging import seed_wheel

from creamline.domain_affinage_task_analytics import affinage_task_analytics_report

seed_task = seeder(
    "affinage_task",
    {"wheel": "w1", "task_type": "turn", "due_on": "2026-09-01", "interval_days": 0},
)
# code, style, room, final status
_WHEELS = [
    ("w1", "cheddar", "cave-big", "aging"),
    ("w2", "brie", "cave-big", "aging"),
    ("w3", "cheddar", "cave-2", "sold"),
    ("w4", "brie", "cave-2", "ready"),
    ("w5", "cheddar", "cave-big", "aging"),
]  # fmt: skip
# code, wheel, type, due, interval, done_on, final status
_TASKS = [
    ("a01", "w1", "turn", "2026-08-25", 7, "2026-08-25", "done"),
    ("a02", "w2", "turn", "2026-08-29", 7, "2026-08-30", "done"),
    ("a03", "w4", "inspect", "2026-08-20", 14, "2026-08-20", "done"),
    ("a04", "w1", "inspect", "2026-08-31", 35, "2026-08-31", "done"),
    ("t01", "w1", "turn", "2026-09-01", 7, "2026-09-01", "done"),
    ("t02", "w1", "turn", "2026-09-08", 7, "2026-09-10", "done"),
    ("t03", "w1", "wash", "2026-09-03", 14, "2026-09-02", "done"),
    ("t04", "w1", "wash", "2026-09-17", 14, None, "pending"),
    ("t05", "w2", "turn", "2026-09-05", 7, "2026-09-09", "done"),
    ("t06", "w2", "turn", "2026-09-12", 0, "2026-09-12", "skipped"),
    ("t07", "w2", "brush", "2026-09-20", 0, "2026-09-21", "done"),
    ("t08", "w3", "oil", "2026-09-10", 30, "2026-09-10", "done"),
    ("t09", "w4", "inspect", "2026-09-15", 0, "2026-09-16", "pending"),
    ("t10", "w4", "turn", "2026-09-02", 7, None, "pending"),
    ("t11", "w2", "wash", "2026-09-25", 7, "2026-09-25", "done"),
    ("t12", "w1", "inspect", "2026-09-28", 0, "2026-09-30", "done"),
    ("t14", "w4", "turn", "2026-09-23", 7, None, "pending"),
    ("t13", "w2", "wash", "2026-10-02", 7, None, "pending"),
]  # fmt: skip


def _task_scenario(seeded: SeedStore) -> dict[str, object]:
    make(seeded, "aging_room", "cave-big", name="Cave Big", capacity_wheels=50,
         temperature_mdeg=12000, humidity_bp=9000)  # fmt: skip
    make(seeded, "aging_room", "cave-2", name="Cave Two", capacity_wheels=50,
         temperature_mdeg=11000, humidity_bp=8800)  # fmt: skip
    for code, style, room, status in _WHEELS:
        seed_wheel(seeded, code, room=room, style=style, made_on="2026-06-03")
        if status in ("ready", "sold"):
            seeded.move("cheese_wheel", code, "ready")
        if status == "sold":
            seeded.move("cheese_wheel", code, "sold")
    for code, wheel, task_type, due, interval, done_on, status in _TASKS:
        # Done tasks seed interval 0 so completion schedules no
        # successor; the stated interval is patched in afterwards.
        seed_task(seeded, code, wheel=wheel, task_type=task_type, due_on=due,
                  interval_days=0 if status == "done" else interval, done_on=done_on)  # fmt: skip
        if status != "pending":
            seeded.move("affinage_task", code, status)
        if status == "done" and interval:
            seeded.update("affinage_task", code, interval_days=interval)
    return affinage_task_analytics_report(seeded, "2026-09")


def test_completion_and_lateness_exact(seeded: SeedStore) -> None:
    report = _task_scenario(seeded)
    assert report["period"] == "2026-09"
    assert (report["due"], report["completion_bp"], report["skipped_bp"]) == (13, 6154, 769)
    assert report["by_status"] == {"done": 8, "pending": 4, "skipped": 1}
    assert report["lateness_days"] == {"count": 8, "total": 8, "mean": 1,
                                       "median": 0, "min": -1, "max": 4}  # fmt: skip
    assert (report["on_time_bp"], report["early"]) == (5000, 1)
    assert [(row["code"], row["days_late"]) for row in report["late_tasks"]] == [
        ("t05", 4), ("t02", 2), ("t12", 2), ("t07", 1)]  # fmt: skip
    assert report["done_without_done_on"] == []
    assert report["pending_with_done_on"] == ["t09"]
    assert report["skipped_with_done_on"] == ["t06"]


def test_type_and_wheel_cells_exact(seeded: SeedStore) -> None:
    report = _task_scenario(seeded)
    types = report["task_types"]
    assert types["types_not_seen"] == []
    assert types["busiest_type"] == {"name": "turn", "due": 6, "share_bp": 4615}
    turn = types["cells"]["turn"]
    assert (turn["due"], turn["done"], turn["skipped"], turn["pending"]) == (6, 3, 1, 2)
    assert (turn["completion_bp"], turn["mean_lateness_days"]) == (5000, 2)
    assert (turn["mean_interval_days"], turn["wheels"]) == (5, 3)
    wash = types["cells"]["wash"]
    assert (wash["completion_bp"], wash["mean_lateness_days"],
            wash["mean_interval_days"]) == (6667, -1, 11)  # fmt: skip
    wheels = report["wheels"]
    assert (wheels["wheels_with_tasks"], wheels["repeat_wheels"]) == (4, ["w1", "w2", "w4"])
    assert wheels["busiest_wheel"] == {"name": "w1", "due": 5, "share_bp": 3846}
    assert wheels["cells"]["w4"]["completion_bp"] == 0
    assert wheels["cells"]["w3"]["wheel_status"] == "sold"
    assert wheels["by_style"]["cheddar"] == {"due": 6, "done": 5,
                                             "completion_bp": 8333, "wheels": 2}  # fmt: skip
    assert wheels["by_room"]["cave-2"]["completion_bp"] == 2500
    assert wheels["terminal_wheel_tasks"] == ["t08"]
    assert wheels["live_wheels_without_due_task"] == ["w5"]
    assert wheels["unknown_wheel_tasks"] == []


def test_recurrence_drift_and_open_exact(seeded: SeedStore) -> None:
    report = _task_scenario(seeded)
    recurrence = report["recurrence"]
    assert recurrence["interval_days"] == {"count": 13, "total": 100, "mean": 7,
                                           "median": 7, "min": 0, "max": 30}  # fmt: skip
    assert (recurrence["one_off_tasks"], recurrence["recurring_done"]) == (4, 6)
    assert recurrence["successor_cover_bp"] == 6667
    assert recurrence["missing_successors"] == ["t02", "t08"]
    assert recurrence["drift_days"] == {"count": 9, "total": 19, "mean": 2,
                                        "median": 0, "min": -7, "max": 14}  # fmt: skip
    assert (recurrence["drift_exact"], recurrence["drift_over"],
            recurrence["drift_under"]) == (6, 2, 1)  # fmt: skip
    assert recurrence["worst_drift"] == {"pair": "w4|turn", "drift_days": 14}
    open_at_end = report["open_at_end"]
    assert open_at_end["open"] == 4
    assert open_at_end["age_days"] == {"count": 4, "total": 63, "mean": 15,
                                       "median": 14, "min": 7, "max": 28}  # fmt: skip
    assert [(row["code"], row["age_days"]) for row in open_at_end["stale_over_14_days"]] == [
        ("t10", 28), ("t09", 15)]  # fmt: skip
    assert open_at_end["open_by_type"] == {"inspect": 1, "turn": 2, "wash": 1}
    assert open_at_end["wheels_affected"] == 2


def test_cadence_previous_and_gaps_exact(seeded: SeedStore) -> None:
    report = _task_scenario(seeded)
    cadence = report["cadence"]
    assert cadence["due_weekdays"] == {"monday": 1, "tuesday": 3, "wednesday": 2,
                                        "thursday": 3, "friday": 1, "saturday": 2,
                                        "sunday": 1}  # fmt: skip
    assert cadence["distinct_due_days"] == 13
    assert cadence["due_day_gap_days"] == {"count": 12, "total": 15, "mean": 1,
                                           "median": 1, "min": 0, "max": 2}  # fmt: skip
    assert cadence["busiest_due_day"] == {"day": "2026-09-01", "due": 1}
    assert report["previous"] == {"due": 4, "done": 4, "completion_bp": 10000,
                                  "completion_delta_bp": -3846}  # fmt: skip
    assert report["gaps"] == {"performer": None, "duration_minutes": None,
                              "outcome": None, "notes": None}  # fmt: skip
    assert "successor" in report["basis"]["recurrence"]


def test_empty_period_and_invalid_period(seeded: SeedStore) -> None:
    report = affinage_task_analytics_report(seeded, "2026-09")
    assert (report["due"], report["completion_bp"], report["on_time_bp"]) == (0, None, None)
    assert report["task_types"]["types_not_seen"] == [
        "turn", "wash", "brush", "oil", "inspect"]  # fmt: skip
    assert report["recurrence"]["successor_cover_bp"] is None
    assert report["recurrence"]["worst_drift"] is None
    assert report["cadence"]["busiest_due_day"] is None
    assert report["previous"]["completion_delta_bp"] is None
    with refuses("invalid_period"):
        affinage_task_analytics_report(seeded, "2026-13")


def test_affinage_task_analytics_cli(cli_admin: Cli) -> None:
    aging = cli_admin.group("aging")
    report = aging.json("affinage-task-analytics", "2026-09")
    assert report["due"] == 0
    assert report["gaps"]["performer"] is None
