"""Packaging area: label spoilage, lot expiry, pallet totals, CLI."""

from __future__ import annotations

import pytest
from conftest import MAKER, Cli, make

from creamline.errors import ConflictError, ValidationError
from creamline.store import Store


def seed_run(store: Store, **overrides: object) -> None:
    values: dict[str, object] = {
        "product_name": "Cheddar 500g",
        "packed_on": "2026-09-05",
        "units": 100,
        "unit_weight_grams": 500,
        "shelf_life_days": 90,
    }
    values.update(overrides)
    make(store, "packaging_run", "pack-1", **values)


def seed_lot(store: Store, code: str = "lot-1", **overrides: object) -> None:
    if store.find("packaging_run", "pack-1") is None:
        seed_run(store)
    values: dict[str, object] = {
        "run": "pack-1",
        "product_name": "Cheddar 500g",
        "units": 100,
        "unit_weight_grams": 500,
        "packed_on": "2026-09-05",
        "expires_on": "2026-12-04",
        "unit_price_cents": 850,
    }
    values.update(overrides)
    make(store, "finished_lot", code, **values)


def test_label_spoilage_allowance(seeded: Store) -> None:
    seed_run(seeded)
    make(seeded, "label_batch", "labels-1", run="pack-1", label_count=105, printed_on="2026-09-05")
    with pytest.raises(ConflictError) as caught:
        make(
            seeded,
            "label_batch",
            "labels-2",
            run="pack-1",
            label_count=106,
            printed_on="2026-09-05",
        )
    assert caught.value.code == "label_overprint"


def test_lot_expiry_matches_shelf_life(seeded: Store) -> None:
    seed_run(seeded)
    with pytest.raises(ValidationError) as caught:
        seed_lot(seeded, expires_on="2026-12-25")
    assert caught.value.code == "lot_expiry_mismatch"
    assert "2026-12-04" in str(caught.value)
    seed_lot(seeded)
    with pytest.raises(ConflictError) as caught:
        seed_lot(seeded, "lot-2", units=101)
    assert caught.value.code == "lot_exceeds_run"


def test_pallet_totals(seeded: Store) -> None:
    seed_lot(seeded)
    make(seeded, "pallet", "pallet-1", lot="lot-1", location="cold-store A", units=60)
    with pytest.raises(ConflictError) as caught:
        make(seeded, "pallet", "pallet-2", lot="lot-1", location="cold-store B", units=41)
    assert caught.value.code == "pallet_exceeds_lot"
    make(seeded, "pallet", "pallet-2", lot="lot-1", location="cold-store B", units=40)


def test_packaging_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "packaging",
        "packaging-run",
        "add",
        "--code",
        "pack-1",
        "--product-name",
        "Cheddar 500g",
        "--packed-on",
        "2026-09-05",
        "--units",
        "100",
        "--unit-weight-grams",
        "500",
        "--shelf-life-days",
        "90",
        actor=MAKER,
    )
    cli_admin.ok(
        "packaging",
        "finished-lot",
        "add",
        "--code",
        "lot-1",
        "--run",
        "pack-1",
        "--product-name",
        "Cheddar 500g",
        "--units",
        "100",
        "--unit-weight-grams",
        "500",
        "--packed-on",
        "2026-09-05",
        "--expires-on",
        "2026-12-04",
        "--unit-price-cents",
        "850",
        actor=MAKER,
    )
    summary = cli_admin.ok("packaging", "summary", json_output=True).json()
    assert summary["available_units"] == 100
    assert summary["available_value_cents"] == 85_000
    expiring = cli_admin.ok(
        "packaging", "expiring-lots", "--within-days", "3650", json_output=True
    ).json()
    assert expiring["count"] == 1
    assert expiring["value_at_risk_cents"] == 85_000
