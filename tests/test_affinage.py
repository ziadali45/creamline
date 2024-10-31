"""Affinage depth: cave excursions, rind defects, weighing curve."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, make, refuses, seeder
from test_aging import seed_wheel

from creamline.domain_affinage import cave_excursions, defect_register, wheel_weight_curve

seed_reading = seeder(
    "cave_reading",
    {
        "room": "cave-1",
        "recorded_on": "2026-06-10",
        "temperature_mdeg": 12500,
        "humidity_bp": 9100,
        "source": "logger",
    },
    code="read-1",
)
seed_defect = seeder(
    "rind_defect",
    {
        "wheel": "wheel-1",
        "defect_type": "cracks",
        "severity": "minor",
        "detected_on": "2026-06-20",
    },
    code="defect-1",
)
seed_weighing = seeder(
    "wheel_weighing",
    {"wheel": "wheel-1", "weighed_on": "2026-07-03", "weight_grams": 9_700},
    code="weigh-1",
)


def test_cave_reading_future_and_inactive_room_refused(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    with refuses("reading_in_future"):
        seed_reading(seeded, recorded_on="2999-01-01")
    seeded.move("aging_room", "cave-1", "maintenance")
    with refuses("room_not_active"):
        seed_reading(seeded, "read-2")


def test_cave_excursions_report_bands_and_missing_targets(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    seed_reading(seeded)  # inside both bands: +500 mdeg, +100 bp
    seed_reading(
        seeded, "read-hot", recorded_on="2026-06-11", temperature_mdeg=15500, humidity_bp=7000
    )
    seed_reading(seeded, "read-void", recorded_on="2026-06-12", temperature_mdeg=20000)
    seeded.move("cave_reading", "read-void", "void")
    make(seeded, "aging_room", "cave-bare", name="Bare", capacity_wheels=4)
    seed_reading(seeded, "read-bare", room="cave-bare", temperature_mdeg=30000)
    report = cave_excursions(seeded)
    assert report["readings_checked"] == 2
    assert report["excursion_count"] == 1
    excursion = report["excursions"][0]  # type: ignore[index]
    assert excursion["code"] == "read-hot"
    assert excursion["temperature_deviation_mdeg"] == 3500
    assert excursion["humidity_deviation_bp"] == -2000
    assert report["rooms_without_targets"] == ["cave-bare"]
    scoped = cave_excursions(seeded, "cave-bare")
    assert scoped["readings_checked"] == 0
    with refuses("not_found"):
        cave_excursions(seeded, "cave-nope")


def test_critical_defect_blocks_ready_until_resolved(seeded: SeedStore) -> None:
    seed_wheel(seeded)  # made 2026-06-03, minimum age long past
    seed_defect(seeded, severity="critical", defect_type="slime")
    with refuses("wheel_critical_defect"):
        seeded.move("cheese_wheel", "wheel-1", "ready")
    seeded.move("rind_defect", "defect-1", "treated")
    with refuses("wheel_critical_defect"):
        seeded.move("cheese_wheel", "wheel-1", "ready")
    resolved = seeded.move("rind_defect", "defect-1", "resolved")
    assert resolved["resolved_on"] == date.today().isoformat()
    assert seeded.move("cheese_wheel", "wheel-1", "ready")["status"] == "ready"


def test_defect_dates_and_register(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    with refuses("defect_dates"):
        seed_defect(seeded, resolved_on="2026-06-19")
    seed_defect(seeded)
    seed_defect(
        seeded,
        "defect-2",
        defect_type="mites",
        severity="critical",
        detected_on="2026-06-05",
    )
    seed_defect(seeded, "defect-3", severity="major", detected_on="2026-06-25")
    seeded.move("rind_defect", "defect-3", "condemned")
    register = defect_register(seeded, date(2026, 7, 5))
    assert register["unresolved_count"] == 2
    assert register["by_severity"] == {"minor": 1, "critical": 1}
    assert register["by_type"] == {"cracks": 1, "mites": 1}
    assert register["critical_open"] == ["defect-2"]
    oldest = register["unresolved"][0]  # type: ignore[index]
    assert oldest["code"] == "defect-2"
    assert oldest["age_days"] == 30


def test_weighing_curve_and_current_weight(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    seed_weighing(seeded)
    assert seeded.get("cheese_wheel", "wheel-1")["current_weight_grams"] == 9_700
    seed_weighing(seeded, "weigh-2", weighed_on="2026-08-02", weight_grams=9_400)
    curve = wheel_weight_curve(seeded, "wheel-1")
    assert curve["point_count"] == 3
    assert curve["total_loss_grams"] == 600
    assert curve["total_loss_bp"] == 600
    points = curve["points"]
    assert points[1]["loss_bp"] == 300  # type: ignore[index]
    assert points[1]["grams_per_day"] == -10  # type: ignore[index]  # 300g over 30 days
    assert points[2]["grams_per_day"] == -10  # type: ignore[index]
    assert curve["average_grams_per_day"] == -10  # 600g over 60 days


def test_weighing_refusals_and_void_restores(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    with refuses("weighing_before_made"):
        seed_weighing(seeded, weighed_on="2026-06-01")
    with refuses("weighing_gain_implausible"):
        seed_weighing(seeded, weight_grams=10_501)
    seed_weighing(seeded)
    with refuses("weighing_backdated"):
        seed_weighing(seeded, "weigh-old", weighed_on="2026-06-20", weight_grams=9_800)
    seed_weighing(seeded, "weigh-2", weighed_on="2026-08-02", weight_grams=9_400)
    seeded.move("wheel_weighing", "weigh-2", "void")
    assert seeded.get("cheese_wheel", "wheel-1")["current_weight_grams"] == 9_700
    seeded.move("wheel_weighing", "weigh-1", "void")
    assert seeded.get("cheese_wheel", "wheel-1")["current_weight_grams"] == 10_000
    curve = wheel_weight_curve(seeded, "wheel-1")
    assert curve["point_count"] == 1
    assert curve["average_grams_per_day"] is None


def test_affinage_cli_reports(cli_admin: Cli) -> None:
    aging = cli_admin.group("aging")
    aging.add(
        "aging-room",
        "cave-1",
        name="Cave 1",
        capacity_wheels=4,
        temperature_mdeg=12000,
        humidity_bp=9000,
    )
    aging.add(
        "cave-reading",
        "read-1",
        room="cave-1",
        recorded_on="2026-06-10",
        temperature_mdeg=16000,
        humidity_bp=9000,
        source="alarm",
    )
    report = aging.json("excursions")
    assert report["excursion_count"] == 1
    assert report["excursions"][0]["temperature_deviation_mdeg"] == 4000
    register = aging.json("defect-register")
    assert register["unresolved_count"] == 0
    missing = aging.run("weight-curve", "wheel-nope")
    assert missing.code != 0
