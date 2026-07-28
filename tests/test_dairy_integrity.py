"""Dairy integrity: cream, churns, yoghurt, separators, and whey contracts agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_dairy_integrity import dairy_integrity_report


def _dairy_scenario(seeded: SeedStore) -> None:
    dairy_silo_fields = ("name", "capacity_ml", "current_ml", "contents", "location")
    # fmt: off
    dairy_silo_rows = (
        ('silo-0', 'name 0', 2000000, 500000, 'empty', 'location 0'),
        ('silo-1', 'name 1', 2666673, 500000, 'raw_milk', 'location 1'),
    )
    # fmt: on
    for silo_row in dairy_silo_rows:
        silo_vals = {
            k: v for k, v in zip(dairy_silo_fields, silo_row[1:], strict=True) if v is not None
        }
        seeded.make("silo", silo_row[0], **silo_vals)
    dairy_cream_batch_fields = ("silo", "separated_on", "input_ml", "cream_ml", "skim_ml", "fat_bp")
    # fmt: off
    dairy_cream_batch_rows = (
        ('cream-batch-0', 'silo-0', '2026-05-06', 200000, 20000, 180000, 4000),
        ('cream-batch-1', 'silo-1', '2026-06-02', 220000, 22000, 198000, 4000),
        ('cream-batch-2', 'silo-0', '2026-06-09', 240000, 24000, 216000, 4000),
        ('cream-batch-3', 'silo-1', '2026-06-16', 200000, 20000, 180000, 4000),
        ('cream-batch-4', 'silo-0', '2026-06-23', 220000, 22000, 198000, 4000),
        ('cream-batch-5', 'silo-1', '2026-06-27', 240000, 24000, 216000, 4000),
        ('cream-batch-6', 'silo-0', '2026-07-04', 200000, 20000, 180000, 4000),
        ('cream-batch-7', 'silo-1', '2026-06-12', 220000, 22000, 198000, 4000),
        ('cream-batch-8', 'silo-0', '2026-05-20', 240000, 24000, 216000, 4000),
    )
    # fmt: on
    for cbatch_row in dairy_cream_batch_rows:
        cbatch_vals = {
            k: v
            for k, v in zip(dairy_cream_batch_fields, cbatch_row[1:], strict=True)
            if v is not None
        }
        seeded.make("cream_batch", cbatch_row[0], **cbatch_vals)
    dairy_butter_churn_fields = (
        "cream_batch",
        "churned_on",
        "butter_grams",
        "buttermilk_ml",
        "salt_bp",
    )
    # fmt: off
    dairy_butter_churn_rows = (
        ('butter-churn-0', 'cream-batch-0', '2026-05-06', 2500, 40000, 900),
        ('butter-churn-1', 'cream-batch-1', '2026-06-02', 3340, 53340, 1207),
        ('butter-churn-2', 'cream-batch-2', '2026-06-09', 4180, None, None),
        ('butter-churn-3', 'cream-batch-3', '2026-06-16', 5020, 80020, 1821),
        ('butter-churn-4', 'cream-batch-4', '2026-06-23', 5860, 93360, 2128),
        ('butter-churn-5', 'cream-batch-5', '2026-06-27', 6700, None, None),
        ('butter-churn-6', 'cream-batch-6', '2026-07-04', 7540, 120040, 2742),
        ('butter-churn-7', 'cream-batch-7', '2026-06-12', 8380, 133380, 3049),
        ('butter-churn-8', 'cream-batch-8', '2026-05-20', 9220, None, None),
    )
    # fmt: on
    for bchurn_row in dairy_butter_churn_rows:
        bchurn_vals = {
            k: v
            for k, v in zip(dairy_butter_churn_fields, bchurn_row[1:], strict=True)
            if v is not None
        }
        seeded.make("butter_churn", bchurn_row[0], **bchurn_vals)
    dairy_yoghurt_batch_fields = (
        "silo",
        "cultured_on",
        "milk_ml",
        "incubation_minutes",
        "final_ph_milli",
    )
    # fmt: off
    dairy_yoghurt_batch_rows = (
        ('yoghurt-batch-0', 'silo-0', '2026-05-06', 40000, 3, 4400),
        ('yoghurt-batch-1', 'silo-1', '2026-06-02', 53340, 11, 4400),
        ('yoghurt-batch-2', 'silo-0', '2026-06-09', 66680, None, 4400),
        ('yoghurt-batch-3', 'silo-1', '2026-06-16', 80020, 27, 4400),
        ('yoghurt-batch-4', 'silo-0', '2026-06-23', 93360, 35, 4400),
        ('yoghurt-batch-5', 'silo-1', '2026-06-27', 106700, None, 4400),
        ('yoghurt-batch-6', 'silo-0', '2026-07-04', 120040, 51, 4400),
        ('yoghurt-batch-7', 'silo-1', '2026-06-12', 133380, 59, 4400),
        ('yoghurt-batch-8', 'silo-0', '2026-05-20', 146720, None, 4400),
    )
    # fmt: on
    for ybatch_row in dairy_yoghurt_batch_rows:
        ybatch_vals = {
            k: v
            for k, v in zip(dairy_yoghurt_batch_fields, ybatch_row[1:], strict=True)
            if v is not None
        }
        seeded.make("yoghurt_batch", ybatch_row[0], **ybatch_vals)
    dairy_separator_run_fields = (
        "silo",
        "run_on",
        "input_ml",
        "cream_ml",
        "skim_ml",
        "sludge_ml",
        "fat_in_bp",
        "fat_cream_bp",
        "fat_skim_bp",
    )
    # fmt: off
    dairy_separator_run_rows = (
        ('separator-run-0', 'silo-0', '2026-05-06', 300000, 30000, 269000, 1000, 400, 3200, 5),
        ('separator-run-1', 'silo-1', '2026-06-02', 330000, 33000, 295000, 2000, 410, 3300, 6),
        ('separator-run-2', 'silo-0', '2026-06-09', 360000, 36000, 321000, 3000, 420, 3400, 7),
        ('separator-run-3', 'silo-1', '2026-06-16', 300000, 30000, 269000, 1000, 400, 3200, 5),
        ('separator-run-4', 'silo-0', '2026-06-23', 330000, 33000, 295000, 2000, 410, 3300, 6),
        ('separator-run-5', 'silo-1', '2026-06-27', 360000, 36000, 321000, 3000, 420, 3400, 7),
        ('separator-run-6', 'silo-0', '2026-07-04', 300000, 30000, 269000, 1000, 400, 3200, 5),
        ('separator-run-7', 'silo-1', '2026-06-12', 330000, 33000, 295000, 2000, 410, 3300, 6),
        ('separator-run-8', 'silo-0', '2026-05-20', 360000, 36000, 321000, 3000, 420, 3400, 7),
    )
    # fmt: on
    for srun_row in dairy_separator_run_rows:
        srun_vals = {
            k: v
            for k, v in zip(dairy_separator_run_fields, srun_row[1:], strict=True)
            if v is not None
        }
        seeded.make("separator_run", srun_row[0], **srun_vals)
    dairy_whey_contract_fields = (
        "buyer",
        "price_cents_per_1000l",
        "starts_on",
        "ends_on",
        "min_monthly_ml",
    )
    # fmt: off
    dairy_whey_contract_rows = (
        ('whey-contract-0', 'buyer 0', 40, '2026-05-06', '2027-05-06', 40000),
        ('whey-contract-1', 'buyer 1', 60, '2026-06-02', '2027-06-02', 53340),
        ('whey-contract-2', 'buyer 2', 80, '2026-06-09', '2027-07-04', None),
        ('whey-contract-3', 'buyer 3', 100, '2026-06-16', '2027-05-06', 80020),
        ('whey-contract-4', 'buyer 4', 120, '2026-06-23', '2027-06-02', 93360),
        ('whey-contract-5', 'buyer 5', 140, '2026-06-27', '2027-07-04', None),
        ('whey-contract-6', 'buyer 6', 160, '2026-07-04', '2027-05-06', 120040),
        ('whey-contract-7', 'buyer 7', 180, '2026-06-12', '2027-06-02', 133380),
        ('whey-contract-8', 'buyer 8', 200, '2026-05-20', '2027-07-04', None),
    )
    # fmt: on
    for wcontract_row in dairy_whey_contract_rows:
        wcontract_vals = {
            k: v
            for k, v in zip(dairy_whey_contract_fields, wcontract_row[1:], strict=True)
            if v is not None
        }
        seeded.make("whey_contract", wcontract_row[0], **wcontract_vals)
    for butter_churn_code, butter_churn_target in [
        ("butter-churn-1", "discarded"),
        ("butter-churn-2", "packed"),
        ("butter-churn-4", "packed"),
        ("butter-churn-5", "discarded"),
        ("butter-churn-7", "discarded"),
        ("butter-churn-8", "packed"),
    ]:
        seeded.move("butter_churn", butter_churn_code, butter_churn_target, actor=QA)
    for yoghurt_batch_code, yoghurt_batch_target in [
        ("yoghurt-batch-1", "discarded"),
        ("yoghurt-batch-2", "set"),
        ("yoghurt-batch-4", "set"),
        ("yoghurt-batch-5", "discarded"),
        ("yoghurt-batch-7", "discarded"),
        ("yoghurt-batch-8", "set"),
    ]:
        seeded.move("yoghurt_batch", yoghurt_batch_code, yoghurt_batch_target, actor=QA)
    for separator_run_code, separator_run_target in [
        ("separator-run-1", "void"),
        ("separator-run-2", "void"),
        ("separator-run-4", "void"),
        ("separator-run-5", "void"),
        ("separator-run-7", "void"),
        ("separator-run-8", "void"),
    ]:
        seeded.move("separator_run", separator_run_code, separator_run_target, actor=QA)
    for whey_contract_code, whey_contract_target in [
        ("whey-contract-1", "terminated"),
        ("whey-contract-2", "active"),
        ("whey-contract-4", "active"),
        ("whey-contract-5", "terminated"),
        ("whey-contract-7", "terminated"),
        ("whey-contract-8", "active"),
    ]:
        seeded.move("whey_contract", whey_contract_code, whey_contract_target, actor=QA)


def test_dairy_integrity_previous_month(seeded: SeedStore) -> None:
    _dairy_scenario(seeded)
    may_report = dairy_integrity_report(seeded, "2026-05")
    assert section(may_report, "cream_batch")["cbatch_period_count"] == 2
    assert section(may_report, "cream_batch")["cbatch_live_count"] == 0
    assert section(may_report, "butter_churn")["bchurn_period_count"] == 2
    assert section(may_report, "butter_churn")["bchurn_live_count"] == 1
    assert section(may_report, "yoghurt_batch")["ybatch_period_count"] == 2
    assert section(may_report, "yoghurt_batch")["ybatch_live_count"] == 2
    assert section(may_report, "separator_run")["srun_period_count"] == 2
    assert section(may_report, "separator_run")["srun_live_count"] == 1
    assert section(may_report, "whey_contract")["wcontract_period_count"] == 2
    assert section(may_report, "whey_contract")["wcontract_live_count"] == 2
