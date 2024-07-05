"""Moulding area: mass reconciliation, press order, brine rules."""

from __future__ import annotations

from conftest import MAKER, Cli, SeedStore, refuses, seed
from test_vats import seed_vat_batch

from creamline.store import Store


def seed_run(store: Store, **overrides: object) -> None:
    if store.find("vat_batch", "batch-1") is None:
        seed_vat_batch(store)
        store.update(
            "vat_batch",
            "batch-1",
            {"actual_cheese_grams": 420_000, "whey_ml": 3_500_000},
            MAKER,
        )
    seed(
        store,
        "moulding_run",
        "run-1",
        {
            "batch": "batch-1",
            "moulded_on": "2026-06-03",
            "mould_count": 42,
            "wheel_weight_grams": 10_000,
            "total_grams": 420_000,
        },
        overrides,
    )


def seed_brine(store: Store, **overrides: object) -> None:
    seed(
        store,
        "brine_batch",
        "brine-a",
        {
            "name": "Brine A",
            "concentration_bp": 2000,
            "volume_ml": 2_000_000,
            "made_on": "2026-06-01",
            "max_reuses": 2,
        },
        overrides,
    )


def seed_immersion(seeded: SeedStore, code: str, **overrides: object) -> None:
    seed(
        seeded,
        "brine_immersion",
        code,
        {
            "brine": "brine-a",
            "run": "run-1",
            "wheel_count": 10,
            "immersed_on": "2026-06-04",
            "planned_hours": 24,
        },
        overrides,
    )


def test_mass_reconciliation(seeded: Store) -> None:
    with refuses("moulding_mass_mismatch"):
        seed_run(seeded, total_grams=300_000)
    with refuses("moulding_exceeds_batch"):
        seed_run(seeded, mould_count=50, total_grams=500_000)
    seed_run(seeded, total_grams=419_000)  # within trim tolerance


def test_press_cycle_order(seeded: Store) -> None:
    seed_run(seeded)
    for sequence, pressure in ((1, 20), (2, 60), (3, 120)):
        seeded.make(
            "press_cycle",
            f"press-{sequence}",
            run="run-1",
            sequence=sequence,
            pressure_kpa=pressure,
            minutes=60,
        )
    with refuses("sequence_out_of_order"):
        seeded.transition("press_cycle", "press-2", "done", MAKER)
    seeded.transition("press_cycle", "press-1", "done", MAKER)
    seeded.transition("press_cycle", "press-2", "done", MAKER)
    assert seeded.transition("press_cycle", "press-3", "done", MAKER)["status"] == "done"


def test_brine_immersion_rules(seeded: Store) -> None:
    seed_run(seeded)
    seed_brine(seeded)
    seed_immersion(seeded, "imm-1", wheel_count=42, planned_hours=48)
    assert seeded.get("brine_batch", "brine-a")["reuse_count"] == 1
    with refuses("removal_date_required"):
        seeded.transition("brine_immersion", "imm-1", "removed", MAKER)
    seeded.update("brine_immersion", "imm-1", {"removed_on": "2026-06-06"}, MAKER)
    removed = seeded.transition("brine_immersion", "imm-1", "removed", MAKER)
    assert removed["status"] == "removed"
    with refuses("immersion_exceeds_run"):
        seed_immersion(seeded, "imm-2", wheel_count=100, immersed_on="2026-06-05")


def test_brine_band_and_reuse_limit(seeded: Store) -> None:
    seed_run(seeded)
    seed_brine(seeded, concentration_bp=1200)
    with refuses("brine_concentration"):
        seed_immersion(seeded, "imm-1")
    seeded.update("brine_batch", "brine-a", {"concentration_bp": 2100}, MAKER)
    for index in (1, 2):
        seed_immersion(seeded, f"imm-{index}")
    with refuses("brine_spent"):
        seed_immersion(seeded, "imm-3", immersed_on="2026-06-05")


def test_moulding_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "moulding",
        "brine-batch",
        "brine-a",
        name="Brine A",
        concentration_bp="2000",
        volume_ml="2000000",
        made_on="2026-06-01",
    )
    check = cli_admin.json("moulding", "brine-check", "brine-a")
    assert check["fit"] is True and check["reuses_left"] == 20
    summary = cli_admin.json("moulding", "summary")
    assert summary["wheels_moulded"] == 0
    due = cli_admin.json("moulding", "immersions-due", "--on", "2026-06-10")
    assert due["count"] == 0
