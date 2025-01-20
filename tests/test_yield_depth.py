"""Yield depth: investigations, curd loss, whey, deviations, turnarounds."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, refuses, seeder
from test_vats import seed_vat_batch

from creamline.domain_yield_reports import (
    curd_loss_by_stage,
    deviation_register,
    open_investigations,
    turnaround_report,
    whey_recovery,
)

seed_investigation = seeder(
    "yield_investigation",
    {
        "batch": "batch-1",
        "opened_on": "2026-06-10",
        "variance_bp": -500,
        "cause": "unknown",
        "owner": "mia",
    },
    code="inv-1",
)
seed_loss = seeder(
    "curd_loss_record",
    {
        "batch": "batch-1",
        "stage": "draining",
        "lost_grams": 9000,
        "recovered_grams": 2500,
        "recorded_on": "2026-06-03",
    },
    code="loss-1",
)
seed_whey = seeder(
    "whey_quality_sample",
    {
        "batch": "batch-1",
        "sampled_on": "2026-06-03",
        "fat_bp": 45,
        "protein_bp": 80,
        "ph_milli": 6300,
        "disposition": "reuse",
    },
    code="whey-1",
)
seed_deviation = seeder(
    "make_deviation",
    {
        "sheet": "sheet-1",
        "step_name": "cook",
        "planned_value": 45,
        "actual_value": 58,
        "unit": "minutes",
        "severity": "major",
        "action_taken": "held at drain pH",
    },
    code="dev-1",
)
seed_turnaround = seeder(
    "vat_turnaround",
    {
        "vat": "vat-1",
        "batch": "batch-1",
        "drained_on": "2026-06-03",
        "cleaned_on": "2026-06-04",
        "next_fill_on": "2026-06-05",
        "downtime_minutes": 420,
        "cleaning": "cip",
    },
    code="turn-1",
)


def _completed_batch(seeded: SeedStore) -> None:
    seed_vat_batch(seeded, actual_cheese_grams=380_000, whey_ml=3_500_000)
    for target in ("filling", "ripening", "cutting", "cooking", "draining", "completed"):
        seeded.transition("vat_batch", "batch-1", target, MAKER)
    seeded.make("make_sheet", "sheet-1", batch="batch-1", maker="mia")


def test_investigation_variance_must_match_batch_record(seeded: SeedStore) -> None:
    seed_vat_batch(seeded, actual_cheese_grams=380_000)
    with refuses("yield_batch_not_completed"):
        seed_investigation(seeded)
    for target in ("filling", "ripening", "cutting", "cooking", "draining", "completed"):
        seeded.transition("vat_batch", "batch-1", target, MAKER)
    with refuses("yield_variance_mismatch"):
        seed_investigation(seeded, "inv-wrong", variance_bp=-120)
    seed_investigation(seeded)
    with refuses("yield_investigation_already_open"):
        seed_investigation(seeded, "inv-again")
    seeded.transition("yield_investigation", "inv-1", "investigating", MAKER)
    with refuses("yield_finding_missing"):
        seeded.transition("yield_investigation", "inv-1", "closed", QA)
    seeded.update("yield_investigation", "inv-1", {"finding": "cut size drifted coarse"}, MAKER)
    closed = seeded.transition("yield_investigation", "inv-1", "closed", QA)
    assert closed["status"] == "closed"
    assert open_investigations(seeded, date(2026, 6, 20))["open_count"] == 0


def test_open_investigations_ranked_by_variance(seeded: SeedStore) -> None:
    _completed_batch(seeded)
    seed_investigation(seeded)
    report = open_investigations(seeded, date(2026, 6, 20))
    assert report["open_count"] == 1
    assert report["oldest_age_days"] == 10
    row = report["investigations"][0]
    assert row["cheese_style"] == "cheddar"
    assert row["over_threshold"] is True


def test_curd_loss_net_of_recovery_by_stage(seeded: SeedStore) -> None:
    _completed_batch(seeded)
    with refuses("curd_recovery_exceeds_loss"):
        seed_loss(seeded, "loss-bad", recovered_grams=9500)
    with refuses("curd_loss_before_batch"):
        seed_loss(seeded, "loss-early", recorded_on="2026-06-01")
    seed_loss(seeded)
    seed_loss(seeded, "loss-2", stage="cutting", lost_grams=3000, recovered_grams=3000)
    report = curd_loss_by_stage(seeded, "2026-06")
    assert report["net_loss_grams"] == 6500
    assert report["by_stage"]["draining"]["net_grams"] == 6500
    assert report["by_stage"]["cutting"]["net_grams"] == 0
    assert report["expected_cheese_grams"] == 400_000
    assert report["net_loss_share_bp"] == 163


def test_whey_reuse_bands_and_recovery_report(seeded: SeedStore) -> None:
    _completed_batch(seeded)
    with refuses("whey_fat_too_high_for_reuse"):
        seed_whey(seeded, "whey-fat", fat_bp=140)
    with refuses("whey_ph_outside_reuse_band"):
        seed_whey(seeded, "whey-sour", ph_milli=4900)
    seed_whey(seeded)
    seed_whey(seeded, "whey-feed", disposition="animal_feed", fat_bp=140, ph_milli=4900)
    seeded.transition("whey_quality_sample", "whey-feed", "held", QA)
    report = whey_recovery(seeded, "2026-06")
    assert report["samples"] == 2
    assert report["by_disposition"] == {"reuse": 1, "animal_feed": 1}
    assert report["held"] == 1
    assert report["whey_ml"] == 3_500_000
    assert report["weighted_whey_fat_bp"] == 92
    assert report["fat_left_in_whey_grams"] == 32_375


def test_deviation_rules_and_register(seeded: SeedStore) -> None:
    _completed_batch(seeded)
    with refuses("deviation_not_a_deviation"):
        seed_deviation(seeded, "dev-none", actual_value=45)
    with refuses("deviation_critical_action_missing"):
        seed_deviation(seeded, "dev-crit", severity="critical", action_taken="")
    seed_deviation(seeded)
    seed_deviation(
        seeded,
        "dev-2",
        step_name="cut",
        planned_value=12,
        actual_value=18,
        unit="millimetres",
        severity="minor",
    )
    report = deviation_register(seeded, "2026-06")
    assert report["by_severity"] == {"major": 1, "minor": 1}
    assert report["by_step"] == {"cook": 1, "cut": 1}
    assert report["unverified"] == 2
    cook = next(row for row in report["deviations"] if row["step_name"] == "cook")
    assert cook["delta"] == 13
    assert cook["batch"] == "batch-1"
    seeded.transition("make_deviation", "dev-1", "corrected", MAKER)
    with refuses("segregation_of_duties"):
        seeded.transition("make_deviation", "dev-1", "verified", MAKER)
    seeded.transition("make_deviation", "dev-1", "verified", QA)
    assert deviation_register(seeded, "2026-06")["unverified"] == 1


def test_deviation_refused_on_verified_sheet(seeded: SeedStore) -> None:
    _completed_batch(seeded)
    seeded.transition("make_sheet", "sheet-1", "in_progress", MAKER)
    seeded.transition("make_sheet", "sheet-1", "completed", MAKER)
    seeded.transition("make_sheet", "sheet-1", "verified", QA)
    with refuses("deviation_sheet_verified"):
        seed_deviation(seeded)


def test_turnaround_order_and_downtime_report(seeded: SeedStore) -> None:
    _completed_batch(seeded)
    with refuses("turnaround_cleaned_before_drain"):
        seed_turnaround(seeded, "turn-bad", cleaned_on="2026-06-02")
    with refuses("turnaround_fill_before_clean"):
        seed_turnaround(seeded, "turn-rush", next_fill_on="2026-06-03")
    seeded.make("cheese_vat", "vat-2", name="Vat 2", capacity_ml=5_000_000)
    with refuses("turnaround_vat_mismatch"):
        seed_turnaround(seeded, "turn-wrong", vat="vat-2")
    seed_turnaround(seeded)
    seed_turnaround(
        seeded,
        "turn-2",
        drained_on="2026-06-20",
        cleaned_on="2026-06-21",
        next_fill_on="2026-06-22",
        downtime_minutes=180,
    )
    report = turnaround_report(seeded, "2026-06")
    assert report["turnarounds"] == 2
    assert report["total_downtime_minutes"] == 600
    assert report["average_downtime_minutes"] == 300
    assert report["by_vat"][0]["average_downtime_minutes"] == 300
    assert report["unreviewed"] == 2
    seeded.transition("vat_turnaround", "turn-1", "reviewed", ADMIN)
    assert turnaround_report(seeded, "2026-06")["unreviewed"] == 1


def test_yield_depth_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    cli.add("vats", "cheese-vat", "vat-1", name="Vat 1", capacity_ml=5_000_000)
    cli.add(
        "vats",
        "vat-batch",
        "batch-1",
        vat="vat-1",
        cheese_style="cheddar",
        started_on="2026-06-02",
        milk_volume_ml=4_000_000,
        expected_yield_bp=1000,
        actual_cheese_grams=380_000,
        whey_ml=3_500_000,
    )
    for target in ("filling", "ripening", "cutting", "cooking", "draining", "completed"):
        cli.ok("vats", "vat-batch", "transition", "batch-1", target)
    cli.add(
        "vats",
        "yield-investigation",
        "inv-1",
        batch="batch-1",
        opened_on="2026-06-10",
        variance_bp=-500,
        cause="cut_size",
        owner="mia",
    )
    opened = cli.json("vats", "open-investigations")
    assert opened["open_count"] == 1
    loss = cli.json("vats", "curd-loss", "2026-06")
    assert loss["net_loss_grams"] == 0
    whey = cli.json("vats", "whey-recovery", "2026-06")
    assert whey["whey_ml"] == 3_500_000
    deviations = cli.json("vats", "deviation-register", "2026-06")
    assert deviations["unverified"] == 0
    turns = cli.json("vats", "turnarounds", "2026-06")
    assert turns["turnarounds"] == 0
