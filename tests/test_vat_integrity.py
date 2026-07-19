"""Vat integrity: batches, make steps, curd loss, whey, and turnarounds agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_vat_integrity import vat_integrity_report


def _vat_scenario(seeded: SeedStore) -> None:
    vat_cheese_vat_fields = ("name", "capacity_ml", "location")
    # fmt: off
    vat_cheese_vat_rows = (
        ('cheese-vat-0', 'name 0', 2000000, 'location 0'),
        ('cheese-vat-1', 'name 1', 2666673, 'location 1'),
    )
    # fmt: on
    for cvat_row in vat_cheese_vat_rows:
        cvat_vals = {
            k: v for k, v in zip(vat_cheese_vat_fields, cvat_row[1:], strict=True) if v is not None
        }
        seeded.make("cheese_vat", cvat_row[0], **cvat_vals)
    vat_vat_batch_fields = (
        "vat",
        "cheese_style",
        "started_on",
        "milk_volume_ml",
        "milk_fat_bp",
        "milk_protein_bp",
        "expected_yield_bp",
    )
    # fmt: off
    vat_vat_batch_rows = (
        ('vat-batch-0', 'cheese-vat-0', 'cheese style 0', '2026-05-06', 40000, 380, 320, 900),
        ('vat-batch-1', 'cheese-vat-1', 'cheese style 1', '2026-06-02', 53340, 390, 330, 1207),
        ('vat-batch-2', 'cheese-vat-0', 'cheese style 2', '2026-06-09', 66680, None, None,
            None),
        ('vat-batch-3', 'cheese-vat-1', 'cheese style 3', '2026-06-16', 80020, 410, 320, 1821),
        ('vat-batch-4', 'cheese-vat-0', 'cheese style 4', '2026-06-23', 93360, 420, 330, 2128),
        ('vat-batch-5', 'cheese-vat-1', 'cheese style 5', '2026-06-27', 106700, None, None,
            None),
        ('vat-batch-6', 'cheese-vat-0', 'cheese style 6', '2026-07-04', 120040, 380, 320,
            2742),
        ('vat-batch-7', 'cheese-vat-1', 'cheese style 7', '2026-06-12', 133380, 390, 330,
            3049),
        ('vat-batch-8', 'cheese-vat-0', 'cheese style 8', '2026-05-20', 146720, None, None,
            None),
    )
    # fmt: on
    for vbatch_row in vat_vat_batch_rows:
        vbatch_vals = {
            k: v for k, v in zip(vat_vat_batch_fields, vbatch_row[1:], strict=True) if v is not None
        }
        seeded.make("vat_batch", vbatch_row[0], **vbatch_vals)
    make_sheet_fields = ("batch", "maker", "notes")
    # fmt: off
    make_sheet_rows = (
        ('make-sheet-0', 'vat-batch-0', 'maker 0', 'notes 0'),
        ('make-sheet-1', 'vat-batch-1', 'maker 1', 'notes 1'),
        ('make-sheet-2', 'vat-batch-2', 'maker 2', None),
        ('make-sheet-3', 'vat-batch-3', 'maker 3', 'notes 3'),
        ('make-sheet-4', 'vat-batch-4', 'maker 4', 'notes 4'),
        ('make-sheet-5', 'vat-batch-5', 'maker 5', None),
        ('make-sheet-6', 'vat-batch-6', 'maker 6', 'notes 6'),
        ('make-sheet-7', 'vat-batch-7', 'maker 7', 'notes 7'),
        ('make-sheet-8', 'vat-batch-8', 'maker 8', None),
    )
    # fmt: on
    for msheet_row in make_sheet_rows:
        msheet_vals = {
            k: v for k, v in zip(make_sheet_fields, msheet_row[1:], strict=True) if v is not None
        }
        seeded.make("make_sheet", msheet_row[0], **msheet_vals)
    make_step_fields = ("sheet", "step_name", "sequence", "planned_minutes", "actual_minutes")
    # fmt: off
    make_step_rows = (
        ('make-step-0', 'make-sheet-0', 'fill', 1, 3, 3),
        ('make-step-1', 'make-sheet-1', 'culture', 2, 11, 11),
        ('make-step-2', 'make-sheet-2', 'rennet', 3, None, None),
        ('make-step-3', 'make-sheet-3', 'cut', 1, 27, 27),
        ('make-step-4', 'make-sheet-4', 'cook', 2, 35, 35),
        ('make-step-5', 'make-sheet-5', 'drain', 3, None, None),
        ('make-step-6', 'make-sheet-6', 'mould', 1, 51, 51),
        ('make-step-7', 'make-sheet-7', 'press', 2, 59, 59),
        ('make-step-8', 'make-sheet-8', 'brine', 3, None, None),
    )
    # fmt: on
    for mstep_row in make_step_rows:
        mstep_vals = {
            k: v for k, v in zip(make_step_fields, mstep_row[1:], strict=True) if v is not None
        }
        seeded.make("make_step", mstep_row[0], **mstep_vals)
    curd_loss_record_fields = (
        "batch",
        "stage",
        "lost_grams",
        "recovered_grams",
        "recorded_on",
        "notes",
    )
    # fmt: off
    curd_loss_record_rows = (
        ('curd-loss-record-0', 'vat-batch-0', 'cutting', 2500, 100, '2026-05-06', 'notes 0'),
        ('curd-loss-record-1', 'vat-batch-1', 'cooking', 3340, 200, '2026-06-02', 'notes 1'),
        ('curd-loss-record-2', 'vat-batch-2', 'draining', 4180, None, '2026-06-09', None),
        ('curd-loss-record-3', 'vat-batch-3', 'moulding', 5020, 100, '2026-06-16', 'notes 3'),
        ('curd-loss-record-4', 'vat-batch-4', 'pressing', 5860, 200, '2026-06-23', 'notes 4'),
        ('curd-loss-record-5', 'vat-batch-5', 'cutting', 6700, None, '2026-06-27', None),
        ('curd-loss-record-6', 'vat-batch-6', 'cooking', 7540, 100, '2026-07-04', 'notes 6'),
        ('curd-loss-record-7', 'vat-batch-7', 'draining', 8380, 200, '2026-06-12', 'notes 7'),
        ('curd-loss-record-8', 'vat-batch-8', 'moulding', 9220, None, '2026-05-20', None),
    )
    # fmt: on
    for clossrecord_row in curd_loss_record_rows:
        clossrecord_vals = {
            k: v
            for k, v in zip(curd_loss_record_fields, clossrecord_row[1:], strict=True)
            if v is not None
        }
        seeded.make("curd_loss_record", clossrecord_row[0], **clossrecord_vals)
    whey_quality_sample_fields = ("batch", "sampled_on", "fat_bp", "protein_bp", "disposition")
    # fmt: off
    whey_quality_sample_rows = (
        ('whey-quality-sample-0', 'vat-batch-0', '2026-05-06', 20, 80, 'reuse'),
        ('whey-quality-sample-1', 'vat-batch-1', '2026-06-02', 30, 90, 'animal_feed'),
        ('whey-quality-sample-2', 'vat-batch-2', '2026-06-09', None, None, 'dispose'),
        ('whey-quality-sample-3', 'vat-batch-3', '2026-06-16', 20, 80, 'reuse'),
        ('whey-quality-sample-4', 'vat-batch-4', '2026-06-23', 30, 90, 'animal_feed'),
        ('whey-quality-sample-5', 'vat-batch-5', '2026-06-27', None, None, 'dispose'),
        ('whey-quality-sample-6', 'vat-batch-6', '2026-07-04', 20, 80, 'reuse'),
        ('whey-quality-sample-7', 'vat-batch-7', '2026-06-12', 30, 90, 'animal_feed'),
        ('whey-quality-sample-8', 'vat-batch-8', '2026-05-20', None, None, 'dispose'),
    )
    # fmt: on
    for wqualitysample_row in whey_quality_sample_rows:
        wqualitysample_vals = {
            k: v
            for k, v in zip(whey_quality_sample_fields, wqualitysample_row[1:], strict=True)
            if v is not None
        }
        seeded.make("whey_quality_sample", wqualitysample_row[0], **wqualitysample_vals)
    vat_turnaround_fields = (
        "vat",
        "batch",
        "drained_on",
        "cleaned_on",
        "next_fill_on",
        "downtime_minutes",
        "cleaning",
    )
    # fmt: off
    vat_turnaround_rows = (
        ('vat-turnaround-0', 'cheese-vat-0', 'vat-batch-0', '2026-05-06', '2026-05-07',
            '2026-05-08', 3, 'cip'),
        ('vat-turnaround-1', 'cheese-vat-1', 'vat-batch-1', '2026-06-02', '2026-06-03',
            '2026-06-04', 11, 'manual'),
        ('vat-turnaround-2', 'cheese-vat-0', 'vat-batch-2', '2026-06-09', '2026-06-10',
            '2026-06-11', None, 'caustic_soak'),
        ('vat-turnaround-3', 'cheese-vat-1', 'vat-batch-3', '2026-06-16', '2026-06-17',
            '2026-06-18', 27, 'acid_wash'),
        ('vat-turnaround-4', 'cheese-vat-0', 'vat-batch-4', '2026-06-23', '2026-06-24',
            '2026-06-25', 35, 'cip'),
        ('vat-turnaround-5', 'cheese-vat-1', 'vat-batch-5', '2026-06-27', '2026-06-28',
            '2026-06-29', None, 'manual'),
        ('vat-turnaround-6', 'cheese-vat-0', 'vat-batch-6', '2026-07-04', '2026-07-05',
            '2026-07-06', 51, 'caustic_soak'),
        ('vat-turnaround-7', 'cheese-vat-1', 'vat-batch-7', '2026-06-12', '2026-06-13',
            '2026-06-14', 59, 'acid_wash'),
        ('vat-turnaround-8', 'cheese-vat-0', 'vat-batch-8', '2026-05-20', '2026-05-21',
            '2026-05-22', None, 'cip'),
    )
    # fmt: on
    for vturnaround_row in vat_turnaround_rows:
        vturnaround_vals = {
            k: v
            for k, v in zip(vat_turnaround_fields, vturnaround_row[1:], strict=True)
            if v is not None
        }
        seeded.make("vat_turnaround", vturnaround_row[0], **vturnaround_vals)
    for vat_batch_code, vat_batch_target in [
        ("vat-batch-1", "abandoned"),
        ("vat-batch-2", "filling"),
        ("vat-batch-4", "filling"),
        ("vat-batch-5", "abandoned"),
        ("vat-batch-7", "abandoned"),
        ("vat-batch-8", "filling"),
    ]:
        seeded.move("vat_batch", vat_batch_code, vat_batch_target, actor=QA)
    for make_sheet_code, make_sheet_target in [
        ("make-sheet-1", "in_progress"),
        ("make-sheet-2", "in_progress"),
        ("make-sheet-4", "in_progress"),
        ("make-sheet-5", "in_progress"),
        ("make-sheet-7", "in_progress"),
        ("make-sheet-8", "in_progress"),
    ]:
        seeded.move("make_sheet", make_sheet_code, make_sheet_target, actor=QA)
    for make_step_code, make_step_target in [
        ("make-step-1", "skipped"),
        ("make-step-2", "done"),
        ("make-step-4", "done"),
        ("make-step-5", "skipped"),
        ("make-step-7", "skipped"),
        ("make-step-8", "done"),
    ]:
        seeded.move("make_step", make_step_code, make_step_target, actor=QA)
    for curd_loss_record_code, curd_loss_record_target in [
        ("curd-loss-record-1", "void"),
        ("curd-loss-record-2", "confirmed"),
        ("curd-loss-record-4", "confirmed"),
        ("curd-loss-record-5", "void"),
        ("curd-loss-record-7", "void"),
        ("curd-loss-record-8", "confirmed"),
    ]:
        seeded.move("curd_loss_record", curd_loss_record_code, curd_loss_record_target, actor=QA)
    for whey_quality_sample_code, whey_quality_sample_target in [
        ("whey-quality-sample-1", "held"),
        ("whey-quality-sample-2", "cleared"),
        ("whey-quality-sample-4", "cleared"),
        ("whey-quality-sample-5", "held"),
        ("whey-quality-sample-7", "held"),
        ("whey-quality-sample-8", "cleared"),
    ]:
        seeded.move(
            "whey_quality_sample", whey_quality_sample_code, whey_quality_sample_target, actor=QA
        )
    for vat_turnaround_code, vat_turnaround_target in [
        ("vat-turnaround-1", "void"),
        ("vat-turnaround-2", "reviewed"),
        ("vat-turnaround-4", "reviewed"),
        ("vat-turnaround-5", "void"),
        ("vat-turnaround-7", "void"),
        ("vat-turnaround-8", "reviewed"),
    ]:
        seeded.move("vat_turnaround", vat_turnaround_code, vat_turnaround_target, actor=QA)


def test_vat_integrity_previous_month(seeded: SeedStore) -> None:
    _vat_scenario(seeded)
    may_report = vat_integrity_report(seeded, "2026-05")
    assert section(may_report, "vat_batch")["vbatch_period_count"] == 2
    assert section(may_report, "vat_batch")["vbatch_live_count"] == 1
    assert section(may_report, "make_step")["mstep_period_count"] == 9
    assert section(may_report, "make_step")["mstep_live_count"] == 3
    assert section(may_report, "curd_loss_record")["clossrecord_period_count"] == 2
    assert section(may_report, "curd_loss_record")["clossrecord_live_count"] == 1
    assert section(may_report, "whey_quality_sample")["wqualitysample_period_count"] == 2
    assert section(may_report, "whey_quality_sample")["wqualitysample_live_count"] == 1
    assert section(may_report, "vat_turnaround")["vturnaround_period_count"] == 2
    assert section(may_report, "vat_turnaround")["vturnaround_live_count"] == 1
