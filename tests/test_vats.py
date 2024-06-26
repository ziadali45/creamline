"""Vat area: capacity, mass balance, step order, dosing, yield."""

from __future__ import annotations

from conftest import MAKER, QA, Cli, make, refuses

from creamline.domain_vats import batch_yield, expected_cheese_grams
from creamline.store import Store


def seed_vat_batch(store: Store, **overrides: object) -> None:
    if store.find("cheese_vat", "vat-1") is None:
        store.create("cheese_vat", "vat-1", {"name": "Vat 1", "capacity_ml": 5_000_000}, MAKER)
    values: dict[str, object] = {
        "vat": "vat-1",
        "cheese_style": "cheddar",
        "started_on": "2026-06-02",
        "milk_volume_ml": 4_000_000,
        "milk_fat_bp": 390,
        "milk_protein_bp": 330,
        "expected_yield_bp": 1000,
    }
    values.update(overrides)
    store.create("vat_batch", "batch-1", values, MAKER)  # type: ignore[arg-type]


def test_vat_capacity_and_mass_balance(seeded: Store) -> None:
    with refuses("vat_capacity"):
        seed_vat_batch(seeded, milk_volume_ml=6_000_000)
    seed_vat_batch(seeded)
    with refuses("mass_balance"):
        seeded.update(
            "vat_batch",
            "batch-1",
            {"actual_cheese_grams": 500_000, "whey_ml": 3_600_000},
            MAKER,
        )


def test_yield_arithmetic(seeded: Store) -> None:
    seed_vat_batch(seeded)
    batch = seeded.get("vat_batch", "batch-1")
    assert expected_cheese_grams(batch) == 400_000
    seeded.update(
        "vat_batch",
        "batch-1",
        {"actual_cheese_grams": 420_000, "whey_ml": 3_500_000},
        MAKER,
    )
    result = batch_yield(seeded.get("vat_batch", "batch-1"))
    assert result["actual_yield_bp"] == 1050
    assert result["variance_bp"] == 500  # 5% over expected


def test_step_ordering(seeded: Store) -> None:
    seed_vat_batch(seeded)
    seeded.create("make_sheet", "sheet-1", {"batch": "batch-1", "maker": MAKER}, MAKER)
    for sequence, name in ((1, "fill"), (2, "culture"), (3, "rennet")):
        seeded.create(
            "make_step",
            f"step-{sequence}",
            {"sheet": "sheet-1", "step_name": name, "sequence": sequence, "planned_minutes": 30},
            MAKER,
        )
    with refuses("sequence_out_of_order"):
        seeded.transition("make_step", "step-3", "done", MAKER)
    seeded.transition("make_step", "step-1", "done", MAKER)
    seeded.transition("make_step", "step-2", "skipped", MAKER)
    done = seeded.transition("make_step", "step-3", "done", MAKER)
    assert done["status"] == "done"
    with refuses("sequence_duplicate"):
        make(seeded, "make_step", "step-dupe", sheet="sheet-1", step_name="cut", sequence=3)


def test_culture_dosing_decrements_and_guards(seeded: Store) -> None:
    seed_vat_batch(seeded)
    make(
        seeded,
        "starter_culture",
        "cult-1",
        name="Mesophilic",
        received_on="2026-05-01",
        expires_on="2026-12-01",
        doses=5,
    )
    make(
        seeded,
        "culture_dose",
        "dose-1",
        batch="batch-1",
        culture="cult-1",
        doses=2,
        dosed_on="2026-06-02",
    )
    assert seeded.get("starter_culture", "cult-1")["doses"] == 3
    with refuses("culture_doses_short"):
        make(
            seeded,
            "culture_dose",
            "dose-2",
            batch="batch-1",
            culture="cult-1",
            doses=4,
            dosed_on="2026-06-02",
        )
    with refuses("culture_expired"):
        make(
            seeded,
            "culture_dose",
            "dose-3",
            batch="batch-1",
            culture="cult-1",
            doses=1,
            dosed_on="2027-01-15",
        )
    assert seeded.get("starter_culture", "cult-1")["doses"] == 3


def test_vats_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "vats",
        "cheese-vat",
        "add",
        "--code",
        "vat-1",
        "--name",
        "Vat 1",
        "--capacity-ml",
        "5000000",
        actor=MAKER,
    )
    cli_admin.ok(
        "vats",
        "vat-batch",
        "add",
        "--code",
        "batch-1",
        "--vat",
        "vat-1",
        "--cheese-style",
        "cheddar",
        "--started-on",
        "2026-06-02",
        "--milk-volume-ml",
        "4000000",
        "--expected-yield-bp",
        "1000",
        actor=MAKER,
    )
    result = cli_admin.ok("vats", "yield", "batch-1", json_output=True).json()
    assert result["expected_cheese_grams"] == 400_000
    summary = cli_admin.ok("vats", "summary", json_output=True).json()
    assert summary["batches_by_status"]["planned"] == 1
    cli_admin.ok(
        "vats",
        "make-sheet",
        "add",
        "--code",
        "sheet-1",
        "--batch",
        "batch-1",
        "--maker",
        MAKER,
        actor=MAKER,
    )
    steps = cli_admin.ok("vats", "steps", "sheet-1", json_output=True).json()
    assert steps["total"] == 0
    assert QA  # fixture actors exist for verification flows
