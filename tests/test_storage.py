"""Storage area: silo balances, capacity/underflow, pasteurisation minima."""

from __future__ import annotations

import pytest
from conftest import MAKER, QA, Cli
from test_intake import seed_load
from test_suppliers import seed_supplier

from creamline.errors import ConflictError, ValidationError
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
    seeded.create(
        "silo_transfer",
        "fill-1",
        {
            "to_silo": "silo-1",
            "intake": "load-001",
            "volume_ml": 4_200_000,
            "transferred_on": "2026-06-01",
        },
        MAKER,
    )
    seeded.transition("silo_transfer", "fill-1", "completed", MAKER)
    assert seeded.get("silo", "silo-1")["current_ml"] == 4_200_000
    seeded.create(
        "silo_transfer",
        "fill-2",
        {"to_silo": "silo-1", "intake": "load-001", "volume_ml": 1, "transferred_on": "2026-06-01"},
        MAKER,
    )
    with pytest.raises(ConflictError) as caught:
        seeded.transition("silo_transfer", "fill-2", "completed", MAKER)
    assert caught.value.code == "intake_overdrawn"
    assert seeded.get("silo", "silo-1")["current_ml"] == 4_200_000


def test_unaccepted_milk_cannot_enter_silo(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded)
    seed_silo(seeded)
    seeded.create(
        "silo_transfer",
        "fill-x",
        {
            "to_silo": "silo-1",
            "intake": "load-001",
            "volume_ml": 1000,
            "transferred_on": "2026-06-01",
        },
        MAKER,
    )
    with pytest.raises(ConflictError) as caught:
        seeded.transition("silo_transfer", "fill-x", "completed", MAKER)
    assert caught.value.code == "intake_not_accepted"


def test_capacity_and_underflow(seeded: Store) -> None:
    accepted_load(seeded)
    seed_silo(seeded, "small", capacity=1_000_000)
    seeded.create(
        "silo_transfer",
        "fill-big",
        {
            "to_silo": "small",
            "intake": "load-001",
            "volume_ml": 2_000_000,
            "transferred_on": "2026-06-01",
        },
        MAKER,
    )
    with pytest.raises(ConflictError) as caught:
        seeded.transition("silo_transfer", "fill-big", "completed", MAKER)
    assert caught.value.code == "silo_capacity"
    seed_silo(seeded, "silo-2")
    seeded.create(
        "silo_transfer",
        "move-1",
        {
            "from_silo": "small",
            "to_silo": "silo-2",
            "volume_ml": 500,
            "transferred_on": "2026-06-01",
        },
        MAKER,
    )
    with pytest.raises(ConflictError) as caught:
        seeded.transition("silo_transfer", "move-1", "completed", MAKER)
    assert caught.value.code == "silo_underflow"
    with pytest.raises(ValidationError):
        seeded.create(
            "silo_transfer",
            "self",
            {
                "from_silo": "small",
                "to_silo": "small",
                "volume_ml": 1,
                "transferred_on": "2026-06-01",
            },
            MAKER,
        )


def test_pasteurisation_minima(seeded: Store) -> None:
    seed_silo(seeded)
    seeded.create(
        "pasteurisation_run",
        "run-1",
        {
            "silo": "silo-1",
            "run_on": "2026-06-01",
            "method": "htst",
            "temperature_mdeg": 71_500,
            "hold_seconds": 20,
            "volume_ml": 4_000_000,
        },
        MAKER,
    )
    seeded.transition("pasteurisation_run", "run-1", "running", MAKER)
    with pytest.raises(ConflictError) as caught:
        seeded.transition("pasteurisation_run", "run-1", "completed", MAKER)
    assert caught.value.code == "pasteurisation_below_minimum"
    assert "divert" in str(caught.value)
    seeded.transition("pasteurisation_run", "run-1", "diverted", MAKER)
    seeded.create(
        "pasteurisation_run",
        "run-2",
        {
            "silo": "silo-1",
            "run_on": "2026-06-01",
            "method": "htst",
            "temperature_mdeg": 72_500,
            "hold_seconds": 15,
            "volume_ml": 4_000_000,
        },
        MAKER,
    )
    seeded.transition("pasteurisation_run", "run-2", "running", MAKER)
    done = seeded.transition("pasteurisation_run", "run-2", "completed", MAKER)
    assert done["status"] == "completed"


def test_culture_expiry_validation(seeded: Store) -> None:
    with pytest.raises(ValidationError) as caught:
        seeded.create(
            "starter_culture",
            "cult-1",
            {
                "name": "Mesophilic",
                "received_on": "2026-06-01",
                "expires_on": "2026-05-01",
                "doses": 10,
            },
            MAKER,
        )
    assert caught.value.code == "expiry_before_receipt"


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
