"""Mass balance and fat recovery: closure, shares, daily gaps, whey loss."""

from __future__ import annotations

from conftest import (
    ADMIN,
    LOAD_DEFAULTS,
    QA,
    Cli,
    SeedStore,
    add_active_supplier,
    add_load,
    refuses,
    seeder,
)
from test_suppliers import seed_supplier
from test_vats import seed_batch

from creamline.domain_mass_balance import fat_recovery_report, mass_balance_report

seed_load = seeder("milk_intake", LOAD_DEFAULTS)
seed_loss = seeder(
    "curd_loss_record",
    {
        "batch": "batch-1",
        "stage": "draining",
        "lost_grams": 9000,
        "recovered_grams": 2500,
        "recorded_on": "2026-06-03",
    },
)
seed_whey = seeder(
    "whey_quality_sample",
    {
        "batch": "batch-1",
        "sampled_on": "2026-06-04",
        "fat_bp": 40,
        "protein_bp": 80,
        "ph_milli": 6300,
        "disposition": "reuse",
    },
)


def _batch(seeded: SeedStore, code: str, **overrides: object) -> None:
    if seeded.find("cheese_vat", "vat-1") is None:
        seeded.make("cheese_vat", "vat-1", name="Vat 1", capacity_ml=5_000_000)
    seed_batch(seeded, code, **overrides)
    for target in ("filling", "ripening", "cutting", "cooking", "draining", "completed"):
        seeded.move("vat_batch", code, target)


def _scenario(seeded: SeedStore) -> None:
    """June: 6.0M ml counted intake, 8.0M ml completed vats (draws stock)."""
    seed_supplier(seeded)
    seeded.make("supplier", "valley", name="Valley Farm", region="south")
    seeded.move("supplier", "valley", "active", ADMIN)
    seed_load(seeded, "load-1", volume_ml=4_000_000, fat_bp=400, protein_bp=320)
    seed_load(
        seeded,
        "load-2",
        supplier="valley",
        received_on="2026-06-02",
        volume_ml=2_000_000,
        fat_bp=350,
        protein_bp=300,
    )
    seed_load(seeded, "load-3", received_on="2026-06-03", volume_ml=1_000_000)
    seed_load(seeded, "load-4", received_on="2026-06-03", volume_ml=500_000)
    for code in ("load-1", "load-2", "load-3"):
        seeded.move("milk_intake", code, "accepted", QA)
    seeded.move("milk_intake", "load-2", "processed")
    seeded.move("milk_intake", "load-3", "processed")
    seeded.move("milk_intake", "load-3", "archived")  # ambiguous origin: excluded
    _batch(
        seeded,
        "batch-1",
        milk_fat_bp=390,
        milk_protein_bp=330,
        actual_cheese_grams=420_000,
        whey_ml=3_500_000,
    )
    _batch(
        seeded,
        "batch-2",
        cheese_style="brie",
        started_on="2026-06-05",
        milk_volume_ml=3_000_000,
        milk_fat_bp=360,
        milk_protein_bp=310,
        expected_yield_bp=1200,
        actual_cheese_grams=330_000,
        whey_ml=2_600_000,
    )
    _batch(
        seeded,
        "batch-3",
        started_on="2026-06-05",
        milk_volume_ml=1_000_000,
        expected_yield_bp=900,
        actual_cheese_grams=80_000,
        whey_ml=900_000,
    )
    seed_loss(seeded, "loss-1")
    seed_loss(
        seeded,
        "loss-2",
        batch="batch-2",
        lost_grams=4000,
        recovered_grams=1000,
        recorded_on="2026-06-06",
    )
    seed_loss(seeded, "loss-void", lost_grams=9999, recovered_grams=0)
    seeded.move("curd_loss_record", "loss-void", "void")


def test_mass_balance_closure_yield_and_exclusions(seeded: SeedStore) -> None:
    _scenario(seeded)
    report = mass_balance_report(seeded, "2026-06")
    assert report["intake_loads"] == 2
    assert report["archived_excluded_loads"] == 1
    assert report["excluded_intake_by_status"] == {"archived": 1, "received": 1}
    assert report["milk_in_ml"] == 6_000_000
    assert report["fat_solids_grams"] == 230_000  # 160k hill + 70k valley
    assert report["protein_solids_grams"] == 188_000
    assert report["completed_batches"] == 3
    assert report["milk_to_vats_ml"] == 8_000_000
    assert report["cheese_grams"] == 830_000
    assert report["whey_ml"] == 7_000_000
    assert report["curd_loss_net_grams"] == 9500  # void record excluded
    assert report["output_gap_ml"] == 160_500
    assert report["unaccounted_ml"] == -2_000_000  # vats drew pre-period milk
    assert report["closure_bp"] == 13_333
    assert report["actual_yield_bp"] == 1038  # 830k g / 8.0M ml, half up
    assert report["expected_yield_bp"] == 1063  # volume-weighted, half up
    assert report["yield_variance_bp"] == -25


