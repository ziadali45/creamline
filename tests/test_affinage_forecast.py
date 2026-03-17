"""Affinage forecast: readiness windows, loss rates, cover, overdue tasks."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, seeder
from test_affinage import seed_weighing
from test_affinage_panels import seed_plan, seed_reservation
from test_aging import seed_wheel

from creamline.domain_affinage_forecast import affinage_forecast_report

TODAY = date(2026, 9, 1)
seed_task = seeder(
    "affinage_task",
    {"wheel": "w-old", "task_type": "turn", "due_on": "2026-08-20", "interval_days": 0},
)


def _style_rows(seeded: SeedStore) -> dict[str, dict[str, object]]:
    return {row["style"]: row for row in affinage_forecast_report(seeded, TODAY)["by_style"]}


def _rooms(seeded: SeedStore) -> None:
    seeded.make("aging_room", "cave-big", name="Big Cave", capacity_wheels=50)
    seeded.make("aging_room", "cave-2", name="Second Cave", capacity_wheels=50)


def _affinage_forecast_scenario(seeded: SeedStore) -> None:
    """Cheddar on a 90-day plan, brie on wheel minimum age, as of 2026-09-01."""
    _rooms(seeded)
    seed_plan(seeded, target_age_days=90)
    wheels = [
        ("w-old", "2026-05-24", {}),
        ("w-soon", "2026-06-08", {}),
        ("w-mid", "2026-07-03", {"weight_grams": 8000}),
        ("w-young", "2026-08-20", {"weight_grams": 5000}),
        (
            "b-ready",
            "2026-07-01",
            {
                "style": "brie",
                "min_age_days": 45,
                "weight_grams": 3000,
                "current_weight_grams": 2800,
            },
        ),
        (
            "b-aging",
            "2026-08-02",
            {"style": "brie", "min_age_days": 45, "weight_grams": 4000, "room": "cave-2"},
        ),
        ("b-sold", "2026-06-01", {"style": "brie", "min_age_days": 30}),
    ]
    for code, made_on, extra in wheels:
        seed_wheel(seeded, code, made_on=made_on, room=extra.pop("room", "cave-big"), **extra)
    seeded.move("cheese_wheel", "b-ready", "ready")
    seeded.move("cheese_wheel", "b-sold", "ready")
    seeded.move("cheese_wheel", "b-sold", "sold")
    # Loss rates: w-old 800bp/91d=8, w-soon 600/60=10, w-young 200/10=20,
    # b-aging 200/20=10 bp/day; w-mid and b-ready have no weighing.
    weighings = [
        ("weigh-old", "w-old", "2026-08-23", 9200),
        ("weigh-soon", "w-soon", "2026-08-07", 9400),
        ("weigh-young", "w-young", "2026-08-30", 4900),
        ("weigh-brie", "b-aging", "2026-08-22", 3920),
    ]
    for code, wheel, weighed_on, grams in weighings:
        seed_weighing(seeded, code, wheel=wheel, weighed_on=weighed_on, weight_grams=grams)
    holds = [
        ("r-soon", "w-soon", "2026-09-10", 5000),
        ("r-late", "w-young", "2026-09-20", 7000),
        ("r-past", "b-aging", "2026-08-28", 3000),
        ("r-ready", "b-ready", "2026-09-05", 2000),
        ("r-far", "w-mid", "2026-12-01", 9000),
    ]
    for code, wheel, collect_by, deposit in holds:
        seed_reservation(
            seeded,
            code,
            wheel=wheel,
            reserved_on="2026-08-10",
            collect_by=collect_by,
            deposit_cents=deposit,
        )
    seed_task(seeded, "t1")
    seed_task(seeded, "t2", wheel="w-soon", due_on="2026-08-30")
    seed_task(seeded, "t3", wheel="b-aging", due_on="2026-08-25")
    seed_task(seeded, "t4", wheel="w-young", due_on="2026-09-05")
    seed_task(seeded, "t5", wheel="w-mid", due_on="2026-08-01")
    seeded.move("affinage_task", "t5", "done")


def test_forecast_windows_buckets_and_overdue(seeded: SeedStore) -> None:
    _affinage_forecast_scenario(seeded)
    report = affinage_forecast_report(seeded, TODAY)
    assert report["as_of"] == "2026-09-01"
    assert (report["aging_wheels"], report["ready_wheels"]) == (5, 1)
    assert report["excluded_wheels_by_status"] == {"sold": 1}
    assert report["age_buckets"] == {"0_29": 1, "30_59": 1, "60_89": 3, "90_plus": 1}
    assert (report["ready_within_7_count"], report["ready_within_7_grams"]) == (1, 9400)
    assert (report["ready_within_30_count"], report["ready_within_30_grams"]) == (3, 21_320)
    assert report["overdue_aging_count"] == 1
    overdue = report["overdue_aging"][0]
    assert (overdue["wheel"], overdue["age_days"], overdue["days_over"]) == ("w-old", 100, 10)
    assert overdue["projected_ready_on"] == "2026-08-22"
    assert report["unknown_rate_wheels"] == ["w-mid"]
    assert report["unknown_rate_count"] == 1


def test_forecast_style_rows_median_and_projection(seeded: SeedStore) -> None:
    _affinage_forecast_scenario(seeded)
    rows = _style_rows(seeded)
    cheddar, brie = rows["cheddar"], rows["brie"]
    assert cheddar["plan_target_age_days"] == 90
    assert brie["plan_target_age_days"] is None  # falls back to wheel minimum age
    assert cheddar["age_buckets"] == {"0_29": 1, "30_59": 0, "60_89": 2, "90_plus": 1}
    assert cheddar["median_loss_bp_per_day"] == 10  # rates 8, 10, 20
    assert (cheddar["known_rate_wheels"], cheddar["unknown_rate_aging_wheels"]) == (3, 1)
    # Past-target w-old projects to current 9200; w-soon 9355; w-young 4198.
    assert cheddar["projected_weight_grams_at_target"] == 22_753
    assert (brie["aging_wheels"], brie["ready_wheels"], brie["median_loss_bp_per_day"]) == (
        1,
        1,
        10,
    )
    assert brie["projected_weight_grams_at_target"] == 3875
    assert (brie["ready_within_30_count"], brie["ready_within_30_grams"]) == (1, 3920)


def test_forecast_reservation_cover_and_overdue_tasks(seeded: SeedStore) -> None:
    _affinage_forecast_scenario(seeded)
    report = affinage_forecast_report(seeded, TODAY)
    cover = report["reservations"]
    assert cover["held"] == 5
    assert cover["due_within_30_days"] == 4  # r-far collects in December
    assert (cover["ready_now"], cover["projected_ready_by_30_days"]) == (1, 4)
    assert cover["supply_by_30_days"] == 5
    assert cover["shortfall_count"] == 2
    assert [(row["reservation"], row["projected_ready_on"]) for row in cover["shortfall"]] == [
        ("r-past", "2026-09-16"),
        ("r-late", "2026-11-18"),
    ]
    assert cover["overdue_held"] == 1
    assert cover["deposits_at_risk_cents"] == 3000
    assert cover["deposits_held_cents"] == 26_000
    assert report["overdue_tasks"] == 3  # t4 not due, t5 done
    by_room = {row["room"]: row for row in report["overdue_tasks_by_room"]}
    assert by_room["cave-big"]["room_name"] == "Big Cave"
    assert (by_room["cave-big"]["overdue_tasks"], by_room["cave-big"]["oldest_days_overdue"]) == (
        2,
        12,
    )
    assert (by_room["cave-2"]["overdue_tasks"], by_room["cave-2"]["wheels_affected"]) == (1, 1)


def test_even_median_and_projection_floor(seeded: SeedStore) -> None:
    _rooms(seeded)
    for code, weighed in (("m-a", 9900), ("m-b", 9790)):  # 10 and 21 bp/day
        seed_wheel(
            seeded,
            code,
            made_on="2026-08-02",
            style="brie",
            min_age_days=45,
            weight_grams=10_000,
            room="cave-big",
        )
        seed_weighing(
            seeded, f"weigh-{code}", wheel=code, weighed_on="2026-08-12", weight_grams=weighed
        )
    seed_wheel(
        seeded,
        "blue-1",
        made_on="2026-08-22",
        style="blue",
        min_age_days=90,
        weight_grams=1000,
        room="cave-big",
    )
    seed_weighing(seeded, "weigh-blue", wheel="blue-1", weighed_on="2026-08-23", weight_grams=500)
    by_style = _style_rows(seeded)
    assert by_style["brie"]["median_loss_bp_per_day"] == 15  # floor mean of 10 and 21
    assert by_style["blue"]["projected_weight_grams_at_target"] == 0  # floored, never negative


def test_empty_forecast_and_cli(cli_admin: Cli) -> None:
    forecast = cli_admin.group("aging").json("affinage-forecast", on="2026-09-01")
    assert forecast["as_of"] == "2026-09-01"
    assert forecast["aging_wheels"] == forecast["overdue_tasks"] == 0
    assert forecast["reservations"]["shortfall_count"] == 0
    assert forecast["by_style"] == []
