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
    packaging_cli = cli_admin.group("packaging")
    packaging_cli.add(
        "packaging-run",
        "pack-1",
        product_name="Cheddar 500g",
        packed_on="2026-09-05",
        units="100",
        unit_weight_grams="500",
        shelf_life_days="90",
    )
    packaging_cli.add(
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
    summary = packaging_cli.json("summary")
    assert summary["available_units"] == 100
    assert summary["available_value_cents"] == 85_000
    expiring = packaging_cli.json("expiring-lots", "--within-days", "3650")
    assert expiring["count"] == 1
    assert expiring["value_at_risk_cents"] == 85_000


def test_pallet_movement_moves_and_void_reverses(seeded: Store) -> None:
    seed_lot(seeded, "lot-1", units=100)
    seeded.make("pallet", "pallet-1", lot="lot-1", location="cold-store-a", units=60)
    seeded.make("pallet", "pallet-2", lot="lot-1", location="cold-store-a", units=40)
    with refuses("pallet_not_at_location"):
        seeded.make(
            "pallet_movement",
            "move-0",
            pallet="pallet-1",
            from_location="cold-store-b",
            to_location="dispatch",
            moved_on="2026-06-10",
        )
    seeded.make(
        "pallet_movement",
        "move-1",
        pallet="pallet-1",
        from_location="cold-store-a",
        to_location="dispatch",
        moved_on="2026-06-10",
        reason="order picking",
    )
    assert seeded.get("pallet", "pallet-1")["location"] == "dispatch"
    from creamline.domain_packaging import pallet_locations

    locations = pallet_locations(seeded)
    assert locations["locations"] == {
        "cold-store-a": {"pallets": 1, "units": 40},
        "dispatch": {"pallets": 1, "units": 60},
    }
    assert locations["total_units"] == 100
    seeded.move("pallet_movement", "move-1", "void")
    assert seeded.get("pallet", "pallet-1")["location"] == "cold-store-a"
    seeded.move("pallet", "pallet-2", "shipped")
    with refuses("pallet_not_stored"):
        seeded.make(
            "pallet_movement",
            "move-2",
            pallet="pallet-2",
            from_location="cold-store-a",
            to_location="dispatch",
            moved_on="2026-06-11",
        )


def test_label_reprints_bounded_by_original_batch(seeded: Store) -> None:
    seed_run(seeded)
    seeded.make(
        "label_batch",
        "labels-1",
        run="pack-1",
        label_count=105,
        printed_on="2026-09-05",
    )
    with refuses("reprint_before_print"):
        seeded.make(
            "label_reprint",
            "reprint-0",
            label_batch="labels-1",
            units=5,
            reason="damaged",
            reprinted_on="2026-09-04",
        )
    seeded.make(
        "label_reprint",
        "reprint-1",
        label_batch="labels-1",
        units=12,
        reason="damaged",
        reprinted_on="2026-09-06",
    )
    seeded.make(
        "label_reprint",
        "reprint-2",
        label_batch="labels-1",
        units=3,
        reason="misprinted",
        reprinted_on="2026-09-07",
    )
    with refuses("label_reprint_exceeds_batch"):
        seeded.make(
            "label_reprint",
            "reprint-3",
            label_batch="labels-1",
            units=91,
            reason="lost",
            reprinted_on="2026-09-08",
        )
    from creamline.domain_packaging import label_reprints

    result = label_reprints(seeded)
    assert result["total_reprinted_units"] == 15
    assert result["by_reason"] == {"damaged": 12, "misprinted": 3}
    batch = result["batches"][0]  # type: ignore[index]
    assert batch["original_labels"] == 105
    assert batch["reprinted_units"] == 15
    assert batch["reprints"] == 2
    assert batch["reprint_bp"] == 1429
    assert batch["headroom_units"] == 90
    # Voiding a reprint frees headroom and leaves the report.
    seeded.move("label_reprint", "reprint-2", "void")
    result = label_reprints(seeded)
    assert result["total_reprinted_units"] == 12
    assert result["by_reason"] == {"damaged": 12}
    seeded.move("label_batch", "labels-1", "void")
    with refuses("label_batch_void"):
        seeded.make(
            "label_reprint",
            "reprint-4",
            label_batch="labels-1",
            units=1,
            reason="damaged",
            reprinted_on="2026-09-09",
        )
