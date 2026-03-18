"""Packaging economics: conversion, lot value, labels, pallets."""

from __future__ import annotations

from conftest import Cli
from test_aging import seed_wheel
from test_packaging import seed_labels, seed_lot, seed_movement, seed_pallet, seed_reprint, seed_run

from creamline.domain_packaging_analytics import packaging_economics_report
from creamline.store import Store


def _packaging_scenario(seeded: Store) -> dict[str, object]:
    seed_wheel(seeded, "wheel-p1", weight_grams=60_000, style="cheddar")
    seed_wheel(seeded, "wheel-p2", weight_grams=22_000, style="brie")
    cut = {
        "wheel": "wheel-p2",
        "cut_on": "2026-09-11",
        "pieces": 60,
        "total_grams": 20_000,
        "waste_grams": 1_000,
    }
    seeded.make("wheel_cut", "cut-1", **cut)
    runs = (
        ("pack-1", {"wheel": "wheel-p1"}, ("packing", "completed")),
        (
            "pack-2",
            {
                "product_name": "Brie 300g",
                "cut": "cut-1",
                "packed_on": "2026-09-12",
                "units": 50,
                "unit_weight_grams": 300,
                "shelf_life_days": 45,
            },
            ("packing",),
        ),
        ("pack-3", {"packed_on": "2026-09-20", "units": 20, "shelf_life_days": 10}, ()),
        ("pack-4", {"packed_on": "2026-09-21", "units": 10}, ("abandoned",)),
        (
            "pack-6",
            {
                "product_name": "Gouda 250g",
                "packed_on": "2026-09-25",
                "units": 40,
                "unit_weight_grams": 250,
                "shelf_life_days": 30,
            },
            (),
        ),
        ("pack-5", {"packed_on": "2026-08-15", "units": 999}, ()),
    )
    for code, overrides, moves in runs:
        seed_run(seeded, code, **overrides)
        for target in moves:
            seeded.move("packaging_run", code, target)
    brie_lot = {
        "run": "pack-2",
        "product_name": "Brie 300g",
        "unit_weight_grams": 300,
        "packed_on": "2026-09-12",
        "expires_on": "2026-10-27",
        "unit_price_cents": 600,
    }
    lots = (
        ("lot-1", {"units": 80}, None),
        ("lot-2", {"units": 30, "unit_price_cents": 900, "channel": "retail"}, "reserved"),
        ("lot-3", {**brie_lot, "units": 40}, "expired"),
        ("lot-4", {**brie_lot, "units": 10, "channel": "retail"}, "recalled"),
        (
            "lot-5",
            {
                "run": "pack-3",
                "units": 5,
                "packed_on": "2026-09-20",
                "expires_on": "2026-09-30",
                "unit_price_cents": 700,
            },
            None,
        ),
    )
    for code, overrides, target in lots:
        seed_lot(seeded, code, **overrides)
        if target:
            seeded.move("finished_lot", code, target)
    labels = (
        ("labels-1", {"template": "cheddar-v2"}),
        ("labels-2", {"label_count": 10, "printed_on": "2026-09-06", "template": "cheddar-v2"}),
        (
            "labels-3",
            {"run": "pack-2", "label_count": 52, "printed_on": "2026-09-12", "template": "brie-v1"},
        ),
    )
    for code, overrides in labels:
        seed_labels(seeded, code, **overrides)
    reprints = (
        ("reprint-1", {}, None),
        (
            "reprint-2",
            {
                "label_batch": "labels-3",
                "units": 3,
                "reason": "misprinted",
                "reprinted_on": "2026-09-13",
            },
            None,
        ),
        ("reprint-3", {"units": 4, "reprinted_on": "2026-10-01"}, None),
        ("reprint-4", {"units": 2, "reason": "lost", "reprinted_on": "2026-09-07"}, "void"),
    )
    for code, overrides, target in reprints:
        seed_reprint(seeded, code, **overrides)
        if target:
            seeded.move("label_reprint", code, target)
    pallets = (
        ("pallet-1", {}, None),
        ("pallet-2", {"location": "dispatch", "units": 20}, None),
        ("pallet-3", {"lot": "lot-2", "units": 30}, "shipped"),
        ("pallet-4", {"lot": "lot-3", "location": "cold-store-b", "units": 40}, None),
    )
    for code, overrides, target in pallets:
        seed_pallet(seeded, code, **overrides)
        if target:
            seeded.move("pallet", code, target)
    movements = (
        ("move-1", {"moved_on": "2026-09-10"}, None),
        (
            "move-2",
            {
                "pallet": "pallet-4",
                "from_location": "cold-store-b",
                "to_location": "quarantine",
                "moved_on": "2026-09-15",
            },
            None,
        ),
        (
            "move-3",
            {
                "pallet": "pallet-2",
                "from_location": "dispatch",
                "to_location": "cold-store-a",
                "moved_on": "2026-09-16",
            },
            "void",
        ),
    )
    for code, overrides, target in movements:
        seed_movement(seeded, code, **overrides)
        if target:
            seeded.move("pallet_movement", code, target)
    return packaging_economics_report(seeded, "2026-09")


