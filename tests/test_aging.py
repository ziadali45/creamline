"""Aging area: room capacity, minimum age, recurrence, weight loss."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import Cli, make, refuses, seeder
from test_moulding import seed_run

from creamline.domain_aging import wheel_info
from creamline.store import Store


def _ensure_wheel_prereqs(store: Store) -> None:
    """Seed the moulding run and cave a default wheel sits in, once."""
    if store.find("moulding_run", "run-1") is None:
        seed_run(store)
    if store.find("aging_room", "cave-1") is None:
        make(
            store,
            "aging_room",
            "cave-1",
            name="Cave 1",
            capacity_wheels=2,
            temperature_mdeg=12000,
            humidity_bp=9000,
        )


seed_wheel = seeder(
    "cheese_wheel",
    {
        "run": "run-1",
        "room": "cave-1",
        "weight_grams": 10_000,
        "made_on": "2026-06-03",
        "min_age_days": 60,
        "style": "cheddar",
    },
    code="wheel-1",
    needs=(_ensure_wheel_prereqs,),
)


def test_room_capacity(seeded: Store) -> None:
    seed_wheel(seeded, "wheel-1")
    seed_wheel(seeded, "wheel-2")
    with refuses("room_capacity"):
        seed_wheel(seeded, "wheel-3")


def test_minimum_age_gate(seeded: Store) -> None:
    recent = (date.today() - timedelta(days=10)).isoformat()
    seed_wheel(seeded, made_on=recent, min_age_days=60)
    with refuses("wheel_underage"):
        seeded.move("cheese_wheel", "wheel-1", "ready")
    old = (date.today() - timedelta(days=90)).isoformat()
    seed_wheel(seeded, "wheel-2", made_on=old, min_age_days=60)
    assert seeded.move("cheese_wheel", "wheel-2", "ready")["status"] == "ready"


def test_affinage_recurrence(seeded: Store) -> None:
    seed_wheel(seeded)
    seeded.make(
        "affinage_task",
        "turn-1",
        wheel="wheel-1",
        task_type="turn",
        due_on="2026-06-10",
        interval_days=7,
    )
    seeded.move("affinage_task", "turn-1", "done")
    done = seeded.get("affinage_task", "turn-1")
    assert done["done_on"] == date.today().isoformat()
    pending = seeded.all_records("affinage_task", filters={"status": "pending"})
    assert len(pending) == 1
    assert pending[0]["due_on"] == "2026-06-17"  # cadence from due date
    assert pending[0]["code"] == "wheel-1-turn-2"


def test_wheel_info_weight_loss(seeded: Store) -> None:
    seed_wheel(seeded, current_weight_grams=9_400)
    info = wheel_info(seeded.get("cheese_wheel", "wheel-1"), date(2026, 8, 2))
    assert info["age_days"] == 60
    assert info["ready_on"] == "2026-08-02"
    assert info["weight_loss_bp"] == 600


def test_aging_cli(cli_admin: Cli) -> None:
    aging_cli = cli_admin.group("aging")
    aging_cli.add("aging-room", "cave-1", name="Cave 1", capacity_wheels="100")
    summary = aging_cli.json("summary")
    assert summary["rooms"][0]["utilisation_bp"] == 0
    due = aging_cli.json("due-tasks", on="2026-06-10")
    assert due["count"] == 0
    missing = aging_cli.run("wheel-info", "ghost")
    assert missing.code == 1


def test_recurrence_suffixes_when_derived_code_is_taken(seeded: Store) -> None:
    seed_wheel(seeded)
    task = {
        "wheel": "wheel-1",
        "task_type": "turn",
        "due_on": "2026-06-10",
        "interval_days": 7,
    }
    seeded.make("affinage_task", "turn-1", **task)
    # A manually created sibling already owns the derived next code.
    seeded.make("affinage_task", "wheel-1-turn-3", **task)
    seeded.move("affinage_task", "turn-1", "done")
    successor = seeded.get("affinage_task", "wheel-1-turn-3-2")
    assert successor["status"] == "pending"
    assert successor["due_on"] == "2026-06-17"


seed_cave2 = seeder(
    "aging_room",
    {"name": "Cave 2", "capacity_wheels": 1, "temperature_mdeg": 11000, "humidity_bp": 8800},
    code="cave-2",
)

seed_movement = seeder(
    "wheel_movement",
    {"wheel": "wheel-1", "from_room": "cave-1", "to_room": "cave-2", "moved_on": "2026-06-20"},
)


def test_wheel_movement_moves_and_void_reverses(seeded: Store) -> None:
    seed_wheel(seeded)
    seed_cave2(seeded)
    with refuses("movement_same_room"):
        seed_movement(seeded, "move-0", to_room="cave-1")
    with refuses("wheel_not_in_room"):
        seed_movement(seeded, "move-0", from_room="cave-2", to_room="cave-1")
    seed_movement(seeded, "move-1", reason="slower affinage")
    assert seeded.get("cheese_wheel", "wheel-1")["room"] == "cave-2"
    from creamline.domain_aging import wheel_history

    history = wheel_history(seeded, "wheel-1")
    assert history["current_room"] == "cave-2"
    assert history["count"] == 1
    seeded.move("wheel_movement", "move-1", "void")
    assert seeded.get("cheese_wheel", "wheel-1")["room"] == "cave-1"


def test_wheel_movement_destination_capacity(seeded: Store) -> None:
    seed_wheel(seeded)
    seed_wheel(seeded, "wheel-2")
    seed_cave2(seeded)
    seed_movement(seeded, "move-1")
    with refuses("room_capacity"):
        seed_movement(seeded, "move-2", wheel="wheel-2", moved_on="2026-06-21")


def test_aging_inventory_bands(seeded: Store) -> None:
    seed_wheel(seeded)  # cheddar, made 2026-06-03, 10000 g
    seed_wheel(seeded, "wheel-2", made_on="2026-01-01", style="brie", weight_grams=2000)
    from creamline.domain_aging import aging_inventory

    inventory = aging_inventory(seeded, date(2026, 6, 20))
    assert inventory["total_wheels"] == 2
    assert inventory["total_weight_grams"] == 12_000
    by_style = inventory["by_style"]
    assert by_style["cheddar"]["under_30d"]["wheels"] == 1  # type: ignore[index]
    assert by_style["brie"]["90_179d"]["weight_grams"] == 2000  # type: ignore[index]
