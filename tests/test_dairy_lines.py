"""Dairy lines: separator balance, packing caps, skim accounting."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses, seeder
from test_dairy import seed_cream
from test_storage import seed_silo

from creamline.domain_dairy_lines import (
    packing_report,
    separation_report,
    separator_efficiency,
)

seed_separator = seeder(
    "separator_run",
    {
        "silo": "silo-1",
        "run_on": "2026-06-05",
        "input_ml": 1_000_000,
        "cream_ml": 120_000,
        "skim_ml": 875_000,
        "sludge_ml": 5_000,
        "fat_in_bp": 400,
        "fat_cream_bp": 3200,
        "fat_skim_bp": 50,
    },
    code="sep-1",
)
seed_skim = seeder(
    "skim_disposition",
    {
        "separator_run": "sep-1",
        "disposition": "cottage_cheese",
        "volume_ml": 800_000,
        "dispatched_on": "2026-06-06",
    },
    code="skim-1",
)


def seed_churn(seeded: SeedStore) -> None:
    seed_cream(seeded)
    seeded.make(
        "butter_churn",
        "churn-1",
        cream_batch="cream-1",
        churned_on="2026-06-06",
        butter_grams=54_000,
        salt_bp=150,
    )


def seed_yoghurt(seeded: SeedStore) -> None:
    seed_silo(seeded)
    seeded.make(
        "yoghurt_batch",
        "yog-1",
        silo="silo-1",
        cultured_on="2026-06-05",
        milk_ml=500_000,
        final_ph_milli=4500,
    )
    seeded.move("yoghurt_batch", "yog-1", "set")


def test_separator_balance_and_fat_direction(seeded: SeedStore) -> None:
    seed_silo(seeded)
    with refuses("separator_balance"):
        seed_separator(seeded, skim_ml=874_999)
    with refuses("separator_skim_fat"):
        seed_separator(seeded, fat_skim_bp=401)
    with refuses("separator_cream_dilute"):
        seed_separator(seeded, fat_cream_bp=400)
    seed_separator(seeded)
    report = separator_efficiency(seeded, "sep-1")
    assert report["cream_share_bp"] == 1200
    # 120k ml at 3200bp against 1M ml at 400bp captures 96% of fat.
    assert report["fat_recovery_bp"] == 9600
    assert report["skim_remaining_ml"] == 875_000


def test_skim_disposition_caps_and_dates(seeded: SeedStore) -> None:
    seed_silo(seeded)
    seed_separator(seeded)
    with refuses("skim_before_separation"):
        seed_skim(seeded, dispatched_on="2026-06-04", volume_ml=1000)
    seed_skim(seeded)
    with refuses("skim_over_dispatched"):
        seed_skim(seeded, "skim-2", volume_ml=100_000)
    seed_skim(seeded, "skim-2", volume_ml=75_000, disposition="powder")
    report = separator_efficiency(seeded, "sep-1")
    assert report["skim_dispatched_ml"] == 875_000
    assert report["skim_remaining_ml"] == 0
    seeded.move("skim_disposition", "skim-2", "void")
    seed_skim(seeded, "skim-3", volume_ml=75_000, disposition="animal_feed")
    assert separator_efficiency(seeded, "sep-1")["skim_remaining_ml"] == 0


def test_separation_report_period_totals(seeded: SeedStore) -> None:
    seed_silo(seeded)
    seed_separator(seeded)
    seed_separator(
        seeded,
        "sep-2",
        run_on="2026-06-20",
        input_ml=500_000,
        cream_ml=55_000,
        skim_ml=443_000,
        sludge_ml=2_000,
    )
    seed_separator(seeded, "sep-july", run_on="2026-07-01")
    seed_skim(seeded)
    report = separation_report(seeded, "2026-06")
    assert report["runs"] == 2
    assert report["input_ml"] == 1_500_000
    assert report["cream_ml"] == 175_000
    assert report["skim_by_disposition_ml"] == {"cottage_cheese": 800_000}
    assert report["skim_undispatched_ml"] == 875_000 + 443_000 - 800_000
    empty = separation_report(seeded, "2026-08")
    assert empty["runs"] == 0
    assert empty["cream_share_bp"] is None
    assert empty["fat_recovery_bp"] is None
    with refuses("invalid_period"):
        separation_report(seeded, "2026-13")


def test_butter_packing_cumulative_cap(seeded: SeedStore) -> None:
    seed_churn(seeded)
    seeded.make(
        "butter_packing_run",
        "pack-1",
        churn="churn-1",
        packed_on="2026-06-07",
        pack_size_grams=250,
        packs=200,
        waste_grams=1000,
    )
    with refuses("packing_exceeds_churn"):
        seeded.make(
            "butter_packing_run",
            "pack-2",
            churn="churn-1",
            packed_on="2026-06-07",
            pack_size_grams=250,
            packs=13,
        )
    seeded.make(
        "butter_packing_run",
        "pack-2",
        churn="churn-1",
        packed_on="2026-06-07",
        pack_size_grams=250,
        packs=12,
    )
    report = packing_report(seeded)
    assert report["butter_remaining_grams"] == 0
    churn = report["churns"][0]  # type: ignore[index]
    assert churn["packed_grams"] == 53_000
    assert churn["waste_grams"] == 1000


def test_yoghurt_packing_cumulative_cap(seeded: SeedStore) -> None:
    seed_yoghurt(seeded)
    seeded.make(
        "yoghurt_packing_run",
        "fill-1",
        batch="yog-1",
        packed_on="2026-06-06",
        pot_ml=500,
        pots=900,
        waste_ml=10_000,
        flavour="fruit",
    )
    with refuses("packing_exceeds_batch"):
        seeded.make(
            "yoghurt_packing_run",
            "fill-2",
            batch="yog-1",
            packed_on="2026-06-06",
            pot_ml=500,
            pots=100,
        )
    seeded.make(
        "yoghurt_packing_run",
        "fill-2",
        batch="yog-1",
        packed_on="2026-06-06",
        pot_ml=500,
        pots=80,
    )
    report = packing_report(seeded)
    assert report["yoghurt_remaining_ml"] == 0
    batch = report["yoghurt_batches"][0]  # type: ignore[index]
    assert batch["filled_ml"] == 490_000
    assert batch["waste_ml"] == 10_000


def test_packing_refuses_unready_parents(seeded: SeedStore) -> None:
    seed_silo(seeded)
    seeded.make(
        "yoghurt_batch",
        "yog-1",
        silo="silo-1",
        cultured_on="2026-06-05",
        milk_ml=500_000,
        final_ph_milli=4500,
    )
    with refuses("yoghurt_not_packable"):
        seeded.make(
            "yoghurt_packing_run",
            "fill-1",
            batch="yog-1",
            packed_on="2026-06-06",
            pot_ml=500,
            pots=10,
        )


def test_dairy_lines_cli_reports(cli_admin: Cli) -> None:
    dairy = cli_admin.group("dairy")
    report = dairy.json("separation-report", "2026-06")
    assert report["runs"] == 0
    assert report["fat_recovery_bp"] is None
    packing = dairy.json("packing-report")
    assert packing["butter_remaining_grams"] == 0
    assert packing["yoghurt_remaining_ml"] == 0
    missing = dairy.run("separator-efficiency", "sep-nope")
    assert missing.code != 0
