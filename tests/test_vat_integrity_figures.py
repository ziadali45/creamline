"""Vat integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_vat_integrity import _vat_scenario

from creamline.domain_vat_integrity import vat_integrity_report


def test_vat_integrity_figures(seeded: SeedStore) -> None:
    _vat_scenario(seeded)
    report = vat_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    vat_batch_section = section(report, "vat_batch")
    assert vat_batch_section["vbatch_all_count"] == 9
    assert vat_batch_section["vbatch_by_status"] == {"abandoned": 3, "filling": 2, "planned": 1}
    assert vat_batch_section["vbatch_closed_codes"] == ["vat-batch-1", "vat-batch-5", "vat-batch-7"]
    assert vat_batch_section["vbatch_closed_count"] == 3
    assert vat_batch_section["vbatch_distinct_vat"] == 2
    make_step_section = section(report, "make_step")
    assert make_step_section["mstep_actual_minutes_total"] == 186
    assert make_step_section["mstep_all_count"] == 9
    assert make_step_section["mstep_by_status"] == {"done": 3, "pending": 3, "skipped": 3}
    assert make_step_section["mstep_closed_codes"] == (
        ["make-step-1", "make-step-2", "make-step-4", "make-step-5", "make-step-7", "make-step-8"]
    )
    assert make_step_section["mstep_closed_count"] == 6
    curd_loss_record_section = section(report, "curd_loss_record")
    assert curd_loss_record_section["clossrecord_all_count"] == 9
    assert curd_loss_record_section["clossrecord_by_status"] == (
        {"confirmed": 2, "logged": 1, "void": 3}
    )
    assert curd_loss_record_section["clossrecord_closed_codes"] == (
        [
            "curd-loss-record-1",
            "curd-loss-record-2",
            "curd-loss-record-4",
            "curd-loss-record-5",
            "curd-loss-record-7",
        ]
    )
    assert curd_loss_record_section["clossrecord_closed_count"] == 5
    assert curd_loss_record_section["clossrecord_distinct_stage"] == 5
    whey_quality_sample_section = section(report, "whey_quality_sample")
    assert whey_quality_sample_section["wqualitysample_all_count"] == 9
    assert whey_quality_sample_section["wqualitysample_by_status"] == (
        {"cleared": 2, "held": 3, "sampled": 1}
    )
    assert whey_quality_sample_section["wqualitysample_closed_codes"] == (
        ["whey-quality-sample-2", "whey-quality-sample-4"]
    )
    assert whey_quality_sample_section["wqualitysample_closed_count"] == 2
    assert whey_quality_sample_section["wqualitysample_distinct_disposition"] == 3
    vat_turnaround_section = section(report, "vat_turnaround")
    assert vat_turnaround_section["vturnaround_all_count"] == 9
    assert vat_turnaround_section["vturnaround_by_status"] == (
        {"logged": 1, "reviewed": 2, "void": 3}
    )
    assert vat_turnaround_section["vturnaround_closed_codes"] == (
        [
            "vat-turnaround-1",
            "vat-turnaround-2",
            "vat-turnaround-4",
            "vat-turnaround-5",
            "vat-turnaround-7",
        ]
    )
    assert vat_turnaround_section["vturnaround_closed_count"] == 5
    assert vat_turnaround_section["vturnaround_distinct_vat"] == 2
    curd_loss_record_agree = section(report, "curd_loss_record_agreement")
    assert curd_loss_record_agree["curd_loss_record_count"] == 9
    assert curd_loss_record_agree["curd_loss_record_lost_grams_per_vat_batch"] == (
        {
            "vat-batch-0": 2500,
            "vat-batch-1": 3340,
            "vat-batch-2": 4180,
            "vat-batch-3": 5020,
            "vat-batch-4": 5860,
            "vat-batch-5": 6700,
            "vat-batch-6": 7540,
            "vat-batch-7": 8380,
            "vat-batch-8": 9220,
        }
    )
    assert curd_loss_record_agree["curd_loss_record_lost_grams_total"] == 52740
    assert curd_loss_record_agree["curd_loss_record_per_vat_batch"] == (
        {
            "vat-batch-0": 1,
            "vat-batch-1": 1,
            "vat-batch-2": 1,
            "vat-batch-3": 1,
            "vat-batch-4": 1,
            "vat-batch-5": 1,
            "vat-batch-6": 1,
            "vat-batch-7": 1,
            "vat-batch-8": 1,
        }
    )
    assert curd_loss_record_agree["vat_batch_count"] == 9
    assert curd_loss_record_agree["vat_batch_cover_bp"] == 10000
    assert curd_loss_record_agree["vat_batch_with_curd_loss_record"] == (
        [
            "vat-batch-0",
            "vat-batch-1",
            "vat-batch-2",
            "vat-batch-3",
            "vat-batch-4",
            "vat-batch-5",
            "vat-batch-6",
            "vat-batch-7",
            "vat-batch-8",
        ]
    )
    whey_quality_sample_agree = section(report, "whey_quality_sample_agreement")
    assert whey_quality_sample_agree["vat_batch_count"] == 9
    assert whey_quality_sample_agree["vat_batch_cover_bp"] == 10000
    assert whey_quality_sample_agree["vat_batch_with_whey_quality_sample"] == (
        [
            "vat-batch-0",
            "vat-batch-1",
            "vat-batch-2",
            "vat-batch-3",
            "vat-batch-4",
            "vat-batch-5",
            "vat-batch-6",
            "vat-batch-7",
            "vat-batch-8",
        ]
    )
    assert whey_quality_sample_agree["vat_batch_without_whey_quality_sample"] == []
    assert whey_quality_sample_agree["whey_quality_sample_count"] == 9
    assert whey_quality_sample_agree["whey_quality_sample_fat_bp_per_vat_batch"] == (
        {
            "vat-batch-0": 20,
            "vat-batch-1": 30,
            "vat-batch-2": 0,
            "vat-batch-3": 20,
            "vat-batch-4": 30,
            "vat-batch-5": 0,
            "vat-batch-6": 20,
            "vat-batch-7": 30,
            "vat-batch-8": 0,
        }
    )
    assert whey_quality_sample_agree["whey_quality_sample_fat_bp_total"] == 150
    cycle_section = section(report, "cycle")
    assert cycle_section["curd_loss_record_period_count"] == 6
    assert cycle_section["make_step_period_count"] == 9
    assert cycle_section["vat_batch_period_count"] == 6
    assert cycle_section["vat_turnaround_period_count"] == 6
    assert cycle_section["whey_quality_sample_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["curd_loss_record_count"] == 2
    assert previous_section["curd_loss_record_lost_grams"] == 11720
    assert previous_section["make_step_count"] == 9
    assert previous_section["make_step_sequence"] == 18
    assert previous_section["period"] == "2026-05"
    assert previous_section["vat_batch_count"] == 2
    assert previous_section["vat_batch_count_delta"] == 4
    assert previous_section["vat_batch_milk_volume_ml"] == 186720
    assert previous_section["vat_turnaround_count"] == 2
    assert previous_section["vat_turnaround_downtime_minutes"] == 3
    assert previous_section["whey_quality_sample_count"] == 2
    assert previous_section["whey_quality_sample_fat_bp"] == 20
    gaps_section = section(report, "gaps")
    assert gaps_section["vat_energy_kwh"] is None
    assert gaps_section["operator_minutes"] is None
    assert gaps_section["cleaning_water_ml"] is None
    assert gaps_section["milk_density_milli"] is None
    basis_section = section(report, "basis")
    assert sorted(basis_section) == (
        [
            "cohort",
            "curd_loss_record",
            "curd_loss_record_agreement",
            "gaps",
            "make_step",
            "previous",
            "vat_batch",
            "vat_turnaround",
            "whey_quality_sample",
            "whey_quality_sample_agreement",
        ]
    )
