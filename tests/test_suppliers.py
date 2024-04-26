"""Supplier area: contract windows/overlap/pricing, slot overlaps, CLI."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import ADMIN, MAKER, Cli

from creamline.domain_suppliers import active_contract, price_cents_per_litre
from creamline.errors import ConflictError, TransitionError, ValidationError
from creamline.store import Store


def seed_supplier(store: Store, code: str = "hill-farm") -> None:
    store.create("supplier", code, {"name": "Hill Farm", "region": "north"}, MAKER)
    store.transition("supplier", code, "active", ADMIN)


def seed_contract(store: Store, code: str = "hill-2026", **overrides: object) -> None:
    values: dict[str, object] = {
        "supplier": "hill-farm",
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
        "base_price_cents_per_litre": 42,
        "base_fat_bp": 370,
        "base_protein_bp": 320,
        "fat_premium_bp": 10,
        "protein_premium_bp": 20,
    }
    values.update(overrides)
    store.create("contract", code, values, MAKER)  # type: ignore[arg-type]


def test_contract_approval_segregation(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_contract(seeded)
    with pytest.raises(TransitionError) as caught:
        seeded.transition("contract", "hill-2026", "approved", MAKER)
    assert caught.value.code == "segregation_of_duties"
    approved = seeded.transition("contract", "hill-2026", "approved", ADMIN)
    assert approved["status"] == "approved"


def test_contract_window_and_volume_refusals(seeded: Store) -> None:
    seed_supplier(seeded)
    with pytest.raises(ValidationError) as caught:
        seed_contract(seeded, "bad-window", starts_on="2026-12-31", ends_on="2026-01-01")
    assert caught.value.code == "contract_window"
    with pytest.raises(ValidationError) as caught:
        seed_contract(seeded, "bad-volume", min_volume_ml=2000, max_volume_ml=1000)
    assert caught.value.code == "contract_volume"


def test_contract_overlap_refused_for_approved(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    with pytest.raises(ConflictError) as caught:
        seed_contract(seeded, "hill-overlap", starts_on="2026-06-01", ends_on="2027-05-31")
    assert caught.value.code == "contract_overlap"
    # A non-overlapping successor is fine.
    seed_contract(seeded, "hill-2027", starts_on="2027-01-01", ends_on="2027-12-31")


def test_pricing_exact(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    contract = active_contract(seeded, "hill-farm", date(2026, 6, 1))
    assert contract is not None and contract["code"] == "hill-2026"
    assert active_contract(seeded, "hill-farm", date(2027, 6, 1)) is None
    # At base composition: base price. Fat +20bp at 10bp premium each
    # and protein +10bp at 20 = 400bp of 42c = 1.68c -> 2c half-up.
    assert price_cents_per_litre(contract, 370, 320) == 42
    assert price_cents_per_litre(contract, 390, 330) == 44
    # Below base: no penalty, floor is base.
    assert price_cents_per_litre(contract, 300, 300) == 42


def test_slot_overlap_and_window(seeded: Store) -> None:
    seed_supplier(seeded)
    seeded.create(
        "delivery_slot",
        "mon-am",
        {
            "supplier": "hill-farm",
            "weekday": "monday",
            "window_start": "05:00",
            "window_end": "07:00",
            "capacity_ml": 5000000,
        },
        MAKER,
    )
    with pytest.raises(ConflictError) as caught:
        seeded.create(
            "delivery_slot",
            "mon-mid",
            {
                "supplier": "hill-farm",
                "weekday": "monday",
                "window_start": "06:30",
                "window_end": "08:00",
            },
            MAKER,
        )
    assert caught.value.code == "slot_overlap"
    # Adjacent window and another weekday are fine.
    seeded.create(
        "delivery_slot",
        "mon-late",
        {
            "supplier": "hill-farm",
            "weekday": "monday",
            "window_start": "07:00",
            "window_end": "09:00",
        },
        MAKER,
    )
    with pytest.raises(ValidationError) as caught:
        seeded.create(
            "delivery_slot",
            "bad",
            {
                "supplier": "hill-farm",
                "weekday": "tuesday",
                "window_start": "09:00",
                "window_end": "09:00",
            },
            MAKER,
        )
    assert caught.value.code == "slot_window"
    with pytest.raises(ValidationError):
        seeded.create(
            "delivery_slot",
            "bad2",
            {
                "supplier": "hill-farm",
                "weekday": "tuesday",
                "window_start": "9am",
                "window_end": "10:00",
            },
            MAKER,
        )


def test_suppliers_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "suppliers",
        "supplier",
        "add",
        "--code",
        "hill-farm",
        "--name",
        "Hill Farm",
        "--region",
        "north",
        actor=MAKER,
    )
    cli_admin.ok("suppliers", "supplier", "transition", "hill-farm", "active")
    cli_admin.ok(
        "suppliers",
        "contract",
        "add",
        "--code",
        "hill-2026",
        "--supplier",
        "hill-farm",
        "--starts-on",
        "2026-01-01",
        "--ends-on",
        "2026-12-31",
        "--base-price-cents-per-litre",
        "42",
        "--fat-premium-bp",
        "10",
        "--protein-premium-bp",
        "20",
        actor=MAKER,
    )
    no_contract = cli_admin.run(
        "suppliers",
        "contract-price",
        "--supplier",
        "hill-farm",
        "--on",
        "2026-06-01",
        "--fat-bp",
        "390",
        "--protein-bp",
        "330",
    )
    assert no_contract.code == 2 and "no_contract" in no_contract.err
    cli_admin.ok("suppliers", "contract", "transition", "hill-2026", "approved")
    priced = cli_admin.ok(
        "suppliers",
        "contract-price",
        "--supplier",
        "hill-farm",
        "--on",
        "2026-06-01",
        "--fat-bp",
        "390",
        "--protein-bp",
        "330",
        json_output=True,
    ).json()
    assert priced["price_cents_per_litre"] == 44
    summary = cli_admin.ok("suppliers", "summary", json_output=True).json()
    assert summary["active_suppliers"] == ["hill-farm"]
    assert summary["contracts_by_status"]["approved"] == 1
    slots = cli_admin.ok("suppliers", "slots", json_output=True).json()
    assert slots["count"] == 0
