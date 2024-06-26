"""Storage area: silo balances, capacity/underflow, pasteurisation minima."""

from __future__ import annotations

from conftest import MAKER, QA, Cli, make, refuses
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


def accepted_load(store: Store) -> None:
    seed_supplier(store)
    seed_load(store)
    store.transition("milk_intake", "load-001", "accepted", QA)


def test_fill_moves_balance_and_guards_overdraw(seeded: Store) -> None:
    accepted_load(seeded)
    seed_silo(seeded)
    make(
        seeded,
        "silo_transfer",
        "fill-1",
        to_silo="silo-1",
        intake="load-001",
        volume_ml=4_200_000,
        transferred_on="2026-06-01",
    )
    seeded.transition("silo_transfer", "fill-1", "completed", MAKER)
    assert seeded.get("silo", "silo-1")["current_ml"] == 4_200_000
    make(
        seeded,
        "silo_transfer",
        "fill-2",
        to_silo="silo-1",
        intake="load-001",
        volume_ml=1,
        transferred_on="2026-06-01",
    )
    with refuses("intake_overdrawn"):
        seeded.transition("silo_transfer", "fill-2", "completed", MAKER)
    assert seeded.get("silo", "silo-1")["current_ml"] == 4_200_000


def test_unaccepted_milk_cannot_enter_silo(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded)
    seed_silo(seeded)
    make(
        seeded,
        "silo_transfer",
        "fill-x",
        to_silo="silo-1",
        intake="load-001",
        volume_ml=1000,
        transferred_on="2026-06-01",
    )
    with refuses("intake_not_accepted"):
        seeded.transition("silo_transfer", "fill-x", "completed", MAKER)


def test_capacity_and_underflow(seeded: Store) -> None:
    accepted_load(seeded)
    seed_silo(seeded, "small", capacity=1_000_000)
    make(
        seeded,
        "silo_transfer",
        "fill-big",
        to_silo="small",
        intake="load-001",
        volume_ml=2_000_000,
        transferred_on="2026-06-01",
    )
    with refuses("silo_capacity"):
        seeded.transition("silo_transfer", "fill-big", "completed", MAKER)
    seed_silo(seeded, "silo-2")
    make(
        seeded,
        "silo_transfer",
        "move-1",
        from_silo="small",
        to_silo="silo-2",
        volume_ml=500,
        transferred_on="2026-06-01",
    )
    with refuses("silo_underflow"):
        seeded.transition("silo_transfer", "move-1", "completed", MAKER)
    with refuses():
        make(
            seeded,
            "silo_transfer",
            "self",
            from_silo="small",
            to_silo="small",
            volume_ml=1,
            transferred_on="2026-06-01",
        )


def test_pasteurisation_minima(seeded: Store) -> None:
    seed_silo(seeded)
    make(
        seeded,
        "pasteurisation_run",
        "run-1",
        silo="silo-1",
        run_on="2026-06-01",
        method="htst",
        temperature_mdeg=71_500,
        hold_seconds=20,
        volume_ml=4_000_000,
    )
    seeded.transition("pasteurisation_run", "run-1", "running", MAKER)
    with refuses("pasteurisation_below_minimum") as caught:
        seeded.transition("pasteurisation_run", "run-1", "completed", MAKER)
    assert "divert" in str(caught.value)
    seeded.transition("pasteurisation_run", "run-1", "diverted", MAKER)
    make(
        seeded,
        "pasteurisation_run",
        "run-2",
        silo="silo-1",
        run_on="2026-06-01",
        method="htst",
        temperature_mdeg=72_500,
        hold_seconds=15,
        volume_ml=4_000_000,
    )
    seeded.transition("pasteurisation_run", "run-2", "running", MAKER)
    done = seeded.transition("pasteurisation_run", "run-2", "completed", MAKER)
    assert done["status"] == "completed"


def test_culture_expiry_validation(seeded: Store) -> None:
    with refuses("expiry_before_receipt"):
        make(
            seeded,
            "starter_culture",
            "cult-1",
            name="Mesophilic",
            received_on="2026-06-01",
            expires_on="2026-05-01",
            doses=10,
        )


def test_storage_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "storage",
        "silo",
        "add",
        "--code",
        "silo-1",
        "--name",
        "Silo 1",
        "--capacity-ml",
        "10000000",
        "--contents",
        "raw_milk",
        actor=MAKER,
    )
    summary = cli_admin.ok("storage", "summary", json_output=True).json()
    assert summary["silos"][0]["utilisation_bp"] == 0
    expiring = cli_admin.ok(
        "storage", "expiring-inputs", "--within-days", "30", json_output=True
    ).json()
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
