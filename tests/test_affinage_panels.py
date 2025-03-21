"""Affinage depth: wheel reservations, cave excursions, panels."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder
from test_aging import seed_wheel

from creamline.domain_affinage_panels import (
    cave_health_report,
    panel_report,
    reservation_register,
)

seed_reservation = seeder(
    "wheel_reservation",
    {
        "wheel": "wheel-1",
        "customer_name": "Deli Co",
        "reserved_on": "2026-06-10",
        "collect_by": "2026-07-01",
        "deposit_cents": 5000,
    },
    code="reserve-1",
)
seed_plan = seeder(
    "affinage_plan",
    {
        "style": "cheddar",
        "target_age_days": 270,
        "turn_interval_days": 7,
        "wash_interval_days": 14,
        "target_temp_mdeg": 12000,
        "target_humidity_bp": 9000,
    },
    code="plan-cheddar",
)
seed_excursion = seeder(
    "cave_excursion",
    {
        "room": "cave-1",
        "started_on": "2026-06-12",
        "ended_on": "2026-06-14",
        "peak_temp_mdeg": 18500,
        "cause": "cooler_failure",
        "wheels_affected": 2,
    },
    code="excursion-1",
)
seed_panel = seeder(
    "grading_panel",
    {"panel_on": "2026-06-20", "chair": "quinn", "member_count": 2},
    code="panel-1",
)
seed_score = seeder(
    "panel_score",
    {
        "panel": "panel-1",
        "wheel": "wheel-1",
        "scorer": "quinn",
        "appearance_score": 90,
        "texture_score": 88,
        "flavour_score": 92,
    },
    code="score-1",
)


def test_one_held_reservation_per_wheel(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    with refuses("wheel_reservation_window"):
        seed_reservation(seeded, collect_by="2026-06-01")
    seed_reservation(seeded)
    with refuses("wheel_already_reserved"):
        seed_reservation(seeded, "reserve-2", customer_name="Cafe Co")
    report = reservation_register(seeded, date(2026, 6, 25))
    assert report["held"] == 1
    assert report["deposits_held_cents"] == 5000
    assert report["register"][0]["days_left"] == 6
    seeded.move("wheel_reservation", "reserve-1", "expired")
    seed_reservation(seeded, "reserve-2", customer_name="Cafe Co", deposit_cents=3000)
    refreshed = reservation_register(seeded, date(2026, 7, 5))
    assert refreshed["deposits_on_expired_cents"] == 5000
    assert refreshed["overdue"] == 1


def test_one_active_plan_per_style(seeded: SeedStore) -> None:
    seed_plan(seeded)
    with refuses("affinage_plan_already_active"):
        seed_plan(seeded, "plan-cheddar-2", target_age_days=180)
    seed_plan(seeded, "plan-brie", style="brie", target_age_days=45)
    seeded.move("affinage_plan", "plan-cheddar", "retired")
    seed_plan(seeded, "plan-cheddar-2", target_age_days=180)


def test_cave_excursion_above_target_and_health(seeded: SeedStore) -> None:
    seed_wheel(seeded)  # cave-1 target 12000 mdeg
    with refuses("cave_excursion_not_above_target"):
        seed_excursion(seeded, peak_temp_mdeg=11000)
    with refuses("cave_excursion_window"):
        seed_excursion(seeded, ended_on="2026-06-01")
    seed_excursion(seeded)
    seed_excursion(
        seeded,
        "excursion-2",
        started_on="2026-06-25",
        ended_on="2026-06-25",
        peak_temp_mdeg=14000,
        cause="door_left_open",
        wheels_affected=2,
    )
    report = cave_health_report(seeded, "2026-06")
    assert report["excursions"] == 2
    assert report["excursion_days"] == 4
    assert report["wheels_affected"] == 4
    assert report["by_cause"] == {"cooler_failure": 1, "door_left_open": 1}
    assert report["register"][0]["degrees_above_target_mdeg"] == 6500
    assert cave_health_report(seeded, "2026-07")["excursions"] == 0


def test_panel_held_only_with_full_scorers(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    seed_panel(seeded)
    with refuses("grading_panel_no_scores"):
        seeded.move("grading_panel", "panel-1", "held")
    seed_score(seeded)
    with refuses("panel_score_duplicate"):
        seed_score(seeded, "score-dupe")
    with refuses("grading_panel_short_scorers"):
        seeded.move("grading_panel", "panel-1", "held")
    seed_score(
        seeded,
        "score-2",
        scorer="mia",
        appearance_score=84,
        texture_score=80,
        flavour_score=86,
    )
    seeded.move("grading_panel", "panel-1", "held")
    report = panel_report(seeded, "panel-1")
    assert report["wheels_graded"] == 1
    wheel = report["wheels"][0]
    assert wheel["mean_score"] == 86
    assert wheel["grade"] == "premium"
    assert wheel["scorer_spread"] == 7
    assert wheel["aspect_means"] == {"appearance": 87, "texture": 84, "flavour": 89}
    assert report["grades"] == {"premium": 1}


def test_affinage_panels_cli(cli_admin: Cli) -> None:
    aging = cli_admin.group("aging")
    reservations = aging.json("reservations", on="2026-06-25")
    assert reservations["held"] == 0
    health = aging.json("cave-health", "2026-06")
    assert health["excursions"] == 0
    aging.add("grading-panel", "panel-1", panel_on="2026-06-20", chair="quinn", member_count=2)
    panel = aging.json("panel", "panel-1")
    assert panel["wheels_graded"] == 0
    assert panel["status"] == "scheduled"
