"""Moulding integrity: runs, press cycles, brine, and immersions agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_moulding_integrity import moulding_integrity_report


def _moulding_scenario(seeded: SeedStore) -> None:
    moulding_cheese_vat_fields = ("name", "capacity_ml", "location")
    # fmt: off
    moulding_cheese_vat_rows = (
        ('cheese-vat-0', 'name 0', 2000000, 'location 0'),
        ('cheese-vat-1', 'name 1', 3000000, 'location 1'),
    )
    # fmt: on
    for cvat_row in moulding_cheese_vat_rows:
        cvat_vals = {
            k: v
            for k, v in zip(moulding_cheese_vat_fields, cvat_row[1:], strict=True)
            if v is not None
        }
        seeded.make("cheese_vat", cvat_row[0], **cvat_vals)
    moulding_vat_batch_fields = ("vat", "cheese_style", "started_on", "milk_volume_ml")
    # fmt: off
    moulding_vat_batch_rows = (
        ('vat-batch-0', 'cheese-vat-0', 'cheese style 0', '2026-05-06', 40000),
        ('vat-batch-1', 'cheese-vat-1', 'cheese style 1', '2026-06-02', 53340),
        ('vat-batch-2', 'cheese-vat-0', 'cheese style 2', '2026-06-09', 66680),
    )
    # fmt: on
    for vbatch_row in moulding_vat_batch_rows:
        vbatch_vals = {
            k: v
            for k, v in zip(moulding_vat_batch_fields, vbatch_row[1:], strict=True)
            if v is not None
        }
        seeded.make("vat_batch", vbatch_row[0], **vbatch_vals)
    moulding_run_fields = (
        "batch",
        "moulded_on",
        "mould_count",
        "wheel_weight_grams",
        "total_grams",
        "mould_type",
    )
    # fmt: off
    moulding_run_rows = (
        ('moulding-run-0', 'vat-batch-0', '2026-05-06', 3, 2500, 7500, 'mould type 0'),
        ('moulding-run-1', 'vat-batch-1', '2026-06-02', 4, 2500, 10000, 'mould type 1'),
        ('moulding-run-2', 'vat-batch-2', '2026-06-09', 5, 2500, 12500, None),
        ('moulding-run-3', 'vat-batch-0', '2026-06-16', 6, 2500, 15000, 'mould type 3'),
        ('moulding-run-4', 'vat-batch-1', '2026-06-23', 7, 2500, 17500, 'mould type 4'),
        ('moulding-run-5', 'vat-batch-2', '2026-06-27', 8, 2500, 20000, None),
        ('moulding-run-6', 'vat-batch-0', '2026-07-04', 9, 2500, 22500, 'mould type 6'),
        ('moulding-run-7', 'vat-batch-1', '2026-06-12', 10, 2500, 25000, 'mould type 7'),
        ('moulding-run-8', 'vat-batch-2', '2026-05-20', 11, 2500, 27500, None),
    )
    # fmt: on
    for mrun_row in moulding_run_rows:
        mrun_vals = {
            k: v for k, v in zip(moulding_run_fields, mrun_row[1:], strict=True) if v is not None
        }
        seeded.make("moulding_run", mrun_row[0], **mrun_vals)
    press_cycle_fields = ("run", "sequence", "pressure_kpa", "minutes", "actual_minutes")
    # fmt: off
    press_cycle_rows = (
        ('press-cycle-0', 'moulding-run-0', 3, 3, 3, 3),
        ('press-cycle-1', 'moulding-run-1', 11, 11, 11, 11),
        ('press-cycle-2', 'moulding-run-2', 19, 19, 19, None),
        ('press-cycle-3', 'moulding-run-3', 27, 27, 27, 27),
        ('press-cycle-4', 'moulding-run-4', 35, 35, 35, 35),
        ('press-cycle-5', 'moulding-run-5', 43, 43, 43, None),
        ('press-cycle-6', 'moulding-run-6', 51, 51, 51, 51),
        ('press-cycle-7', 'moulding-run-7', 59, 59, 59, 59),
        ('press-cycle-8', 'moulding-run-8', 67, 67, 67, None),
    )
    # fmt: on
    for pcycle_row in press_cycle_rows:
        pcycle_vals = {
            k: v for k, v in zip(press_cycle_fields, pcycle_row[1:], strict=True) if v is not None
        }
        seeded.make("press_cycle", pcycle_row[0], **pcycle_vals)
    brine_batch_fields = (
        "name",
        "concentration_bp",
        "volume_ml",
        "made_on",
        "reuse_count",
        "max_reuses",
    )
    # fmt: off
    brine_batch_rows = (
        ('brine-batch-0', 'name 0', 2100, 40000, '2026-05-06', 0, 20),
        ('brine-batch-1', 'name 1', 2200, 53340, '2026-06-02', 0, 20),
        ('brine-batch-2', 'name 2', 2300, 66680, '2026-06-09', None, None),
        ('brine-batch-3', 'name 3', 2400, 80020, '2026-06-16', 0, 20),
        ('brine-batch-4', 'name 4', 2500, 93360, '2026-06-23', 0, 20),
        ('brine-batch-5', 'name 5', 2600, 106700, '2026-06-27', None, None),
        ('brine-batch-6', 'name 6', 2100, 120040, '2026-07-04', 0, 20),
        ('brine-batch-7', 'name 7', 2200, 133380, '2026-06-12', 0, 20),
        ('brine-batch-8', 'name 8', 2300, 146720, '2026-05-20', None, None),
    )
    # fmt: on
    for bbatch_row in brine_batch_rows:
        bbatch_vals = {
            k: v for k, v in zip(brine_batch_fields, bbatch_row[1:], strict=True) if v is not None
        }
        seeded.make("brine_batch", bbatch_row[0], **bbatch_vals)
    brine_immersion_fields = (
        "brine",
        "run",
        "wheel_count",
        "immersed_on",
        "planned_hours",
        "removed_on",
    )
    # fmt: off
    brine_immersion_rows = (
        ('brine-immersion-0', 'brine-batch-0', 'moulding-run-0', 1, '2026-05-06', 12,
            '2026-05-06'),
        ('brine-immersion-1', 'brine-batch-1', 'moulding-run-1', 2, '2026-06-02', 18,
            '2026-06-02'),
        ('brine-immersion-2', 'brine-batch-2', 'moulding-run-2', 3, '2026-06-09', 24,
            '2026-06-09'),
        ('brine-immersion-3', 'brine-batch-3', 'moulding-run-3', 1, '2026-06-16', 12,
            '2026-06-16'),
        ('brine-immersion-4', 'brine-batch-4', 'moulding-run-4', 2, '2026-06-23', 18,
            '2026-06-23'),
        ('brine-immersion-5', 'brine-batch-5', 'moulding-run-5', 3, '2026-06-27', 24,
            '2026-06-27'),
        ('brine-immersion-6', 'brine-batch-6', 'moulding-run-6', 1, '2026-07-04', 12,
            '2026-07-04'),
        ('brine-immersion-7', 'brine-batch-7', 'moulding-run-7', 2, '2026-06-12', 18,
            '2026-06-12'),
        ('brine-immersion-8', 'brine-batch-8', 'moulding-run-8', 3, '2026-05-20', 24,
            '2026-05-20'),
    )
    # fmt: on
    for bimmersion_row in brine_immersion_rows:
        bimmersion_vals = {
            k: v
            for k, v in zip(brine_immersion_fields, bimmersion_row[1:], strict=True)
            if v is not None
        }
        seeded.make("brine_immersion", bimmersion_row[0], **bimmersion_vals)
    brine_test_fields = ("brine", "tested_on", "concentration_bp", "action", "salt_added_grams")
    # fmt: off
    brine_test_rows = (
        ('brine-test-0', 'brine-batch-0', '2026-05-06', 2050, 'none', 2500),
        ('brine-test-1', 'brine-batch-1', '2026-06-02', 2150, 'salt_added', 3340),
        ('brine-test-2', 'brine-batch-2', '2026-06-09', 2250, None, None),
        ('brine-test-3', 'brine-batch-3', '2026-06-16', 2350, 'replaced', 5020),
        ('brine-test-4', 'brine-batch-4', '2026-06-23', 2450, 'none', 5860),
        ('brine-test-5', 'brine-batch-5', '2026-06-27', 2550, None, None),
        ('brine-test-6', 'brine-batch-6', '2026-07-04', 2050, 'water_added', 7540),
        ('brine-test-7', 'brine-batch-7', '2026-06-12', 2150, 'replaced', 8380),
        ('brine-test-8', 'brine-batch-8', '2026-05-20', 2250, None, None),
    )
    # fmt: on
    for btest_row in brine_test_rows:
        btest_vals = {
            k: v for k, v in zip(brine_test_fields, btest_row[1:], strict=True) if v is not None
        }
        seeded.make("brine_test", btest_row[0], **btest_vals)
    for moulding_run_code, moulding_run_target in [
        ("moulding-run-1", "abandoned"),
        ("moulding-run-2", "moulding"),
        ("moulding-run-4", "moulding"),
        ("moulding-run-5", "abandoned"),
        ("moulding-run-7", "abandoned"),
        ("moulding-run-8", "moulding"),
    ]:
        seeded.move("moulding_run", moulding_run_code, moulding_run_target, actor=QA)
    for press_cycle_code, press_cycle_target in [
        ("press-cycle-1", "skipped"),
        ("press-cycle-2", "done"),
        ("press-cycle-4", "done"),
        ("press-cycle-5", "skipped"),
        ("press-cycle-7", "skipped"),
        ("press-cycle-8", "done"),
    ]:
        seeded.move("press_cycle", press_cycle_code, press_cycle_target, actor=QA)
    for brine_batch_code, brine_batch_target in [
        ("brine-batch-1", "archived"),
        ("brine-batch-2", "spent"),
        ("brine-batch-4", "spent"),
        ("brine-batch-5", "archived"),
        ("brine-batch-7", "archived"),
        ("brine-batch-8", "spent"),
    ]:
        seeded.move("brine_batch", brine_batch_code, brine_batch_target, actor=QA)
    for brine_immersion_code, brine_immersion_target in [
        ("brine-immersion-1", "void"),
        ("brine-immersion-2", "removed"),
        ("brine-immersion-4", "removed"),
        ("brine-immersion-5", "void"),
        ("brine-immersion-7", "void"),
        ("brine-immersion-8", "removed"),
    ]:
        seeded.move("brine_immersion", brine_immersion_code, brine_immersion_target, actor=QA)
    for brine_test_code, brine_test_target in [
        ("brine-test-1", "void"),
        ("brine-test-2", "void"),
        ("brine-test-4", "void"),
        ("brine-test-5", "void"),
        ("brine-test-7", "void"),
        ("brine-test-8", "void"),
    ]:
        seeded.move("brine_test", brine_test_code, brine_test_target, actor=QA)


def test_moulding_integrity_previous_month(seeded: SeedStore) -> None:
    _moulding_scenario(seeded)
    may_report = moulding_integrity_report(seeded, "2026-05")
    assert section(may_report, "moulding_run")["mrun_period_count"] == 2
    assert section(may_report, "moulding_run")["mrun_live_count"] == 1
    assert section(may_report, "press_cycle")["pcycle_period_count"] == 9
    assert section(may_report, "press_cycle")["pcycle_live_count"] == 3
    assert section(may_report, "brine_batch")["bbatch_period_count"] == 2
    assert section(may_report, "brine_batch")["bbatch_live_count"] == 1
    assert section(may_report, "brine_immersion")["bimmersion_period_count"] == 2
    assert section(may_report, "brine_immersion")["bimmersion_live_count"] == 1
    assert section(may_report, "brine_test")["btest_period_count"] == 2
    assert section(may_report, "brine_test")["btest_live_count"] == 1
