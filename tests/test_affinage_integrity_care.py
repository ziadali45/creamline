"""Affinage integrity weighings, reservations, caves, and edges."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_affinage_integrity import _affinage_scenario, _cell, _dist
from test_aging import seed_wheel

from creamline.domain_affinage_integrity import affinage_integrity_report


def test_affinage_weighing_reservation_and_movement(seeded: SeedStore) -> None:
    _affinage_scenario(seeded)
    report = affinage_integrity_report(seeded, "2026-06")
    weighings = section(report, "weighings")
    assert weighings["weighings"] == 4
    assert weighings["wheels_weighed"] == 3
    assert _dist(weighings["weight_grams"]) == (4, 28500, 7125, 8500, 1900, 9600)
    assert weighings["scales"] == ["Scale A", "Scale B"]
    assert weighings["stale_wheels"] == ["w4", "w5"]
    assert weighings["current_weight_disagreements"] == []
    by_wheel = _cell(weighings, "by_wheel")
    first = _cell(by_wheel, "w1")
    assert first["weighings_in_period"] == 2
    assert first["first_period_grams"] == 9600
    assert first["latest_period_grams"] == 9400
    assert first["period_change_grams"] == -200
    assert first["latest_on"] == "2026-06-20"
    assert first["loss_from_moulding_bp"] == 600
    fourth = _cell(by_wheel, "w4")
    assert fourth["weighings_in_period"] == 0
    assert fourth["latest_on"] is None
    assert fourth["current_grams"] == 2500
    fifth = _cell(by_wheel, "w5")
    assert fifth["latest_on"] == "2026-05-20"
    assert fifth["latest_grams"] == 11400
    reservations = section(report, "reservations")
    assert reservations["reservations"] == 5
    assert reservations["by_status"] == {"collected": 1, "expired": 1, "held": 2, "released": 1}
    assert reservations["deposit_cents"] == 15000
    deposits = _cell(reservations, "deposits_by_status")
    assert _cell(deposits, "held")["deposit_cents"] == 8000
    assert _cell(deposits, "expired")["deposit_cents"] == 4000
    assert reservations["held_at_period_end"] == ["res1", "res2"]
    assert reservations["held_overdue"] == ["res2"]
    assert reservations["held_deposit_cents"] == 8000
    assert reservations["expired_deposit_cents"] == 4000
    assert reservations["customers"] == ["Alice", "Bob", "Carol", "Dan", "Eve"]
    assert _dist(reservations["hold_days"]) == (5, 98, 19, 17, 9, 38)
    assert reservations["movements"] == 3
    assert reservations["moved_wheels"] == ["w2", "w4"]
    routes = _cell(reservations, "routes")
    assert _cell(routes, "cave-1->cave-2")["movements"] == 2
    assert _cell(routes, "cave-2->cave-1")["wheels"] == ["w2"]
    assert reservations["room_disagreements"] == []
    assert reservations["movement_reasons"] == ["inspection", "returned"]


def test_affinage_cave_cycle_previous_and_gaps(seeded: SeedStore) -> None:
    _affinage_scenario(seeded)
    report = affinage_integrity_report(seeded, "2026-06")
    cave = section(report, "cave")
    assert cave["readings"] == 5
    assert cave["readings_by_source"] == {"alarm": 1, "logger": 2, "manual": 2}
    assert _dist(cave["temperature_deviation_mdeg"]) == (5, 500, 100, 0, -1000, 1500)
    assert _dist(cave["humidity_deviation_bp"]) == (5, 900, 180, 200, -500, 600)
    assert cave["out_of_band"] == 3
    assert cave["out_of_band_bp"] == 6000
    assert cave["out_of_band_codes"] == ["cr2", "cr3", "cr5"]
    assert cave["rooms_read"] == ["cave-1", "cave-2"]
    by_room = _cell(cave, "by_room")
    cave_one = _cell(by_room, "cave-1")
    assert cave_one["readings"] == 3
    assert cave_one["out_of_band_bp"] == 6667
    assert _dist(cave_one["temperature_mdeg"]) == (3, 37000, 12333, 12500, 11000, 13500)
    assert _dist(cave_one["humidity_bp"]) == (3, 27300, 9100, 9200, 8500, 9600)
    assert cave_one["excursions"] == 1
    cave_two = _cell(by_room, "cave-2")
    assert cave_two["out_of_band_bp"] == 5000
    assert _dist(cave_two["temperature_mdeg"]) == (2, 21500, 10750, 10750, 10500, 11000)
    assert cave["excursions"] == 2
    assert cave["excursions_by_cause"] == {"cooler_failure": 1, "door_left_open": 1}
    assert _dist(cave["excursion_days"]) == (2, 3, 1, 1, 1, 2)
    assert cave["wheels_affected"] == 5
    assert _dist(cave["peak_temperature_mdeg"]) == (2, 26500, 13250, 13250, 12500, 14000)
    assert cave["excursion_codes"] == ["ex1", "ex2"]
    cycle = section(report, "cycle")
    assert cycle["live_wheels"] == 5
    assert cycle["task_completion_bp"] == 5556
    assert cycle["critical_blocked_wheels"] == ["w2"]
    assert cycle["stale_wheels"] == ["w4", "w5"]
    assert cycle["held_overdue"] == ["res2"]
    assert cycle["room_disagreements"] == []
    assert cycle["out_of_band_readings"] == 3
    assert cycle["excursions"] == 2
    previous = section(report, "previous")
    assert previous["period"] == "2026-05"
    assert previous["tasks_due"] == 1
    assert previous["tasks_done"] == 1
    assert previous["treatments"] == 1
    assert previous["defects_detected"] == 1
    assert previous["weighings"] == 1
    assert previous["reservations"] == 1
    assert previous["movements"] == 1
    assert previous["excursions"] == 1
    assert previous["tasks_due_delta"] == 8
    assert previous["defects_delta"] == 4
    gaps = section(report, "gaps")
    assert gaps["labour_minutes"] is None
    assert gaps["treatment_material_grams"] is None
    assert gaps["sale_price_cents"] is None
    assert gaps["sensory_score"] is None
    basis = section(report, "basis")
    assert "active plan interval" in str(basis["cadence"])
    assert "1000 mdeg" in str(basis["cave"])


def test_affinage_integrity_clean_august(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    make("aging_room", "cave-aug", name="August Cave", capacity_wheels=4,
         temperature_mdeg=12000, humidity_bp=9000)  # fmt: skip
    make("affinage_plan", "plan-edam", style="edam", target_age_days=60,
         turn_interval_days=7, wash_interval_days=14, target_temp_mdeg=12000,
         target_humidity_bp=9000)  # fmt: skip
    seed_wheel(seeded, "wheel-aug", room="cave-aug", style="edam",
               made_on="2026-07-01", weight_grams=5000, min_age_days=30)  # fmt: skip
    move("cheese_wheel", "wheel-aug", "ready")
    make("affinage_task", "task-aug", wheel="wheel-aug", task_type="turn",
         due_on="2026-08-03", interval_days=0, done_on="2026-08-03")  # fmt: skip
    move("affinage_task", "task-aug", "done")
    seeded.update("affinage_task", "task-aug", interval_days=7)
    make("rind_treatment", "treat-aug", wheel="wheel-aug", treatment="wash",
         treated_on="2026-08-04")  # fmt: skip
    make("wheel_weighing", "weigh-aug", wheel="wheel-aug", weighed_on="2026-08-05",
         weight_grams=4900, scale="Scale A")  # fmt: skip
    make("wheel_reservation", "res-aug", wheel="wheel-aug", customer_name="Fay",
         reserved_on="2026-08-06", collect_by="2026-09-06", deposit_cents=2500)  # fmt: skip
    make("cave_reading", "read-aug", room="cave-aug", recorded_on="2026-08-07",
         temperature_mdeg=12100, humidity_bp=9050, source="logger")  # fmt: skip
    report = affinage_integrity_report(seeded, "2026-08")
    assert section(report, "wheels")["live_wheels"] == 1
    assert section(report, "tasks")["completion_bp"] == 10000
    assert section(report, "defects")["detected"] == 0
    assert section(report, "weighings")["stale_wheels"] == []
    assert section(report, "reservations")["held_overdue"] == []
    assert section(report, "cave")["out_of_band"] == 0
    assert section(report, "cycle")["critical_blocked_wheels"] == []
    assert section(report, "previous")["tasks_due"] == 0


def test_affinage_integrity_empty_period(seeded: SeedStore) -> None:
    report = affinage_integrity_report(seeded, "2026-06")
    assert section(report, "wheels")["live_wheels"] == 0
    assert section(report, "tasks")["completion_bp"] is None
    assert section(report, "defects")["detected"] == 0
    assert section(report, "weighings")["weighings"] == 0
    assert section(report, "reservations")["reservations"] == 0
    assert section(report, "cave")["out_of_band_bp"] is None
    assert section(report, "gaps")["labour_minutes"] is None


def test_affinage_integrity_cli(cli_admin: Cli) -> None:
    aging = cli_admin.group("aging")
    report = aging.json("affinage-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["wheels"]["live_wheels"] == 0
    assert report["gaps"]["sale_price_cents"] is None
    text = aging.ok("affinage-integrity", "2026-06").out
    assert "labour_minutes" in text
