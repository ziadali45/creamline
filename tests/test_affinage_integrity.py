"""Affinage integrity: wheels, plans, cadence, and defects."""

from __future__ import annotations

from conftest import ADMIN, QA, SeedStore, section
from test_aging import seed_wheel

from creamline.domain_affinage_integrity import affinage_integrity_report


def _cell(parent: dict[str, object], name: str) -> dict[str, object]:
    found = parent[name]
    assert isinstance(found, dict)
    return found


def _dist(value: object) -> tuple[object, ...]:
    assert isinstance(value, dict)
    return tuple(value[key] for key in ("count", "total", "mean", "median", "min", "max"))


def _affinage_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    rooms = (
        ("cave-1", "Cave One", 4, 12000, 9000, "active"),
        ("cave-2", "Cave Two", 3, 11000, 8800, "active"),
        ("cave-old", "Old Cave", 2, 10000, 8500, "maintenance"),
    )
    for code, name, capacity, temperature, humidity, status in rooms:
        make("aging_room", code, name=name, capacity_wheels=capacity,
             temperature_mdeg=temperature, humidity_bp=humidity)  # fmt: skip
        if status != "active":
            move("aging_room", code, status, actor=ADMIN)
    plans = (
        ("plan-cheddar", "cheddar", 90, 7, 14, 12000, 9000, "active"),
        ("plan-brie", "brie", 45, 5, 0, 11000, 8800, "active"),
        ("plan-gouda", "gouda", 60, 7, 7, 12000, 9000, "retired"),
    )
    for code, style, target, turn, wash, temperature, humidity, status in plans:
        make("affinage_plan", code, style=style, target_age_days=target,
             turn_interval_days=turn, wash_interval_days=wash,
             target_temp_mdeg=temperature, target_humidity_bp=humidity)  # fmt: skip
        if status == "retired":
            move("affinage_plan", code, "retired", actor=ADMIN)
    wheels = (
        ("w1", "cheddar", "cave-1", "2026-04-01", 10000, 60, "aging"),
        ("w2", "cheddar", "cave-1", "2026-05-01", 8000, 60, "ready"),
        ("w3", "brie", "cave-2", "2026-05-16", 2000, 30, "ready"),
        ("w4", "brie", "cave-2", "2026-06-10", 2500, 30, "aging"),
        ("w5", "gouda", "cave-1", "2026-03-01", 12000, 90, "aging"),
        ("w6", "cheddar", "cave-2", "2026-02-01", 9000, 60, "sold"),
    )
    for code, style, room, made_on, weight, min_age, status in wheels:
        seed_wheel(seeded, code, room=room, style=style, made_on=made_on,
                   weight_grams=weight, min_age_days=min_age)  # fmt: skip
        if status in ("ready", "sold"):
            move("cheese_wheel", code, "ready")
        if status == "sold":
            move("cheese_wheel", code, "sold")
    tasks = (
        ("t0", "w1", "turn", "2026-05-25", 7, "2026-05-25", "done"),
        ("t1", "w1", "turn", "2026-06-01", 7, "2026-06-01", "done"),
        ("t2", "w1", "turn", "2026-06-08", 7, "2026-06-10", "done"),
        ("t3", "w1", "wash", "2026-06-05", 14, "2026-06-04", "done"),
        ("t4", "w2", "turn", "2026-06-03", 7, None, "pending"),
        ("t5", "w3", "turn", "2026-06-06", 5, "2026-06-09", "done"),
        ("t6", "w3", "wash", "2026-06-12", 0, None, "skipped"),
        ("t7", "w4", "brush", "2026-06-15", 0, "2026-06-15", "done"),
        ("t8", "w5", "inspect", "2026-06-20", 0, None, "pending"),
        ("t9", "w2", "wash", "2026-06-30", 14, None, "pending"),
    )
    for code, wheel, task_type, due_on, interval, done_on, status in tasks:
        make("affinage_task", code, wheel=wheel, task_type=task_type, due_on=due_on,
             interval_days=0 if status == "done" else interval, done_on=done_on)  # fmt: skip
        if status != "pending":
            move("affinage_task", code, status)
        if status == "done" and interval:
            seeded.update("affinage_task", code, interval_days=interval)
    treatments = (
        ("tr0", "w5", "wash", "2026-05-20", "recorded"),
        ("tr1", "w1", "wash", "2026-06-02", "recorded"),
        ("tr2", "w1", "oil", "2026-06-09", "recorded"),
        ("tr3", "w3", "cloth", "2026-06-07", "recorded"),
        ("tr4", "w4", "wax", "2026-06-12", "recorded"),
        ("tr5", "w2", "brine_wipe", "2026-06-18", "void"),
    )
    for code, wheel, treatment, treated_on, status in treatments:
        make("rind_treatment", code, wheel=wheel, treatment=treatment, treated_on=treated_on)
        if status == "void":
            move("rind_treatment", code, "void")
    defects = (
        ("d0", "w1", "soft_spot", "minor", "2026-05-20", "rested", "2026-05-25", "resolved"),
        ("d1", "w1", "cracks", "major", "2026-06-03", "filled", None, "treated"),
        ("d2", "w2", "mould_bloom", "critical", "2026-06-05", "isolated", None, "open"),
        ("d3", "w3", "slime", "minor", "2026-06-07", "wiped", "2026-06-10", "resolved"),
        ("d4", "w4", "mites", "major", "2026-06-09", None, None, "condemned"),
        ("d5", "w5", "discolouration", "minor", "2026-06-11", None, None, "open"),
    )
    for code, wheel, defect_type, severity, detected, action, resolved, status in defects:
        make("rind_defect", code, wheel=wheel, defect_type=defect_type, severity=severity,
             detected_on=detected, action_taken=action, resolved_on=resolved)  # fmt: skip
        if status in ("treated", "resolved"):
            move("rind_defect", code, "treated")
        if status == "resolved":
            move("rind_defect", code, "resolved")
        if status == "condemned":
            move("rind_defect", code, "condemned")
    weighings = (
        ("wg5", "w5", "2026-05-20", 11400, "Scale A", "recorded"),
        ("wg1", "w1", "2026-06-01", 9600, "Scale A", "recorded"),
        ("wg2", "w1", "2026-06-20", 9400, "Scale A", "recorded"),
        ("wg3", "w2", "2026-06-15", 7600, "Scale B", "recorded"),
        ("wg4", "w3", "2026-06-10", 1900, "Scale B", "recorded"),
        ("wg6", "w4", "2026-06-12", 2400, "Scale B", "void"),
    )
    for code, wheel, weighed_on, weight, scale, status in weighings:
        make("wheel_weighing", code, wheel=wheel, weighed_on=weighed_on,
             weight_grams=weight, scale=scale)  # fmt: skip
        if status == "void":
            move("wheel_weighing", code, "void")
    reservations = (
        ("res0", "w1", "Alice", "2026-05-10", "2026-05-20", 1500, "collected"),
        ("res1", "w1", "Alice", "2026-06-02", "2026-07-10", 5000, "held"),
        ("res2", "w2", "Bob", "2026-06-03", "2026-06-20", 3000, "held"),
        ("res3", "w3", "Carol", "2026-06-04", "2026-06-18", 2000, "collected"),
        ("res4", "w4", "Dan", "2026-06-05", "2026-06-25", 1000, "released"),
        ("res5", "w5", "Eve", "2026-06-06", "2026-06-15", 4000, "expired"),
    )
    for code, wheel, customer, reserved_on, collect_by, deposit, status in reservations:
        make("wheel_reservation", code, wheel=wheel, customer_name=customer,
             reserved_on=reserved_on, collect_by=collect_by, deposit_cents=deposit)  # fmt: skip
        if status != "held":
            move("wheel_reservation", code, status, actor=QA)
    movements = (
        ("mov0", "w4", "cave-2", "cave-1", "2026-05-28", "grading", "recorded"),
        ("mov1", "w4", "cave-1", "cave-2", "2026-06-08", "returned", "recorded"),
        ("mov2", "w2", "cave-1", "cave-2", "2026-06-09", "inspection", "recorded"),
        ("mov3", "w2", "cave-2", "cave-1", "2026-06-10", "returned", "recorded"),
        ("mov4", "w1", "cave-1", "cave-2", "2026-06-12", "grading", "void"),
    )
    for code, wheel, from_room, to_room, moved_on, reason, status in movements:
        make("wheel_movement", code, wheel=wheel, from_room=from_room, to_room=to_room,
             moved_on=moved_on, reason=reason)  # fmt: skip
        if status == "void":
            move("wheel_movement", code, "void")
    readings = (
        ("cr1", "cave-1", "2026-06-02", 12500, 9200, "manual", "recorded"),
        ("cr2", "cave-1", "2026-06-03", 13500, 8500, "logger", "recorded"),
        ("cr3", "cave-2", "2026-06-04", 10500, 9400, "manual", "recorded"),
        ("cr4", "cave-2", "2026-06-05", 11000, 8800, "alarm", "recorded"),
        ("cr5", "cave-1", "2026-06-06", 11000, 9600, "logger", "recorded"),
        ("cr6", "cave-2", "2026-06-07", 15000, 7000, "logger", "void"),
    )
    for code, room, recorded_on, temperature, humidity, source, status in readings:
        make("cave_reading", code, room=room, recorded_on=recorded_on,
             temperature_mdeg=temperature, humidity_bp=humidity, source=source)  # fmt: skip
        if status == "void":
            move("cave_reading", code, "void")
    excursions = (
        ("ex0", "cave-1", "2026-05-15", "2026-05-16", 13500, "power_cut", 3),
        ("ex1", "cave-1", "2026-06-03", "2026-06-04", 14000, "cooler_failure", 3),
        ("ex2", "cave-2", "2026-06-10", "2026-06-10", 12500, "door_left_open", 2),
    )
    for code, room, started_on, ended_on, peak, cause, affected in excursions:
        make("cave_excursion", code, room=room, started_on=started_on, ended_on=ended_on,
             peak_temp_mdeg=peak, cause=cause, wheels_affected=affected)  # fmt: skip


