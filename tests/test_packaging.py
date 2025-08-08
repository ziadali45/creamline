"""Packaging area: label spoilage, lot expiry, pallet totals, CLI."""

from __future__ import annotations

from conftest import Cli, refuses, seeder

from creamline.store import Store

seed_run = seeder(
    "packaging_run",
    {
        "product_name": "Cheddar 500g",
        "packed_on": "2026-09-05",
        "units": 100,
        "unit_weight_grams": 500,
        "shelf_life_days": 90,
    },
    code="pack-1",
)


def ensure_packaging_run(store: Store) -> None:
    """Seed the default packaging run once; prerequisite for lots."""
    if store.find("packaging_run", "pack-1") is None:
        seed_run(store)


seed_lot = seeder(
    "finished_lot",
    {
        "run": "pack-1",
        "product_name": "Cheddar 500g",
        "units": 100,
        "unit_weight_grams": 500,
        "packed_on": "2026-09-05",
        "expires_on": "2026-12-04",
        "unit_price_cents": 850,
    },
    code="lot-1",
    needs=(ensure_packaging_run,),
)


def ensure_lot(store: Store) -> None:
    """Seed the default finished lot once; prerequisite for shipments."""
    if store.find("finished_lot", "lot-1") is None:
        seed_lot(store)


seed_labels = seeder(
    "label_batch",
    {"run": "pack-1", "label_count": 105, "printed_on": "2026-09-05"},
    code="labels-1",
)

seed_pallet = seeder("pallet", {"lot": "lot-1", "location": "cold-store-a", "units": 60})

seed_movement = seeder(
    "pallet_movement",
    {
        "pallet": "pallet-1",
        "from_location": "cold-store-a",
        "to_location": "dispatch",
        "moved_on": "2026-06-10",
    },
)

seed_reprint = seeder(
    "label_reprint",
    {"label_batch": "labels-1", "units": 12, "reason": "damaged", "reprinted_on": "2026-09-06"},
)


def test_label_spoilage_allowance(seeded: Store) -> None:
    seed_run(seeded)
    seed_labels(seeded)
    with refuses("label_overprint"):
        seed_labels(seeded, "labels-2", label_count=106)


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
    seed_pallet(seeded, "pallet-1", location="cold-store A")
    with refuses("pallet_exceeds_lot"):
        seed_pallet(seeded, "pallet-2", location="cold-store B", units=41)
    seed_pallet(seeded, "pallet-2", location="cold-store B", units=40)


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
    expiring = packaging_cli.json("expiring-lots", within_days="3650")
    assert expiring["count"] == 1
    assert expiring["value_at_risk_cents"] == 85_000


def test_pallet_movement_moves_and_void_reverses(seeded: Store) -> None:
    seed_lot(seeded, "lot-1", units=100)
    seed_pallet(seeded, "pallet-1")
    seed_pallet(seeded, "pallet-2", units=40)
    with refuses("pallet_not_at_location"):
        seed_movement(seeded, "move-0", from_location="cold-store-b")
    seed_movement(seeded, "move-1", reason="order picking")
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
        seed_movement(seeded, "move-2", pallet="pallet-2", moved_on="2026-06-11")


def test_label_reprints_bounded_by_original_batch(seeded: Store) -> None:
    seed_run(seeded)
    seed_labels(seeded)
    with refuses("reprint_before_print"):
        seed_reprint(seeded, "reprint-0", units=5, reprinted_on="2026-09-04")
    seed_reprint(seeded, "reprint-1")
    seed_reprint(seeded, "reprint-2", units=3, reason="misprinted", reprinted_on="2026-09-07")
    with refuses("label_reprint_exceeds_batch"):
        seed_reprint(seeded, "reprint-3", units=91, reason="lost", reprinted_on="2026-09-08")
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
        seed_reprint(seeded, "reprint-4", units=1, reprinted_on="2026-09-09")
