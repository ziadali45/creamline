"""Storage area: silo balances, capacity/underflow, pasteurisation minima."""

from __future__ import annotations

from conftest import MAKER, QA, Cli, SeedStore, refuses, seed
from test_intake import seed_load
from test_suppliers import seed_supplier

from creamline.store import Store


def seed_silo(store: Store, code: str = "silo-1", capacity: int = 10_000_000) -> None:
    store.create(
        "silo",
        code,
        {"name": code, "capacity_ml": capacity, "contents": "raw_milk"},
        MAKER,
    )


def seed_transfer(seeded: SeedStore, code: str, **overrides: object) -> None:
    seed(
        seeded,
        "silo_transfer",
        code,
        {
            "to_silo": "silo-1",
            "intake": "load-001",
            "volume_ml": 1000,
            "transferred_on": "2026-06-01",
        },
        overrides,
    )


def seed_pasteurisation(seeded: SeedStore, code: str, **overrides: object) -> None:
    seed(
        seeded,
        "pasteurisation_run",
        code,
        {
            "silo": "silo-1",
            "run_on": "2026-06-01",
            "method": "htst",
            "temperature_mdeg": 72_500,
            "hold_seconds": 15,
            "volume_ml": 4_000_000,
        },
        overrides,
    )


def accepted_load(store: Store) -> None:
    seed_supplier(store)
    seed_load(store)
    store.transition("milk_intake", "load-001", "accepted", QA)


def test_fill_moves_balance_and_guards_overdraw(seeded: Store) -> None:
    accepted_load(seeded)
    seed_silo(seeded)
    seed_transfer(seeded, "fill-1", volume_ml=4_200_000)
    seeded.transition("silo_transfer", "fill-1", "completed", MAKER)
    assert seeded.get("silo", "silo-1")["current_ml"] == 4_200_000
    seed_transfer(seeded, "fill-2", volume_ml=1)
    with refuses("intake_overdrawn"):
        seeded.transition("silo_transfer", "fill-2", "completed", MAKER)
    assert seeded.get("silo", "silo-1")["current_ml"] == 4_200_000


def test_unaccepted_milk_cannot_enter_silo(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded)
    seed_silo(seeded)
    seed_transfer(seeded, "fill-x")
    with refuses("intake_not_accepted"):
        seeded.transition("silo_transfer", "fill-x", "completed", MAKER)


def test_capacity_and_underflow(seeded: Store) -> None:
    accepted_load(seeded)
    seed_silo(seeded, "small", capacity=1_000_000)
    seed_transfer(seeded, "fill-big", to_silo="small", volume_ml=2_000_000)
    with refuses("silo_capacity"):
        seeded.transition("silo_transfer", "fill-big", "completed", MAKER)
    seed_silo(seeded, "silo-2")
    seed_transfer(seeded, "move-1", from_silo="small", to_silo="silo-2", volume_ml=500)
    with refuses("silo_underflow"):
        seeded.transition("silo_transfer", "move-1", "completed", MAKER)
    with refuses():
        seed_transfer(seeded, "self", from_silo="small", to_silo="small", volume_ml=1)


def test_pasteurisation_minima(seeded: Store) -> None:
    seed_silo(seeded)
    seed_pasteurisation(seeded, "run-1", temperature_mdeg=71_500, hold_seconds=20)
    seeded.transition("pasteurisation_run", "run-1", "running", MAKER)
    with refuses("pasteurisation_below_minimum") as caught:
        seeded.transition("pasteurisation_run", "run-1", "completed", MAKER)
    assert "divert" in str(caught.value)
    seeded.transition("pasteurisation_run", "run-1", "diverted", MAKER)
    seed_pasteurisation(seeded, "run-2")
    seeded.transition("pasteurisation_run", "run-2", "running", MAKER)
    done = seeded.transition("pasteurisation_run", "run-2", "completed", MAKER)
    assert done["status"] == "completed"


def test_culture_expiry_validation(seeded: Store) -> None:
    with refuses("expiry_before_receipt"):
        seeded.make(
            "starter_culture",
            "cult-1",
            name="Mesophilic",
            received_on="2026-06-01",
            expires_on="2026-05-01",
            doses=10,
        )


def test_storage_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "storage", "silo", "silo-1", name="Silo 1", capacity_ml="10000000", contents="raw_milk"
    )
    summary = cli_admin.json("storage", "summary")
    assert summary["silos"][0]["utilisation_bp"] == 0
    expiring = cli_admin.json("storage", "expiring-inputs", "--within-days", "30")
    assert expiring == {"starter_culture": [], "rennet_lot": []}
    bad = cli_admin.run(
        "storage",
        "fill",
        "--code",
        "f1",
        "--silo",
        "silo-1",
        "--intake",
        "ghost",
        "--volume-ml",
        "100",
        actor=MAKER,
    )
    assert bad.code == 2  # unknown intake reference


def test_storage_fill_and_transfer_cli(cli_admin: Cli) -> None:
    from conftest import QA

    cli_admin.add("suppliers", "supplier", "hill-farm", name="Hill Farm")
    cli_admin.ok("suppliers", "supplier", "transition", "hill-farm", "active")
    cli_admin.add(
        "intake",
        "milk-intake",
        "load-001",
        supplier="hill-farm",
        received_on="2026-06-01",
        volume_ml=4_200_000,
        temperature_mdeg=4200,
        fat_bp=390,
        protein_bp=330,
        somatic_cell_count=180_000,
        bacterial_count=40_000,
        antibiotic="negative",
    )
    cli_admin.ok("intake", "milk-intake", "transition", "load-001", "accepted", actor=QA)
    for code in ("silo-1", "silo-2"):
        cli_admin.add(
            "storage",
            "silo",
            code,
            name=code,
            capacity_ml=10_000_000,
            contents="raw_milk",
        )
    filled = cli_admin.json(
        "storage",
        "fill",
        "--code",
        "fill-1",
        "--silo",
        "silo-1",
        "--intake",
        "load-001",
        "--volume-ml",
        "4200000",
        "--on",
        "2026-06-01",
        actor=MAKER,
    )
    assert filled["status"] == "completed"
    assert filled["current_ml"] == 4_200_000
    moved = cli_admin.json(
        "storage",
        "transfer",
        "--code",
        "move-1",
        "--from-silo",
        "silo-1",
        "--to-silo",
        "silo-2",
        "--volume-ml",
        "1000000",
        "--on",
        "2026-06-02",
        actor=MAKER,
    )
    assert moved["from_current_ml"] == 3_200_000
    assert moved["to_current_ml"] == 1_000_000
