"""Vat integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_vat_integrity import _vat_scenario

from creamline.domain_vat_integrity import vat_integrity_report


def test_vat_integrity_cells(seeded: SeedStore) -> None:
    _vat_scenario(seeded)
    report = vat_integrity_report(seeded, "2026-06")
    vat_batch_cells = section(report, "vat_batch")["by_vat"]
    assert isinstance(vat_batch_cells, dict)
    assert vat_batch_cells["cheese-vat-0"] == (
        {
            "vbatch_by_status": {"filling": 2},
            "vbatch_codes": ["vat-batch-2", "vat-batch-4"],
            "vbatch_count": 2,
            "vbatch_live": 2,
            "vbatch_milk_fat_bp_total": 420,
            "vbatch_milk_volume_ml_mean": 80020,
            "vbatch_milk_volume_ml_total": 160040,
            "vbatch_share_bp": 3333,
        }
    )
    assert vat_batch_cells["cheese-vat-1"] == (
        {
            "vbatch_by_status": {"abandoned": 3, "planned": 1},
            "vbatch_codes": ["vat-batch-1", "vat-batch-3", "vat-batch-5", "vat-batch-7"],
            "vbatch_count": 4,
            "vbatch_live": 0,
            "vbatch_milk_fat_bp_total": 1190,
            "vbatch_milk_volume_ml_mean": 93360,
            "vbatch_milk_volume_ml_total": 373440,
            "vbatch_share_bp": 6667,
        }
    )
    assert section(report, "vat_batch")["vbatch_status_matrix"] == (
        {"cheese-vat-0|filling": 2, "cheese-vat-1|abandoned": 3, "cheese-vat-1|planned": 1}
    )
    make_step_cells = section(report, "make_step")["by_sheet"]
    assert isinstance(make_step_cells, dict)
    assert make_step_cells["make-sheet-0"] == (
        {
            "mstep_by_status": {"pending": 1},
            "mstep_codes": ["make-step-0"],
            "mstep_count": 1,
            "mstep_live": 1,
            "mstep_planned_minutes_total": 3,
            "mstep_sequence_mean": 1,
            "mstep_sequence_total": 1,
            "mstep_share_bp": 1111,
        }
    )
    assert make_step_cells["make-sheet-1"] == (
        {
            "mstep_by_status": {"skipped": 1},
            "mstep_codes": ["make-step-1"],
            "mstep_count": 1,
            "mstep_live": 0,
            "mstep_planned_minutes_total": 11,
            "mstep_sequence_mean": 2,
            "mstep_sequence_total": 2,
            "mstep_share_bp": 1111,
        }
    )
    assert section(report, "make_step")["mstep_status_matrix"] == (
        {
            "make-sheet-0|pending": 1,
            "make-sheet-1|skipped": 1,
            "make-sheet-2|done": 1,
            "make-sheet-3|pending": 1,
            "make-sheet-4|done": 1,
            "make-sheet-5|skipped": 1,
            "make-sheet-6|pending": 1,
            "make-sheet-7|skipped": 1,
            "make-sheet-8|done": 1,
        }
    )
    curd_loss_record_cells = section(report, "curd_loss_record")["by_stage"]
    assert isinstance(curd_loss_record_cells, dict)
    assert curd_loss_record_cells["cooking"] == (
        {
            "clossrecord_by_status": {"void": 1},
            "clossrecord_codes": ["curd-loss-record-1"],
            "clossrecord_count": 1,
            "clossrecord_live": 0,
            "clossrecord_lost_grams_mean": 3340,
            "clossrecord_lost_grams_total": 3340,
            "clossrecord_recovered_grams_total": 200,
            "clossrecord_share_bp": 1667,
        }
    )
    assert curd_loss_record_cells["cutting"] == (
        {
            "clossrecord_by_status": {"void": 1},
            "clossrecord_codes": ["curd-loss-record-5"],
            "clossrecord_count": 1,
            "clossrecord_live": 0,
            "clossrecord_lost_grams_mean": 6700,
            "clossrecord_lost_grams_total": 6700,
            "clossrecord_recovered_grams_total": 0,
            "clossrecord_share_bp": 1667,
        }
    )
    assert section(report, "curd_loss_record")["clossrecord_status_matrix"] == (
        {
            "cooking|void": 1,
            "cutting|void": 1,
            "draining|confirmed": 1,
            "draining|void": 1,
            "moulding|logged": 1,
            "pressing|confirmed": 1,
        }
    )
    whey_quality_sample_cells = section(report, "whey_quality_sample")["by_disposition"]
    assert isinstance(whey_quality_sample_cells, dict)
    assert whey_quality_sample_cells["animal_feed"] == (
        {
            "wqualitysample_by_status": {"cleared": 1, "held": 2},
            "wqualitysample_codes": [
                "whey-quality-sample-1",
                "whey-quality-sample-4",
                "whey-quality-sample-7",
            ],
            "wqualitysample_count": 3,
            "wqualitysample_fat_bp_mean": 30,
            "wqualitysample_fat_bp_total": 90,
            "wqualitysample_live": 2,
            "wqualitysample_protein_bp_total": 270,
            "wqualitysample_share_bp": 5000,
        }
    )
    assert whey_quality_sample_cells["dispose"] == (
        {
            "wqualitysample_by_status": {"cleared": 1, "held": 1},
            "wqualitysample_codes": ["whey-quality-sample-2", "whey-quality-sample-5"],
            "wqualitysample_count": 2,
            "wqualitysample_fat_bp_mean": 0,
            "wqualitysample_fat_bp_total": 0,
            "wqualitysample_live": 1,
            "wqualitysample_protein_bp_total": 0,
            "wqualitysample_share_bp": 3333,
        }
    )
    assert section(report, "whey_quality_sample")["wqualitysample_status_matrix"] == (
        {
            "animal_feed|cleared": 1,
            "animal_feed|held": 2,
            "dispose|cleared": 1,
            "dispose|held": 1,
            "reuse|sampled": 1,
        }
    )
    vat_turnaround_cells = section(report, "vat_turnaround")["by_vat"]
    assert isinstance(vat_turnaround_cells, dict)
    assert vat_turnaround_cells["cheese-vat-0"] == (
        {
            "vturnaround_by_status": {"reviewed": 2},
            "vturnaround_codes": ["vat-turnaround-2", "vat-turnaround-4"],
            "vturnaround_count": 2,
            "vturnaround_downtime_minutes_mean": 17,
            "vturnaround_downtime_minutes_total": 35,
            "vturnaround_live": 0,
            "vturnaround_own_count": 2,
            "vturnaround_share_bp": 3333,
        }
    )
    assert vat_turnaround_cells["cheese-vat-1"] == (
        {
            "vturnaround_by_status": {"logged": 1, "void": 3},
            "vturnaround_codes": [
                "vat-turnaround-1",
                "vat-turnaround-3",
                "vat-turnaround-5",
                "vat-turnaround-7",
            ],
            "vturnaround_count": 4,
            "vturnaround_downtime_minutes_mean": 24,
            "vturnaround_downtime_minutes_total": 97,
            "vturnaround_live": 1,
            "vturnaround_own_count": 4,
            "vturnaround_share_bp": 6667,
        }
    )
    assert section(report, "vat_turnaround")["vturnaround_status_matrix"] == (
        {"cheese-vat-0|reviewed": 2, "cheese-vat-1|logged": 1, "cheese-vat-1|void": 3}
    )


def test_vat_integrity_empty(seeded: SeedStore) -> None:
    report = vat_integrity_report(seeded, "2027-01")
    assert section(report, "vat_batch")["vbatch_period_count"] == 0
    assert section(report, "vat_batch")["vbatch_live_bp"] is None
    assert section(report, "curd_loss_record")["clossrecord_period_count"] == 0
    assert section(report, "curd_loss_record")["clossrecord_live_bp"] is None
    assert section(report, "whey_quality_sample")["wqualitysample_period_count"] == 0
    assert section(report, "whey_quality_sample")["wqualitysample_live_bp"] is None
    assert section(report, "vat_turnaround")["vturnaround_period_count"] == 0
    assert section(report, "vat_turnaround")["vturnaround_live_bp"] is None
    assert section(report, "gaps")["vat_energy_kwh"] is None
    assert section(report, "gaps")["operator_minutes"] is None
    assert section(report, "gaps")["cleaning_water_ml"] is None
    assert section(report, "gaps")["milk_density_milli"] is None


def test_vat_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("vats")
    report = group.json("vat-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["vat_energy_kwh"] is None
    text = group.ok("vat-integrity", "2026-06").out
    assert "vat_energy_kwh" in text
