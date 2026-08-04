"""Storage integrity: silos, transfers, pasteurisation, cultures, and rennet agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_storage_integrity import storage_integrity_report


def _storage_scenario(seeded: SeedStore) -> None:
    storage_silo_fields = ("name", "capacity_ml", "current_ml", "contents", "location")
    # fmt: off
    storage_silo_rows = (
        ('silo-0', 'name 0', 2000000, 400000, 'empty', 'location 0'),
        ('silo-1', 'name 1', 2666673, 400000, 'raw_milk', 'location 1'),
        ('silo-2', 'name 2', 3333346, 400000, None, None),
        ('silo-3', 'name 3', 4000019, 400000, 'cream', 'location 3'),
        ('silo-4', 'name 4', 4666692, 400000, 'whey', 'location 4'),
        ('silo-5', 'name 5', 5333365, 400000, None, None),
        ('silo-6', 'name 6', 6000038, 400000, 'empty', 'location 6'),
        ('silo-7', 'name 7', 6666711, 400000, 'raw_milk', 'location 7'),
        ('silo-8', 'name 8', 7333384, 400000, None, None),
    )
    # fmt: on
    for silo_row in storage_silo_rows:
        silo_vals = {
            k: v for k, v in zip(storage_silo_fields, silo_row[1:], strict=True) if v is not None
        }
        seeded.make("silo", silo_row[0], **silo_vals)
    storage_silo_transfer_fields = ("from_silo", "to_silo", "volume_ml", "transferred_on", "note")
    # fmt: off
    storage_silo_transfer_rows = (
        ('silo-transfer-0', 'silo-0', 'silo-1', 10000, '2026-05-06', 'note 0'),
        ('silo-transfer-1', 'silo-1', 'silo-2', 20000, '2026-06-02', 'note 1'),
        ('silo-transfer-2', 'silo-2', 'silo-3', 30000, '2026-06-09', None),
        ('silo-transfer-3', 'silo-3', 'silo-4', 10000, '2026-06-16', 'note 3'),
        ('silo-transfer-4', 'silo-4', 'silo-5', 20000, '2026-06-23', 'note 4'),
        ('silo-transfer-5', 'silo-5', 'silo-6', 30000, '2026-06-27', None),
        ('silo-transfer-6', 'silo-6', 'silo-7', 10000, '2026-07-04', 'note 6'),
        ('silo-transfer-7', 'silo-7', 'silo-8', 20000, '2026-06-12', 'note 7'),
        ('silo-transfer-8', 'silo-8', 'silo-0', 30000, '2026-05-20', None),
    )
    # fmt: on
    for stransfer_row in storage_silo_transfer_rows:
        stransfer_vals = {
            k: v
            for k, v in zip(storage_silo_transfer_fields, stransfer_row[1:], strict=True)
            if v is not None
        }
        seeded.make("silo_transfer", stransfer_row[0], **stransfer_vals)
    storage_pasteurisation_run_fields = (
        "silo",
        "run_on",
        "method",
        "temperature_mdeg",
        "hold_seconds",
        "volume_ml",
        "operator_note",
    )
    # fmt: off
    storage_pasteurisation_run_rows = (
        ('pasteurisation-run-0', 'silo-0', '2026-05-06', 'htst', 12000, 3, 50000,
            'operator note 0'),
        ('pasteurisation-run-1', 'silo-1', '2026-06-02', 'batch', 16007, 11, 60000,
            'operator note 1'),
        ('pasteurisation-run-2', 'silo-2', '2026-06-09', None, 20014, 19, 70000, None),
        ('pasteurisation-run-3', 'silo-3', '2026-06-16', 'htst', 24021, 27, 50000,
            'operator note 3'),
        ('pasteurisation-run-4', 'silo-4', '2026-06-23', 'batch', 28028, 35, 60000,
            'operator note 4'),
        ('pasteurisation-run-5', 'silo-5', '2026-06-27', None, 32035, 43, 70000, None),
        ('pasteurisation-run-6', 'silo-6', '2026-07-04', 'htst', 36042, 51, 50000,
            'operator note 6'),
        ('pasteurisation-run-7', 'silo-7', '2026-06-12', 'batch', 40049, 59, 60000,
            'operator note 7'),
        ('pasteurisation-run-8', 'silo-8', '2026-05-20', None, 44056, 67, 70000, None),
    )
    # fmt: on
    for past_row in storage_pasteurisation_run_rows:
        past_vals = {
            k: v
            for k, v in zip(storage_pasteurisation_run_fields, past_row[1:], strict=True)
            if v is not None
        }
        seeded.make("pasteurisation_run", past_row[0], **past_vals)
    storage_starter_culture_fields = (
        "name",
        "supplier_name",
        "received_on",
        "expires_on",
        "doses",
        "strain",
    )
    # fmt: off
    storage_starter_culture_rows = (
        ('starter-culture-0', 'name 0', 'supplier name 0', '2026-05-06', '2026-11-06', 3,
            'strain 0'),
        ('starter-culture-1', 'name 1', 'supplier name 1', '2026-06-02', '2026-12-02', 11,
            'strain 1'),
        ('starter-culture-2', 'name 2', None, '2026-06-09', '2027-01-04', None, None),
        ('starter-culture-3', 'name 3', 'supplier name 3', '2026-06-16', '2026-11-06', 27,
            'strain 3'),
        ('starter-culture-4', 'name 4', 'supplier name 4', '2026-06-23', '2026-12-02', 35,
            'strain 4'),
        ('starter-culture-5', 'name 5', None, '2026-06-27', '2027-01-04', None, None),
        ('starter-culture-6', 'name 6', 'supplier name 6', '2026-07-04', '2026-11-06', 51,
            'strain 6'),
        ('starter-culture-7', 'name 7', 'supplier name 7', '2026-06-12', '2026-12-02', 59,
            'strain 7'),
        ('starter-culture-8', 'name 8', None, '2026-05-20', '2027-01-04', None, None),
    )
    # fmt: on
    for sculture_row in storage_starter_culture_rows:
        sculture_vals = {
            k: v
            for k, v in zip(storage_starter_culture_fields, sculture_row[1:], strict=True)
            if v is not None
        }
        seeded.make("starter_culture", sculture_row[0], **sculture_vals)
    storage_rennet_lot_fields = (
        "name",
        "strength_imcu",
        "received_on",
        "expires_on",
        "remaining_ml",
        "source",
    )
    # fmt: off
    storage_rennet_lot_rows = (
        ('rennet-lot-0', 'name 0', 3, '2026-05-06', '2026-11-06', 40000, 'source 0'),
        ('rennet-lot-1', 'name 1', 11, '2026-06-02', '2026-12-02', 53340, 'source 1'),
        ('rennet-lot-2', 'name 2', None, '2026-06-09', '2027-01-04', None, None),
        ('rennet-lot-3', 'name 3', 27, '2026-06-16', '2026-11-06', 80020, 'source 3'),
        ('rennet-lot-4', 'name 4', 35, '2026-06-23', '2026-12-02', 93360, 'source 4'),
        ('rennet-lot-5', 'name 5', None, '2026-06-27', '2027-01-04', None, None),
        ('rennet-lot-6', 'name 6', 51, '2026-07-04', '2026-11-06', 120040, 'source 6'),
        ('rennet-lot-7', 'name 7', 59, '2026-06-12', '2026-12-02', 133380, 'source 7'),
        ('rennet-lot-8', 'name 8', None, '2026-05-20', '2027-01-04', None, None),
    )
    # fmt: on
    for rlot_row in storage_rennet_lot_rows:
        rlot_vals = {
            k: v
            for k, v in zip(storage_rennet_lot_fields, rlot_row[1:], strict=True)
            if v is not None
        }
        seeded.make("rennet_lot", rlot_row[0], **rlot_vals)
    for silo_transfer_code, silo_transfer_target in [
        ("silo-transfer-1", "cancelled"),
        ("silo-transfer-2", "completed"),
        ("silo-transfer-4", "completed"),
        ("silo-transfer-5", "cancelled"),
        ("silo-transfer-7", "cancelled"),
        ("silo-transfer-8", "completed"),
    ]:
        seeded.move("silo_transfer", silo_transfer_code, silo_transfer_target, actor=QA)
    for pasteurisation_run_code, pasteurisation_run_target in [
        ("pasteurisation-run-1", "failed"),
        ("pasteurisation-run-2", "running"),
        ("pasteurisation-run-4", "running"),
        ("pasteurisation-run-5", "failed"),
        ("pasteurisation-run-7", "failed"),
        ("pasteurisation-run-8", "running"),
    ]:
        seeded.move(
            "pasteurisation_run", pasteurisation_run_code, pasteurisation_run_target, actor=QA
        )
    for starter_culture_code, starter_culture_target in [
        ("starter-culture-1", "used_up"),
        ("starter-culture-2", "archived"),
        ("starter-culture-4", "used_up"),
        ("starter-culture-5", "archived"),
        ("starter-culture-7", "used_up"),
        ("starter-culture-8", "archived"),
    ]:
        seeded.move("starter_culture", starter_culture_code, starter_culture_target, actor=QA)
    for rennet_lot_code, rennet_lot_target in [
        ("rennet-lot-1", "used_up"),
        ("rennet-lot-2", "archived"),
        ("rennet-lot-4", "used_up"),
        ("rennet-lot-5", "archived"),
        ("rennet-lot-7", "used_up"),
        ("rennet-lot-8", "archived"),
    ]:
        seeded.move("rennet_lot", rennet_lot_code, rennet_lot_target, actor=QA)


def test_storage_integrity_previous_month(seeded: SeedStore) -> None:
    _storage_scenario(seeded)
    may_report = storage_integrity_report(seeded, "2026-05")
    assert section(may_report, "silo")["silo_period_count"] == 9
    assert section(may_report, "silo")["silo_live_count"] == 9
    assert section(may_report, "silo_transfer")["stransfer_period_count"] == 2
    assert section(may_report, "silo_transfer")["stransfer_live_count"] == 1
    assert section(may_report, "pasteurisation_run")["past_period_count"] == 2
    assert section(may_report, "pasteurisation_run")["past_live_count"] == 2
    assert section(may_report, "starter_culture")["sculture_period_count"] == 2
    assert section(may_report, "starter_culture")["sculture_live_count"] == 1
    assert section(may_report, "rennet_lot")["rlot_period_count"] == 2
    assert section(may_report, "rennet_lot")["rlot_live_count"] == 1