def test_packaging_run_and_source_figures(seeded: Store) -> None:
    report = _packaging_scenario(seeded)
    runs = report["runs"]  # type: ignore[assignment]
    assert runs["count"] == 4 and runs["abandoned"] == 1
    assert runs["by_status"] == {"completed": 1, "packing": 1, "planned": 2}
    assert runs["units"] == 210 and runs["packed_grams"] == 85_000
    assert runs["mean_unit_weight_grams"] == 404
    assert runs["shelf_life_days"] == {
        "count": 4,
        "total": 175,
        "mean": 43,
        "median": 37,
        "min": 10,
        "max": 90,
    }
    assert runs["unit_weighted_shelf_life_days"] == 60
    assert runs["by_product"]["Cheddar 500g"] == {
        "runs": 2,
        "units": 120,
        "packed_grams": 60_000,
        "unit_share_bp": 5714,
        "mean_unit_weight_grams": 500,
    }
    assert runs["by_product"]["Brie 300g"]["unit_share_bp"] == 2381
    assert runs["by_product"]["Gouda 250g"]["unit_share_bp"] == 1905
    source = report["source"]  # type: ignore[assignment]
    assert (source["with_wheel"], source["with_cut"]) == (1, 1)
    assert (source["with_both"], source["with_neither"]) == (0, 2)
    assert source["wheel_packed_grams"] == 50_000
    assert source["wheel_weight_grams"] == 60_000
    assert source["wheel_conversion_bp"] == 8333
    assert source["over_packed_wheel_runs"] == []
    assert source["cut_packed_grams"] == 15_000
    assert source["cut_saleable_grams"] == 20_000
    assert source["cut_conversion_bp"] == 7500
    assert source["cut_waste_grams"] == 1_000
    assert source["cut_waste_bp_of_gross"] == 476


def test_packaging_lot_label_pallet_figures(seeded: Store) -> None:
    report = _packaging_scenario(seeded)
    lots = report["lots"]  # type: ignore[assignment]
    assert lots["count"] == 5 and lots["units"] == 165
    assert lots["conversion_bp"] == 7857 and lots["un_lotted_units"] == 45
    assert lots["over_lotted_runs"] == ["pack-1"]  # pack-2 lots total exactly its 50 units
    assert lots["runs_without_lots"] == ["pack-6"]
    assert lots["lot_grams"] == 72_500 and lots["value_cents"] == 128_500
    assert lots["value_per_kg_cents"] == 1772
    assert lots["unit_price_cents"]["mean"] == 730
    assert lots["unit_price_cents"]["median"] == 700
    assert lots["by_status"]["available"] == {"lots": 2, "units": 85, "value_cents": 71_500}
    assert lots["by_status"]["expired"]["value_cents"] == 24_000
    assert lots["by_status"]["recalled"]["units"] == 10
    assert lots["by_channel"]["wholesale"] == {
        "lots": 3,
        "units": 125,
        "value_cents": 95_500,
        "mean_unit_price_cents": 764,
    }
    assert lots["by_channel"]["retail"]["mean_unit_price_cents"] == 825
    assert lots["writeoff_units"] == 50 and lots["writeoff_value_cents"] == 30_000
    assert lots["writeoff_share_bp"] == 3030
    assert lots["expiring_in_period_units"] == 5
    assert lots["expiring_in_period_value_cents"] == 3_500
    assert lots["cost_per_unit_cents"] is None and lots["margin_cents"] is None
    labels = report["labels"]  # type: ignore[assignment]
    assert labels["batches"] == 3 and labels["labels"] == 167
    assert labels["labels_per_unit_bp"] == 7952
    assert labels["spoilage_allowance_labels"] == 221
    assert labels["allowance_headroom_labels"] == 54
    assert labels["over_allowance_runs"] == ["pack-1"]
    assert labels["runs_without_labels"] == ["pack-3", "pack-6"]
    assert labels["by_template"] == {"brie-v1": 1, "cheddar-v2": 2}
    assert labels["reprints_in_period"] == 2
    assert labels["reprinted_units_in_period"] == 15
    assert labels["reprint_bp_of_cohort_labels"] == 898
    assert labels["reprints_by_reason"] == {"damaged": 12, "misprinted": 3}
    assert labels["reprint_batches_touched"] == 2
    pallets = report["pallets"]  # type: ignore[assignment]
    assert pallets["stored_pallets"] == 3 and pallets["stored_units"] == 120
    assert pallets["palletised_bp"] == 7273 and pallets["unpalletised_units"] == 45
    assert pallets["shipped_pallets"] == 1
    assert pallets["mean_units_per_stored_pallet"] == 40
    assert pallets["by_location"] == {
        "dispatch": {"pallets": 2, "units": 80},
        "quarantine": {"pallets": 1, "units": 40},
    }
    assert pallets["lots_without_stored_pallets"] == ["lot-2", "lot-4", "lot-5"]
    assert pallets["movements_in_period"] == 2
    assert pallets["pallets_moved_in_period"] == 2
    assert pallets["movements_by_destination"] == {"dispatch": 1, "quarantine": 1}


def test_packaging_economics_empty_period(seeded: Store) -> None:
    empty = packaging_economics_report(seeded, "2026-09")
    assert empty["runs"]["count"] == 0  # type: ignore[index]
    assert empty["lots"]["conversion_bp"] is None  # type: ignore[index]
    assert empty["lots"]["value_per_kg_cents"] is None  # type: ignore[index]
    assert empty["source"]["wheel_conversion_bp"] is None  # type: ignore[index]


def test_packaging_economics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("packaging").json("economics", "2026-09")
    assert result["period"] == "2026-09" and result["runs"]["count"] == 0
    assert result["labels"]["labels"] == 0