def test_mass_balance_style_supplier_and_daily_rows(seeded: SeedStore) -> None:
    _scenario(seeded)
    report = mass_balance_report(seeded, "2026-06")
    cheddar, brie = report["by_style"][1], report["by_style"][0]
    assert (cheddar["batches"], cheddar["milk_ml"], cheddar["cheese_grams"]) == (
        2,
        5_000_000,
        500_000,
    )
    assert (cheddar["actual_yield_bp"], cheddar["expected_yield_bp"]) == (1000, 980)
    assert cheddar["yield_variance_bp"] == 20
    assert cheddar["curd_loss_net_grams"] == 6500
    assert (brie["actual_yield_bp"], brie["expected_yield_bp"], brie["yield_variance_bp"]) == (
        1100,
        1200,
        -100,
    )
    hill, valley = report["by_supplier"]
    assert (hill["supplier"], hill["share_bp"], hill["weighted_fat_bp"]) == ("hill-farm", 6667, 400)
    assert (valley["share_bp"], valley["weighted_protein_bp"]) == (3333, 300)
    assert hill["share_bp"] + valley["share_bp"] == 10_000
    daily = {row["date"]: row for row in report["daily"]}
    assert len(daily) == 30
    assert daily["2026-06-01"]["gap_ml"] == 4_000_000
    assert daily["2026-06-02"]["cumulative_unaccounted_ml"] == 2_000_000
    assert daily["2026-06-03"]["intake_ml"] == 0  # archived + received excluded
    assert daily["2026-06-05"]["gap_ml"] == -4_000_000
    assert daily["2026-06-30"]["cumulative_unaccounted_ml"] == -2_000_000
    worst = [(row["date"], row["gap_ml"]) for row in report["worst_gap_days"][:3]]
    assert worst == [
        ("2026-06-01", 4_000_000),
        ("2026-06-05", -4_000_000),
        ("2026-06-02", -2_000_000),
    ]


def test_fat_recovery_latest_sample_and_unsampled_named(seeded: SeedStore) -> None:
    _scenario(seeded)
    seed_whey(
        seeded,
        "whey-old",
        sampled_on="2026-06-03",
        fat_bp=50,
        protein_bp=90,
        disposition="animal_feed",
    )  # superseded by whey-1
    seed_whey(seeded, "whey-1")
    seed_whey(seeded, "whey-2", batch="batch-2", sampled_on="2026-06-06", fat_bp=60, protein_bp=100)
    seed_whey(
        seeded,
        "whey-3",
        batch="batch-3",
        sampled_on="2026-06-06",
        fat_bp=999,
        disposition="dispose",
    )
    seeded.move("whey_quality_sample", "whey-3", "held")
    seeded.move("whey_quality_sample", "whey-3", "disposed")  # never counts
    report = fat_recovery_report(seeded, "2026-06")
    assert report["sampled_batches"] == 2
    assert report["unsampled_batches"] == 1
    assert report["unsampled_whey_ml"] == 900_000
    assert report["sample_coverage_bp"] == 8714  # 6.1M of 7.0M whey ml
    assert report["composition_missing_batches"] == 1  # batch-3 fat bp zero
    fat, protein = report["fat"], report["protein"]
    assert fat == {
        "milk_in_grams": 264_000,
        "whey_out_grams": 29_600,
        "retained_grams": 234_400,
        "loss_to_whey_bp": 1121,
        "recovery_bp": 8879,
    }
    assert protein["loss_to_whey_bp"] == 2400
    assert protein["recovery_bp"] == 7600
    by_style = {row["cheese_style"]: row for row in report["by_style"]}
    assert by_style["cheddar"]["fat_loss_to_whey_bp"] == 897
    assert by_style["cheddar"]["protein_loss_to_whey_bp"] == 2121
    assert by_style["brie"]["fat_loss_to_whey_bp"] == 1444
    assert by_style["brie"]["protein_loss_to_whey_bp"] == 2796


def test_empty_period_and_bad_period(seeded: SeedStore) -> None:
    report = mass_balance_report(seeded, "2026-05")
    assert report["milk_in_ml"] == report["closure_bp"] == report["unaccounted_ml"] == 0
    assert len(report["daily"]) == 31
    assert report["worst_gap_days"][0]["date"] == "2026-05-01"
    recovery = fat_recovery_report(seeded, "2026-05")
    assert recovery["fat"]["loss_to_whey_bp"] == 0
    assert recovery["sample_coverage_bp"] == 0
    with refuses("invalid_period"):
        mass_balance_report(seeded, "2026-13")


def test_mass_balance_commands_through_cli(cli_admin: Cli) -> None:
    add_active_supplier(cli_admin)
    add_load(cli_admin)
    cli_admin.ok("intake", "milk-intake", "transition", "load-001", "accepted", actor=QA)
    vats = cli_admin.group("vats")
    balance = vats.json("mass-balance", "2026-06")
    assert balance["milk_in_ml"] == 4_200_000
    assert balance["unaccounted_ml"] == 4_200_000
    assert vats.json("fat-recovery", "2026-06")["completed_batches"] == 0
