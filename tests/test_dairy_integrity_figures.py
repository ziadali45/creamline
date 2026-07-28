"""Dairy integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_dairy_integrity import _dairy_scenario

from creamline.domain_dairy_integrity import dairy_integrity_report


def test_dairy_integrity_figures(seeded: SeedStore) -> None:
    _dairy_scenario(seeded)
    report = dairy_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    cream_batch_section = section(report, "cream_batch")
    assert cream_batch_section["cbatch_all_count"] == 9
    assert cream_batch_section["cbatch_by_status"] == {"churned": 6}
    # fmt: off
    assert cream_batch_section["cbatch_closed_codes"] == [
        'cream-batch-1', 'cream-batch-2', 'cream-batch-3', 'cream-batch-4',
        'cream-batch-5', 'cream-batch-7',
    ]
    # fmt: on
    assert cream_batch_section["cbatch_closed_count"] == 6
    butter_churn_section = section(report, "butter_churn")
    assert butter_churn_section["bchurn_all_count"] == 9
    # fmt: off
    assert butter_churn_section["bchurn_butter_grams_distribution"] == {
        'count': 6, 'max': 8380, 'mean': 5580, 'median': 5440, 'min': 3340,
        'total': 33480,
    }
    # fmt: on
    assert butter_churn_section["bchurn_butter_grams_total"] == 33480
    # fmt: off
    assert butter_churn_section["bchurn_buttermilk_ml_distribution"] == {
        'count': 6, 'max': 133380, 'mean': 60016, 'median': 66680, 'min': 0,
        'total': 360100,
    }
    # fmt: on
    assert butter_churn_section["bchurn_buttermilk_ml_per_butter_grams_bp"] == 107557
    yoghurt_batch_section = section(report, "yoghurt_batch")
    assert yoghurt_batch_section["ybatch_all_count"] == 9
    assert yoghurt_batch_section["ybatch_by_status"] == {"discarded": 3, "incubating": 1, "set": 2}
    # fmt: off
    assert yoghurt_batch_section["ybatch_closed_codes"] == [
        'yoghurt-batch-1', 'yoghurt-batch-5', 'yoghurt-batch-7',
    ]
    # fmt: on
    assert yoghurt_batch_section["ybatch_closed_count"] == 3
    separator_run_section = section(report, "separator_run")
    assert separator_run_section["srun_all_count"] == 9
    assert separator_run_section["srun_by_status"] == {"recorded": 1, "void": 5}
    # fmt: off
    assert separator_run_section["srun_closed_codes"] == [
        'separator-run-1', 'separator-run-2', 'separator-run-4', 'separator-run-5',
        'separator-run-7',
    ]
    # fmt: on
    assert separator_run_section["srun_closed_count"] == 5
    whey_contract_section = section(report, "whey_contract")
    assert whey_contract_section["wcontract_all_count"] == 9
    # fmt: off
    assert whey_contract_section["wcontract_by_status"] == {
        'active': 2, 'draft': 1, 'terminated': 3,
    }
    # fmt: on
    # fmt: off
    assert whey_contract_section["wcontract_closed_codes"] == [
        'whey-contract-1', 'whey-contract-5', 'whey-contract-7',
    ]
    # fmt: on
    assert whey_contract_section["wcontract_closed_count"] == 3
    butter_churn_agree = section(report, "butter_churn_agreement")
    # fmt: off
    assert butter_churn_agree["butter_churn_butter_grams_per_cream_batch"] == {
        'cream-batch-0': 2500, 'cream-batch-1': 3340, 'cream-batch-2': 4180,
        'cream-batch-3': 5020, 'cream-batch-4': 5860, 'cream-batch-5': 6700,
        'cream-batch-6': 7540, 'cream-batch-7': 8380, 'cream-batch-8': 9220,
    }
    # fmt: on
    assert butter_churn_agree["butter_churn_butter_grams_total"] == 52740
    assert butter_churn_agree["butter_churn_count"] == 9
    # fmt: off
    assert butter_churn_agree["butter_churn_per_cream_batch"] == {
        'cream-batch-0': 1, 'cream-batch-1': 1, 'cream-batch-2': 1, 'cream-batch-3': 1,
        'cream-batch-4': 1, 'cream-batch-5': 1, 'cream-batch-6': 1, 'cream-batch-7': 1,
        'cream-batch-8': 1,
    }
    # fmt: on
    assert butter_churn_agree["cream_batch_count"] == 9
    assert butter_churn_agree["cream_batch_cover_bp"] == 10000
    # fmt: off
    assert butter_churn_agree["cream_batch_with_butter_churn"] == [
        'cream-batch-0', 'cream-batch-1', 'cream-batch-2', 'cream-batch-3',
        'cream-batch-4', 'cream-batch-5', 'cream-batch-6', 'cream-batch-7',
        'cream-batch-8',
    ]
    # fmt: on
    cycle_section = section(report, "cycle")
    assert cycle_section["butter_churn_period_count"] == 6
    assert cycle_section["cream_batch_period_count"] == 6
    assert cycle_section["separator_run_period_count"] == 6
    assert cycle_section["whey_contract_period_count"] == 6
    assert cycle_section["yoghurt_batch_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["butter_churn_butter_grams"] == 11720
    assert previous_section["butter_churn_count"] == 2
    assert previous_section["cream_batch_count"] == 2
    assert previous_section["cream_batch_count_delta"] == 4
    assert previous_section["cream_batch_input_ml"] == 440000
    assert previous_section["period"] == "2026-05"
    assert previous_section["separator_run_count"] == 2
    assert previous_section["separator_run_input_ml"] == 660000
    assert previous_section["whey_contract_count"] == 2
    assert previous_section["whey_contract_price_cents_per_1000l"] == 240
    assert previous_section["yoghurt_batch_count"] == 2
    assert previous_section["yoghurt_batch_milk_ml"] == 186720
    gaps_section = section(report, "gaps")
    assert gaps_section["cream_energy_kwh"] is None
    assert gaps_section["operator_minutes"] is None
    assert gaps_section["culture_cost_cents"] is None
    assert gaps_section["packaging_waste_grams"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'butter_churn', 'butter_churn_agreement', 'cohort', 'cream_batch', 'gaps',
        'previous', 'separator_run', 'whey_contract', 'yoghurt_batch',
    ]
    # fmt: on
