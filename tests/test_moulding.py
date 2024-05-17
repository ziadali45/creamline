"""Moulding area: mass reconciliation, press order, brine rules."""

from __future__ import annotations

import pytest
from conftest import MAKER, Cli
from test_vats import seed_vat_batch

from creamline.errors import ConflictError, ValidationError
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
    values: dict[str, object] = {
        "batch": "batch-1",
        "moulded_on": "2026-06-03",
        "mould_count": 42,
        "wheel_weight_grams": 10_000,
        "total_grams": 420_000,
    }
    values.update(overrides)
    store.create("moulding_run", "run-1", values, MAKER)  # type: ignore[arg-type]


def seed_brine(store: Store, **overrides: object) -> None:
    values: dict[str, object] = {
        "name": "Brine A",
        "concentration_bp": 2000,
        "volume_ml": 2_000_000,
        "made_on": "2026-06-01",
        "max_reuses": 2,
    }
    values.update(overrides)
    store.create("brine_batch", "brine-a", values, MAKER)  # type: ignore[arg-type]


def test_mass_reconciliation(seeded: Store) -> None:
    with pytest.raises(ValidationError) as caught:
        seed_run(seeded, total_grams=300_000)
    assert caught.value.code == "moulding_mass_mismatch"
    with pytest.raises(ConflictError) as caught:
        seed_run(seeded, mould_count=50, total_grams=500_000)
    assert caught.value.code == "moulding_exceeds_batch"
    seed_run(seeded, total_grams=419_000)  # within trim tolerance


def test_press_cycle_order(seeded: Store) -> None:
    seed_run(seeded)
    for sequence, pressure in ((1, 20), (2, 60), (3, 120)):
        seeded.create(
            "press_cycle",
            f"press-{sequence}",
            {"run": "run-1", "sequence": sequence, "pressure_kpa": pressure, "minutes": 60},
            MAKER,
        )
    with pytest.raises(ConflictError) as caught:
        seeded.transition("press_cycle", "press-2", "done", MAKER)
    assert caught.value.code == "sequence_out_of_order"
    seeded.transition("press_cycle", "press-1", "done", MAKER)
    seeded.transition("press_cycle", "press-2", "done", MAKER)
    assert seeded.transition("press_cycle", "press-3", "done", MAKER)["status"] == "done"


def test_brine_immersion_rules(seeded: Store) -> None:
    seed_run(seeded)
    seed_brine(seeded)
    seeded.create(
        "brine_immersion",
        "imm-1",
        {
            "brine": "brine-a",
            "run": "run-1",
            "wheel_count": 42,
            "immersed_on": "2026-06-04",
            "planned_hours": 48,
        },
        MAKER,
    )
    assert seeded.get("brine_batch", "brine-a")["reuse_count"] == 1
    with pytest.raises(ConflictError) as caught:
        seeded.transition("brine_immersion", "imm-1", "removed", MAKER)
    assert caught.value.code == "removal_date_required"
    seeded.update("brine_immersion", "imm-1", {"removed_on": "2026-06-06"}, MAKER)
    removed = seeded.transition("brine_immersion", "imm-1", "removed", MAKER)
    assert removed["status"] == "removed"
    with pytest.raises(ConflictError) as caught:
        seeded.create(
            "brine_immersion",
            "imm-2",
            {
                "brine": "brine-a",
                "run": "run-1",
                "wheel_count": 100,
                "immersed_on": "2026-06-05",
                "planned_hours": 24,
            },
            MAKER,
        )
    assert caught.value.code == "immersion_exceeds_run"


def test_brine_band_and_reuse_limit(seeded: Store) -> None:
    seed_run(seeded)
    seed_brine(seeded, concentration_bp=1200)
    with pytest.raises(ConflictError) as caught:
        seeded.create(
            "brine_immersion",
            "imm-1",
            {
                "brine": "brine-a",
                "run": "run-1",
                "wheel_count": 10,
                "immersed_on": "2026-06-04",
                "planned_hours": 24,
            },
            MAKER,
        )
    assert caught.value.code == "brine_concentration"
    seeded.update("brine_batch", "brine-a", {"concentration_bp": 2100}, MAKER)
    for index in (1, 2):
        seeded.create(
            "brine_immersion",
            f"imm-{index}",
            {
                "brine": "brine-a",
                "run": "run-1",
                "wheel_count": 10,
                "immersed_on": "2026-06-04",
                "planned_hours": 24,
            },
            MAKER,
        )
    with pytest.raises(ConflictError) as caught:
        seeded.create(
            "brine_immersion",
            "imm-3",
            {
                "brine": "brine-a",
                "run": "run-1",
                "wheel_count": 10,
                "immersed_on": "2026-06-05",
                "planned_hours": 24,
            },
            MAKER,
        )
    assert caught.value.code == "brine_spent"


def test_moulding_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "moulding",
        "brine-batch",
        "add",
        "--code",
        "brine-a",
        "--name",
        "Brine A",
        "--concentration-bp",
        "2000",
        "--volume-ml",
        "2000000",
        "--made-on",
        "2026-06-01",
        actor=MAKER,
    )
    check = cli_admin.ok("moulding", "brine-check", "brine-a", json_output=True).json()
    assert check["fit"] is True and check["reuses_left"] == 20
    summary = cli_admin.ok("moulding", "summary", json_output=True).json()
    assert summary["wheels_moulded"] == 0
    due = cli_admin.ok("moulding", "immersions-due", "--on", "2026-06-10", json_output=True).json()
    assert due["count"] == 0
