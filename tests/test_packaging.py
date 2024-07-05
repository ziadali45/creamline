"""Packaging area: label spoilage, lot expiry, pallet totals, CLI."""

from __future__ import annotations

from conftest import Cli, refuses, seed

from creamline.store import Store


def seed_run(store: Store, **overrides: object) -> None:
    seed(
        store,
        "packaging_run",
        "pack-1",
        {
            "product_name": "Cheddar 500g",
            "packed_on": "2026-09-05",
            "units": 100,
            "unit_weight_grams": 500,
            "shelf_life_days": 90,
        },
        overrides,
    )


def seed_lot(store: Store, code: str = "lot-1", **overrides: object) -> None:
    if store.find("packaging_run", "pack-1") is None:
        seed_run(store)
    seed(
        store,
        "finished_lot",
        code,
        {
            "run": "pack-1",
            "product_name": "Cheddar 500g",
            "units": 100,
            "unit_weight_grams": 500,
            "packed_on": "2026-09-05",
            "expires_on": "2026-12-04",
            "unit_price_cents": 850,
        },
        overrides,
    )


def test_label_spoilage_allowance(seeded: Store) -> None:
    seed_run(seeded)
    seeded.make("label_batch", "labels-1", run="pack-1", label_count=105, printed_on="2026-09-05")
    with refuses("label_overprint"):
        seeded.make(
            "label_batch",
            "labels-2",
            run="pack-1",
            label_count=106,
            printed_on="2026-09-05",
        )


def test_lot_expiry_matches_shelf_life(seeded: Store) -> None:
    seed_run(seeded)
    with refuses("lot_expiry_mismatch") as caught:
        seed_lot(seeded, expires_on="2026-12-25")
    assert "2026-12-04" in str(caught.value)
    seed_lot(seeded)
    with refuses("lot_exceeds_run"):
        seed_lot(seeded, "lot-2", units=101)


def test_pallet_totals(seeded: Store) -> None:
    seed_lot(seeded)
    seeded.make("pallet", "pallet-1", lot="lot-1", location="cold-store A", units=60)
    with refuses("pallet_exceeds_lot"):
        seeded.make("pallet", "pallet-2", lot="lot-1", location="cold-store B", units=41)
    seeded.make("pallet", "pallet-2", lot="lot-1", location="cold-store B", units=40)


def test_packaging_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "packaging",
        "packaging-run",
        "pack-1",
        product_name="Cheddar 500g",
        packed_on="2026-09-05",
        units="100",
        unit_weight_grams="500",
        shelf_life_days="90",
    )
    cli_admin.add(
        "packaging",
        "finished-lot",
        "lot-1",
        run="pack-1",
        product_name="Cheddar 500g",
        units="100",
        unit_weight_grams="500",
        packed_on="2026-09-05",
        expires_on="2026-12-04",
        unit_price_cents="850",
    )
    summary = cli_admin.json("packaging", "summary")
    assert summary["available_units"] == 100
    assert summary["available_value_cents"] == 85_000
    expiring = cli_admin.json("packaging", "expiring-lots", "--within-days", "3650")
    assert expiring["count"] == 1
    assert expiring["value_at_risk_cents"] == 85_000
