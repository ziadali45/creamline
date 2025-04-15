"""Supplier area: contract windows/overlap/pricing, slot overlaps, CLI."""

from __future__ import annotations

from datetime import date

from conftest import (
    ADMIN,
    MAKER,
    QA,
    Cli,
    SeedStore,
    add_active_supplier,
    refuses,
    seed_rejection_notice,
    seeder,
)

from creamline.domain_suppliers import active_contract, price_cents_per_litre
from creamline.store import Store


def seed_supplier(store: Store, code: str = "hill-farm") -> None:
    store.create("supplier", code, {"name": "Hill Farm", "region": "north"}, MAKER)
    store.transition("supplier", code, "active", ADMIN)


_seed_contract = seeder(
    "contract",
    {
        "supplier": "hill-farm",
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
        "base_price_cents_per_litre": 42,
        "base_fat_bp": 370,
        "base_protein_bp": 320,
        "fat_premium_bp": 10,
        "protein_premium_bp": 20,
    },
    code="hill-2026",
)


def seed_contract(store: Store, code: str | None = None, **overrides: object) -> None:
    """Seed a contract, ensuring its supplier exists and is active."""
    supplier = str(overrides.get("supplier", "hill-farm"))
    if store.find("supplier", supplier) is None:
        seed_supplier(store, supplier)
    _seed_contract(store, code, **overrides)


seed_slot = seeder(
    "delivery_slot",
    {
        "supplier": "hill-farm",
        "weekday": "monday",
        "window_start": "05:00",
        "window_end": "07:00",
    },
)


def test_contract_approval_segregation(seeded: Store) -> None:
    seed_contract(seeded)
    with refuses("segregation_of_duties"):
        seeded.transition("contract", "hill-2026", "approved", MAKER)
    approved = seeded.transition("contract", "hill-2026", "approved", ADMIN)
    assert approved["status"] == "approved"


def test_contract_window_and_volume_refusals(seeded: Store) -> None:
    seed_supplier(seeded)
    with refuses("contract_window"):
        seed_contract(seeded, "bad-window", starts_on="2026-12-31", ends_on="2026-01-01")
    with refuses("contract_volume"):
        seed_contract(seeded, "bad-volume", min_volume_ml=2000, max_volume_ml=1000)


def test_contract_overlap_refused_for_approved(seeded: Store) -> None:
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    with refuses("contract_overlap"):
        seed_contract(seeded, "hill-overlap", starts_on="2026-06-01", ends_on="2027-05-31")
    # A non-overlapping successor is fine.
    seed_contract(seeded, "hill-2027", starts_on="2027-01-01", ends_on="2027-12-31")


def test_pricing_exact(seeded: Store) -> None:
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
    seed_slot(seeded, "mon-am", capacity_ml=5_000_000)
    with refuses("slot_overlap"):
        seed_slot(seeded, "mon-mid", window_start="06:30", window_end="08:00")
    # Adjacent window and another weekday are fine.
    seed_slot(seeded, "mon-late", window_start="07:00", window_end="09:00")
    with refuses("slot_window"):
        seed_slot(seeded, "bad", weekday="tuesday", window_start="09:00", window_end="09:00")
    with refuses("invalid_time"):
        seed_slot(seeded, "bad2", weekday="tuesday", window_start="9am", window_end="10:00")


def test_suppliers_cli(cli_admin: Cli) -> None:
    suppliers_cli = cli_admin.group("suppliers")
    add_active_supplier(cli_admin)
    suppliers_cli.add(
        "contract",
        "hill-2026",
        supplier="hill-farm",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        base_price_cents_per_litre="42",
        fat_premium_bp="10",
        protein_premium_bp="20",
    )
    price_args = (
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
    no_contract = cli_admin.run(*price_args)
    assert no_contract.code == 2 and "no_contract" in no_contract.err
    suppliers_cli.ok("contract", "transition", "hill-2026", "approved")
    priced = cli_admin.json(*price_args)
    assert priced["price_cents_per_litre"] == 44
    summary = suppliers_cli.json("summary")
    assert summary["active_suppliers"] == ["hill-farm"]
    assert summary["contracts_by_status"]["approved"] == 1
    assert suppliers_cli.json("slots")["count"] == 0


def test_supplier_scorecard_quality_by_period(seeded: SeedStore) -> None:
    seed_supplier(seeded)
    from test_intake import seed_load

    seed_load(seeded, "load-1")
    seeded.transition("milk_intake", "load-1", "accepted", QA)
    seed_load(
        seeded,
        "load-2",
        received_on="2026-06-15",
        volume_ml=2_000_000,
        fat_bp=410,
        somatic_cell_count=390_000,
    )
    seeded.transition("milk_intake", "load-2", "accepted", QA)
    seed_load(seeded, "load-3", received_on="2026-06-20", antibiotic="positive")
    seed_rejection_notice(
        seeded,
        "notice-1",
        intake="load-3",
        notified_on="2026-06-20",
        reason="antibiotic positive",
        disposition="held",
    )
    seeded.transition("milk_intake", "load-3", "rejected", QA)
    from creamline.domain_suppliers import supplier_scorecard

    card = supplier_scorecard(seeded, "2026-06")
    assert card["count"] == 1
    row = card["suppliers"][0]  # type: ignore[index]
    assert row["loads"] == 3
    assert row["rejected_loads"] == 1
    assert row["rejection_bp"] == 10_000 // 3
    assert row["antibiotic_positives"] == 1
    assert row["worst_somatic_cell_count"] == 390_000
    # Weighted fat: (4.2M x 390 + 2.0M x 410) / 6.2M
    assert row["weighted_fat_bp"] == (4_200_000 * 390 + 2_000_000 * 410) // 6_200_000
    assert supplier_scorecard(seeded, "2026-07")["count"] == 0
