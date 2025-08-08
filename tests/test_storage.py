"""Storage area: silo balances, capacity/underflow, pasteurisation minima."""

from __future__ import annotations

from conftest import MAKER, QA, Cli, SeedStore, add_load, refuses, seeder
from test_intake import seed_load
from test_suppliers import seed_supplier

from creamline.store import Store


def seed_silo(store: Store, code: str = "silo-1", capacity: int = 10_000_000) -> None:
    store.create(
        "silo", code, {"name": code, "capacity_ml": capacity, "contents": "raw_milk"}, MAKER
    )


def ensure_silo(store: Store) -> None:
    """Seed the default silo once; prerequisite for dairy batches."""
    if store.find("silo", "silo-1") is None:
        seed_silo(store)


seed_transfer = seeder(
    "silo_transfer",
    {
        "to_silo": "silo-1",
        "intake": "load-001",
        "volume_ml": 1000,
        "transferred_on": "2026-06-01",
    },
)


seed_pasteurisation = seeder(
    "pasteurisation_run",
    {
        "silo": "silo-1",
        "run_on": "2026-06-01",
        "method": "htst",
        "temperature_mdeg": 72_500,
        "hold_seconds": 15,
        "volume_ml": 4_000_000,
    },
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
    with refuses("transfer_self"):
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
    storage_cli = cli_admin.group("storage")
    storage_cli.add("silo", "silo-1", name="Silo 1", capacity_ml="10000000", contents="raw_milk")
    summary = storage_cli.json("summary")
    assert summary["silos"][0]["utilisation_bp"] == 0
    expiring = storage_cli.json("expiring-inputs", within_days="30")
    assert expiring == {"starter_culture": [], "rennet_lot": []}
    bad = storage_cli.run(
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
    storage_cli = cli_admin.group("storage")
    from conftest import QA

    cli_admin.add("suppliers", "supplier", "hill-farm", name="Hill Farm")
    cli_admin.ok("suppliers", "supplier", "transition", "hill-farm", "active")
    add_load(cli_admin)
    cli_admin.ok("intake", "milk-intake", "transition", "load-001", "accepted", actor=QA)
    for code in ("silo-1", "silo-2"):
        storage_cli.add("silo", code, name=code, capacity_ml=10_000_000, contents="raw_milk")
    filled = storage_cli.json(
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
    moved = storage_cli.json(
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


seed_culture = seeder(
    "starter_culture",
    {
        "name": "Mesophilic MM100",
        "supplier_name": "Culture Co",
        "received_on": "2026-06-01",
        "expires_on": "2026-09-01",
        "doses": 10,
        "strain": "Lactococcus lactis",
    },
    code="culture-1",
)

seed_propagation = seeder(
    "culture_propagation",
    {
        "parent": "culture-1",
        "child_code": "culture-1a",
        "propagated_on": "2026-06-10",
        "doses_produced": 8,
        "child_expires_on": "2026-07-10",
    },
)


def test_culture_propagation_creates_child_and_lineage(seeded: SeedStore) -> None:
    seed_culture(seeded)
    seed_propagation(seeded, "prop-1")
    parent = seeded.get("starter_culture", "culture-1")
    child = seeded.get("starter_culture", "culture-1a")
    assert parent["doses"] == 9
    assert child["doses"] == 8
    assert child["strain"] == "Lactococcus lactis"
    assert child["status"] == "active"
    with refuses("child_code_taken"):
        seed_propagation(seeded, "prop-2")
    seed_propagation(
        seeded,
        "prop-2",
        parent="culture-1a",
        child_code="culture-1b",
        propagated_on="2026-06-20",
        child_expires_on="2026-07-20",
    )
    from creamline.domain_storage import culture_lineage

    lineage = culture_lineage(seeded, "culture-1b")
    assert lineage["ancestry"] == ["culture-1a", "culture-1"]
    assert lineage["generation"] == 2
    root = culture_lineage(seeded, "culture-1")
    assert root["descendants"] == ["culture-1a", "culture-1b"]
    seeded.move("culture_propagation", "prop-2", "void")
    assert seeded.get("starter_culture", "culture-1b")["status"] == "archived"


def test_propagation_refuses_expired_or_empty_parent(seeded: SeedStore) -> None:
    seed_culture(seeded, doses=1)
    with refuses("culture_expired"):
        seed_propagation(
            seeded, "prop-1", propagated_on="2026-09-02", child_expires_on="2026-10-01"
        )
    seed_propagation(seeded, "prop-1")
    assert seeded.get("starter_culture", "culture-1")["doses"] == 0
    with refuses("culture_no_doses"):
        seed_propagation(seeded, "prop-2", child_code="culture-1c")