def test_affinage_wheel_plan_and_room_agreement(seeded: SeedStore) -> None:
    _affinage_scenario(seeded)
    report = affinage_integrity_report(seeded, "2026-06")
    wheels = section(report, "wheels")
    assert report["period"] == "2026-06"
    assert wheels["rooms"] == 3
    assert wheels["wheels"] == 6
    assert wheels["live_wheels"] == 5
    assert wheels["wheels_by_status"] == {"aging": 3, "ready": 2, "sold": 1}
    assert wheels["live_by_style"] == {"brie": 2, "cheddar": 2, "gouda": 1}
    assert _dist(wheels["age_days"]) == (5, 336, 67, 60, 20, 121)
    assert wheels["current_grams"] == 32800
    assert wheels["moulding_grams"] == 34500
    assert _dist(wheels["weight_loss_bp"]) == (5, 2100, 420, 500, 0, 600)
    assert wheels["ready_by_period_end"] == ["w1", "w2", "w3", "w5"]
    assert wheels["aging_past_ready"] == ["w1", "w5"]
    assert wheels["styles_without_plan"] == ["gouda"]
    assert wheels["active_plans"] == ["brie", "cheddar"]
    by_room = _cell(wheels, "by_room")
    cave_one = _cell(by_room, "cave-1")
    assert cave_one["held"] == 3
    assert cave_one["utilisation_bp"] == 7500
    assert cave_one["free_spaces"] == 1
    assert cave_one["current_grams"] == 28400
    assert cave_one["styles"] == ["cheddar", "gouda"]
    cave_two = _cell(by_room, "cave-2")
    assert cave_two["held"] == 2
    assert cave_two["utilisation_bp"] == 6667
    assert cave_two["current_grams"] == 4400
    assert _cell(by_room, "cave-old")["held"] == 0
    by_style = _cell(wheels, "by_style")
    cheddar = _cell(by_style, "cheddar")
    assert _dist(cheddar["age_days"]) == (2, 150, 75, 75, 60, 90)
    assert cheddar["current_grams"] == 17000
    assert _dist(cheddar["weight_loss_bp"]) == (2, 1100, 550, 550, 500, 600)
    assert cheddar["plan_target_age_days"] == 90
    assert cheddar["past_target"] == 1
    brie = _cell(by_style, "brie")
    assert _dist(brie["age_days"]) == (2, 65, 32, 32, 20, 45)
    assert brie["past_target"] == 1
    gouda = _cell(by_style, "gouda")
    assert gouda["plan_target_age_days"] is None
    assert gouda["past_target"] is None
    by_wheel = _cell(wheels, "by_wheel")
    first = _cell(by_wheel, "w1")
    assert first["age_days"] == 90
    assert first["ready_on"] == "2026-05-31"
    assert first["target_on"] == "2026-06-30"
    assert first["days_past_target"] == 0
    assert first["weight_loss_bp"] == 600
    assert _cell(by_wheel, "w4")["ready_by_period_end"] is False
    assert _cell(by_wheel, "w5")["target_on"] is None


