"""Dairy integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_dairy_integrity import _dairy_scenario

from creamline.domain_dairy_integrity import dairy_integrity_report


def test_dairy_integrity_cells(seeded: SeedStore) -> None:
    _dairy_scenario(seeded)
    report = dairy_integrity_report(seeded, "2026-06")
    cream_batch_cells = section(report, "cream_batch")["by_silo"]
    assert isinstance(cream_batch_cells, dict)
    # fmt: off
    assert cream_batch_cells["silo-0"] == {
        'cbatch_by_status': {'churned': 2}, 'cbatch_codes': ['cream-batch-2',
        'cream-batch-4'], 'cbatch_count': 2, 'cbatch_cream_ml_total': 46000,
        'cbatch_input_ml_mean': 230000, 'cbatch_input_ml_total': 460000,
        'cbatch_live': 0, 'cbatch_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert section(report, "cream_batch")["cbatch_status_matrix"] == {
        'silo-0|churned': 2, 'silo-1|churned': 4,
    }
    # fmt: on
    butter_churn_cells = section(report, "butter_churn")["by_cream_batch"]
    assert isinstance(butter_churn_cells, dict)
    # fmt: off
    assert butter_churn_cells["cream-batch-1"] == {
        'bchurn_butter_grams_mean': 3340, 'bchurn_butter_grams_total': 3340,
        'bchurn_buttermilk_ml_total': 53340, 'bchurn_by_status': {'discarded': 1},
        'bchurn_codes': ['butter-churn-1'], 'bchurn_count': 1, 'bchurn_live': 0,
        'bchurn_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "butter_churn")["bchurn_status_matrix"] == {
        'cream-batch-1|discarded': 1, 'cream-batch-2|packed': 1,
        'cream-batch-3|churned': 1, 'cream-batch-4|packed': 1,
        'cream-batch-5|discarded': 1, 'cream-batch-7|discarded': 1,
    }
    # fmt: on
    yoghurt_batch_cells = section(report, "yoghurt_batch")["by_silo"]
    assert isinstance(yoghurt_batch_cells, dict)
    # fmt: off
    assert yoghurt_batch_cells["silo-0"] == {
        'ybatch_by_status': {'set': 2}, 'ybatch_codes': ['yoghurt-batch-2',
        'yoghurt-batch-4'], 'ybatch_count': 2, 'ybatch_incubation_minutes_total': 35,
        'ybatch_live': 2, 'ybatch_milk_ml_mean': 80020, 'ybatch_milk_ml_total': 160040,
        'ybatch_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert section(report, "yoghurt_batch")["ybatch_status_matrix"] == {
        'silo-0|set': 2, 'silo-1|discarded': 3, 'silo-1|incubating': 1,
    }
    # fmt: on
    separator_run_cells = section(report, "separator_run")["by_silo"]
    assert isinstance(separator_run_cells, dict)
    # fmt: off
    assert separator_run_cells["silo-0"] == {
        'srun_by_status': {'void': 2}, 'srun_codes': ['separator-run-2',
        'separator-run-4'], 'srun_count': 2, 'srun_cream_ml_total': 69000,
        'srun_input_ml_mean': 345000, 'srun_input_ml_total': 690000, 'srun_live': 0,
        'srun_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert section(report, "separator_run")["srun_status_matrix"] == {
        'silo-0|void': 2, 'silo-1|recorded': 1, 'silo-1|void': 3,
    }
    # fmt: on
    whey_contract_cells = section(report, "whey_contract")["by_buyer"]
    assert isinstance(whey_contract_cells, dict)
    # fmt: off
    assert whey_contract_cells["buyer 1"] == {
        'wcontract_by_status': {'terminated': 1}, 'wcontract_codes': ['whey-contract-1'],
        'wcontract_count': 1, 'wcontract_live': 0,
        'wcontract_min_monthly_ml_total': 53340,
        'wcontract_price_cents_per_1000l_mean': 60,
        'wcontract_price_cents_per_1000l_total': 60, 'wcontract_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "whey_contract")["wcontract_status_matrix"] == {
        'buyer 1|terminated': 1, 'buyer 2|active': 1, 'buyer 3|draft': 1,
        'buyer 4|active': 1, 'buyer 5|terminated': 1, 'buyer 7|terminated': 1,
    }
    # fmt: on


def test_dairy_integrity_empty(seeded: SeedStore) -> None:
    report = dairy_integrity_report(seeded, "2027-01")
    assert section(report, "cream_batch")["cbatch_period_count"] == 0
    assert section(report, "cream_batch")["cbatch_live_bp"] is None
    assert section(report, "butter_churn")["bchurn_period_count"] == 0
    assert section(report, "butter_churn")["bchurn_live_bp"] is None
    assert section(report, "yoghurt_batch")["ybatch_period_count"] == 0
    assert section(report, "yoghurt_batch")["ybatch_live_bp"] is None
    assert section(report, "separator_run")["srun_period_count"] == 0
    assert section(report, "separator_run")["srun_live_bp"] is None
    assert section(report, "whey_contract")["wcontract_period_count"] == 0
    assert section(report, "whey_contract")["wcontract_live_bp"] is None
    assert section(report, "gaps")["cream_energy_kwh"] is None
    assert section(report, "gaps")["operator_minutes"] is None
    assert section(report, "gaps")["culture_cost_cents"] is None
    assert section(report, "gaps")["packaging_waste_grams"] is None


def test_dairy_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("dairy")
    report = group.json("dairy-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["cream_energy_kwh"] is None
    text = group.ok("dairy-integrity", "2026-06").out
    assert "cream_energy_kwh" in text
