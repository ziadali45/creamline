"""Vat area: capacity, mass balance, step order, dosing, yield."""

from __future__ import annotations

from conftest import MAKER, QA, Cli, refuses, seed, seeder

from creamline.domain_vats import batch_yield, expected_cheese_grams
from creamline.store import Store

seed_batch = seeder(
    "vat_batch",
    {
        "vat": "vat-1",
        "cheese_style": "cheddar",
        "started_on": "2026-06-02",
        "milk_volume_ml": 4_000_000,
        "expected_yield_bp": 1000,
    },
)

seed_culture = seeder(
    "starter_culture",
    {"name": "Mesophilic", "received_on": "2026-05-01", "expires_on": "2026-12-01", "doses": 5},
    code="cult-1",
)


def seed_vat_batch(store: Store, **overrides: object) -> None:
    if store.find("cheese_vat", "vat-1") is None:
        store.create("cheese_vat", "vat-1", {"name": "Vat 1", "capacity_ml": 5_000_000}, MAKER)
    seed(
        store,
        "vat_batch",
        "batch-1",
        {
            "vat": "vat-1",
            "cheese_style": "cheddar",
            "started_on": "2026-06-02",
            "milk_volume_ml": 4_000_000,
            "milk_fat_bp": 390,
            "milk_protein_bp": 330,
            "expected_yield_bp": 1000,
        },
        overrides,
    )


def seed_completed_batch(store: Store, code: str = "batch-1", **overrides: object) -> None:
    """One completed batch: vat ensured, seeded, walked through the flow."""
    if store.find("cheese_vat", "vat-1") is None:
        store.create("cheese_vat", "vat-1", {"name": "Vat 1", "capacity_ml": 5_000_000}, MAKER)
    seed_batch(store, code, **overrides)
    for target in ("filling", "ripening", "cutting", "cooking", "draining", "completed"):
        store.transition("vat_batch", code, target, MAKER)


seed_dose = seeder(
    "culture_dose", {"batch": "batch-1", "culture": "cult-1", "doses": 2, "dosed_on": "2026-06-02"}
)


def test_vat_capacity_and_mass_balance(seeded: Store) -> None:
    with refuses("vat_capacity"):
        seed_vat_batch(seeded, milk_volume_ml=6_000_000)
    seed_vat_batch(seeded)
    with refuses("mass_balance"):
        seeded.update("vat_batch", "batch-1", actual_cheese_grams=500_000, whey_ml=3_600_000)


def test_yield_arithmetic(seeded: Store) -> None:
    seed_vat_batch(seeded)
    batch = seeded.get("vat_batch", "batch-1")
    assert expected_cheese_grams(batch) == 400_000
    seeded.update("vat_batch", "batch-1", actual_cheese_grams=420_000, whey_ml=3_500_000)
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
        seeded.make("make_step", "step-dupe", sheet="sheet-1", step_name="cut", sequence=3)


def test_culture_dosing_decrements_and_guards(seeded: Store) -> None:
    seed_vat_batch(seeded)
    seed_culture(seeded)
    seed_dose(seeded, "dose-1")
    assert seeded.get("starter_culture", "cult-1")["doses"] == 3
    with refuses("culture_doses_short"):
        seed_dose(seeded, "dose-2", doses=4)
    with refuses("culture_expired"):
        seed_dose(seeded, "dose-3", doses=1, dosed_on="2027-01-15")
    assert seeded.get("starter_culture", "cult-1")["doses"] == 3


def test_vats_cli(cli_admin: Cli) -> None:
    vats_cli = cli_admin.group("vats")
    vats_cli.add("cheese-vat", "vat-1", name="Vat 1", capacity_ml="5000000")
    vats_cli.add(
        "vat-batch",
        "batch-1",
        vat="vat-1",
        cheese_style="cheddar",
        started_on="2026-06-02",
        milk_volume_ml="4000000",
        expected_yield_bp="1000",
    )
    result = vats_cli.json("yield", "batch-1")
    assert result["expected_cheese_grams"] == 400_000
    summary = vats_cli.json("summary")
    assert summary["batches_by_status"]["planned"] == 1
    vats_cli.add("make-sheet", "sheet-1", batch="batch-1", maker=MAKER)
    steps = vats_cli.json("steps", "sheet-1")
    assert steps["total"] == 0
    assert QA  # fixture actors exist for verification flows


def complete_batch(seeded: Store, code: str, actual: int, whey: int) -> None:
    seeded.update("vat_batch", code, actual_cheese_grams=actual, whey_ml=whey)
    for target in ("filling", "ripening", "cutting", "cooking", "draining", "completed"):
        seeded.move("vat_batch", code, target)


def test_yield_variance_by_style_and_worst_batch(seeded: Store) -> None:
    seed_vat_batch(seeded)  # cheddar, 4.0M ml, expected 1000 bp -> 400 kg
    complete_batch(seeded, "batch-1", 420_000, 3_500_000)
    seed_batch(
        seeded,
        "batch-2",
        cheese_style="brie",
        started_on="2026-06-05",
        milk_volume_ml=2_000_000,
        expected_yield_bp=1200,
    )
    complete_batch(seeded, "batch-2", 216_000, 1_700_000)  # expected 240 kg
    seed_batch(seeded, "batch-3", started_on="2026-07-01")
    complete_batch(seeded, "batch-3", 400_000, 3_500_000)
    from creamline.domain_vats import yield_variance

    report = yield_variance(seeded, "2026-06")
    assert report["completed_batches"] == 2
    assert report["expected_grams"] == 640_000
    assert report["actual_grams"] == 636_000
    assert report["variance_bp"] == -63  # -4000/640000 bp, half-up
    by_style = report["by_style"]
    assert by_style["cheddar"]["variance_bp"] == 500  # type: ignore[index]
    assert by_style["brie"]["variance_bp"] == -1000  # type: ignore[index]
    assert report["worst_batch"]["batch"] == "batch-2"  # type: ignore[index]
    with refuses("invalid_period"):
        yield_variance(seeded, "2026/06")