def test_affinage_task_treatment_and_defect_agreement(seeded: SeedStore) -> None:
    _affinage_scenario(seeded)
    report = affinage_integrity_report(seeded, "2026-06")
    tasks = section(report, "tasks")
    assert tasks["due"] == 9
    assert tasks["by_status"] == {"done": 5, "pending": 3, "skipped": 1}
    assert tasks["done"] == 5
    assert tasks["completion_bp"] == 5556
    assert tasks["skipped"] == 1
    assert tasks["pending_overdue"] == ["t4", "t8"]
    assert _dist(tasks["lateness_days"]) == (5, 4, 0, 0, -1, 3)
    assert tasks["late_codes"] == ["t2", "t5"]
    assert tasks["wheels_with_tasks"] == 5
    assert tasks["live_wheels_without_task"] == []
    by_type = _cell(tasks, "by_type")
    turn = _cell(by_type, "turn")
    assert turn["due"] == 4
    assert turn["completion_bp"] == 7500
    assert _dist(turn["lateness_days"]) == (3, 5, 1, 2, 0, 3)
    assert turn["wheels"] == 3
    wash = _cell(by_type, "wash")
    assert wash["due"] == 3
    assert wash["completion_bp"] == 3333
    assert wash["wheels"] == 3
    cadence = _cell(tasks, "cadence_by_style")
    cheddar = _cell(cadence, "cheddar")
    assert cheddar["expected"] == {"turn": 8, "wash": 4}
    assert cheddar["actual"] == {"turn": 3, "wash": 2}
    assert cheddar["shortfall"] == {"turn": 5, "wash": 2}
    brie = _cell(cadence, "brie")
    assert brie["expected"] == {"turn": 12, "wash": None}
    assert brie["actual"] == {"turn": 1, "wash": 1}
    assert brie["shortfall"] == {"turn": 11, "wash": None}
    gouda = _cell(cadence, "gouda")
    assert gouda["expected"] == {"turn": None, "wash": None}
    assert tasks["treatments"] == 4
    assert tasks["treatments_by_type"] == {"cloth": 1, "oil": 1, "wash": 1, "wax": 1}
    assert tasks["treated_wheels"] == ["w1", "w3", "w4"]
    assert tasks["live_wheels_without_treatment"] == ["w2", "w5"]
    defects = section(report, "defects")
    assert defects["detected"] == 5
    assert defects["by_status"] == {"condemned": 1, "open": 2, "resolved": 1, "treated": 1}
    assert defects["by_severity"] == {"critical": 1, "major": 2, "minor": 2}
    assert defects["unresolved_at_period_end"] == ["d1", "d2", "d5"]
    assert defects["critical_unresolved"] == ["d2"]
    assert defects["critical_blocked_wheels"] == ["w2"]
    assert defects["condemned_codes"] == ["d4"]
    assert _dist(defects["resolution_days"]) == (1, 3, 3, 3, 3, 3)
    assert _dist(defects["age_days_unresolved"]) == (3, 71, 23, 25, 19, 27)
    assert defects["wheels_with_defects"] == ["w1", "w2", "w3", "w4", "w5"]
    assert defects["without_action"] == ["d4", "d5"]
    by_type_defect = _cell(defects, "by_type")
    assert _cell(by_type_defect, "cracks")["by_severity"] == {"major": 1}
    assert _cell(by_type_defect, "mould_bloom")["wheels"] == ["w2"]
