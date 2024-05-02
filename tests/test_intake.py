"""Intake area: acceptance limits, rejection notice, valuation, CLI."""

from __future__ import annotations

import pytest
from conftest import ADMIN, MAKER, QA, Cli
from test_suppliers import seed_contract, seed_supplier

from creamline.domain_intake import acceptance_failures, load_value_cents
from creamline.errors import ConflictError, TransitionError
from creamline.store import Store


def seed_load(store: Store, code: str = "load-001", **overrides: object) -> None:
    values: dict[str, object] = {
        "supplier": "hill-farm",
        "received_on": "2026-06-01",
        "volume_ml": 4_200_000,
        "temperature_mdeg": 4200,
        "fat_bp": 390,
        "protein_bp": 330,
        "somatic_cell_count": 180_000,
        "bacterial_count": 40_000,
        "antibiotic": "negative",
    }
    values.update(overrides)
    store.create("milk_intake", code, values, MAKER)  # type: ignore[arg-type]


def test_accept_happy_path_and_value(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    seed_load(seeded)
    assert acceptance_failures(seeded, seeded.get("milk_intake", "load-001")) == []
    accepted = seeded.transition("milk_intake", "load-001", "accepted", QA)
    assert accepted["status"] == "accepted"
    value = load_value_cents(seeded, accepted)
    # 4200 litres at 44c (42 base + premiums) = 184800 cents exact.
    assert value["price_cents_per_litre"] == 44
    assert value["value_cents"] == 184_800


def test_acceptance_names_every_failure(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(
        seeded,
        "load-bad",
        temperature_mdeg=9100,
        antibiotic="positive",
        somatic_cell_count=900_000,
        bacterial_count=500_000,
        fat_bp=0,
    )
    with pytest.raises(ConflictError) as caught:
        seeded.transition("milk_intake", "load-bad", "accepted", QA)
    message = str(caught.value)
    assert caught.value.code == "intake_not_acceptable"
    for fragment in ("temperature", "antibiotic", "somatic", "bacterial", "fat"):
        assert fragment in message


def test_inactive_supplier_cannot_be_accepted(seeded: Store) -> None:
    seeded.create("supplier", "new-farm", {"name": "New Farm"}, MAKER)
    seed_load(seeded, "load-new", supplier="new-farm")
    failures = acceptance_failures(seeded, seeded.get("milk_intake", "load-new"))
    assert any("not active" in failure for failure in failures)


def test_rejection_requires_notice(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded, "load-hot", temperature_mdeg=12000)
    with pytest.raises(ConflictError) as caught:
        seeded.transition("milk_intake", "load-hot", "rejected", QA)
    assert caught.value.code == "rejection_notice_required"
    seeded.create(
        "rejection_notice",
        "rej-1",
        {
            "intake": "load-hot",
            "reason": "temperature 12.0 C on arrival",
            "notified_on": "2026-06-01",
            "disposition": "returned",
        },
        QA,
    )
    rejected = seeded.transition("milk_intake", "load-hot", "rejected", QA)
    assert rejected["status"] == "rejected"


def test_intake_test_verification_segregation(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded)
    seeded.create(
        "intake_test",
        "t-fat",
        {
            "intake": "load-001",
            "tested_on": "2026-06-01",
            "test_type": "fat",
            "result_value": 390,
            "unit": "bp",
            "passed": 1,
        },
        MAKER,
    )
    with pytest.raises(TransitionError) as caught:
        seeded.transition("intake_test", "t-fat", "verified", MAKER)
    assert caught.value.code == "segregation_of_duties"
    verified = seeded.transition("intake_test", "t-fat", "verified", QA)
    assert verified["status"] == "verified"


def test_intake_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "suppliers",
        "supplier",
        "add",
        "--code",
        "hill-farm",
        "--name",
        "Hill Farm",
        actor=MAKER,
    )
    cli_admin.ok("suppliers", "supplier", "transition", "hill-farm", "active")
    cli_admin.ok(
        "intake",
        "milk-intake",
        "add",
        "--code",
        "load-001",
        "--supplier",
        "hill-farm",
        "--received-on",
        "2026-06-01",
        "--volume-ml",
        "4200000",
        "--temperature-mdeg",
        "4200",
        "--fat-bp",
        "390",
        "--protein-bp",
        "330",
        "--somatic-cell-count",
        "180000",
        "--bacterial-count",
        "40000",
        "--antibiotic",
        "negative",
        actor=MAKER,
    )
    accepted = cli_admin.ok("intake", "accept", "load-001", actor=QA)
    assert "status: accepted" in accepted.out
    summary = cli_admin.ok("intake", "summary", json_output=True).json()
    assert summary["accepted_volume_ml"] == 4_200_000
    assert summary["weighted_fat_bp"] == 390
    quality = cli_admin.ok("intake", "quality-report", json_output=True).json()
    assert quality["flagged_count"] == 0
    assert quality["limits"]["max_temperature_mdeg"] == 6000
