"""Aging area: room capacity, minimum age, recurrence, weight loss."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import Cli, make, refuses, seed
from test_moulding import seed_run

from creamline.domain_aging import wheel_info
from creamline.store import Store


def seed_wheel(store: Store, code: str = "wheel-1", **overrides: object) -> None:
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
    seed(
        store,
        "cheese_wheel",
        code,
        {
            "run": "run-1",
            "room": "cave-1",
            "weight_grams": 10_000,
            "made_on": "2026-06-03",
            "min_age_days": 60,
            "style": "cheddar",
        },
        overrides,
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
    cli_admin.add("aging", "aging-room", "cave-1", name="Cave 1", capacity_wheels="100")
    summary = cli_admin.json("aging", "summary")
    assert summary["rooms"][0]["utilisation_bp"] == 0
    due = cli_admin.json("aging", "due-tasks", "--on", "2026-06-10")
    assert due["count"] == 0
    missing = cli_admin.run("aging", "wheel-info", "ghost")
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
