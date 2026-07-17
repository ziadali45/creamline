"""Moulding integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_moulding_integrity import _moulding_scenario

from creamline.domain_moulding_integrity import moulding_integrity_report


def test_moulding_integrity_figures(seeded: SeedStore) -> None:
    _moulding_scenario(seeded)
    report = moulding_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    moulding_run_section = section(report, "moulding_run")
    assert moulding_run_section["mrun_all_count"] == 9
    assert moulding_run_section["mrun_by_status"] == {"abandoned": 3, "moulding": 2, "planned": 1}
    assert moulding_run_section["mrun_closed_codes"] == (
        ["moulding-run-1", "moulding-run-5", "moulding-run-7"]
    )
    assert moulding_run_section["mrun_closed_count"] == 3
    assert moulding_run_section["mrun_distinct_batch"] == 3
    press_cycle_section = section(report, "press_cycle")
    assert press_cycle_section["pcycle_actual_minutes_total"] == 186
    assert press_cycle_section["pcycle_all_count"] == 9
    assert press_cycle_section["pcycle_by_status"] == {"done": 3, "pending": 3, "skipped": 3}
    assert press_cycle_section["pcycle_closed_codes"] == (
        [
            "press-cycle-1",
            "press-cycle-2",
            "press-cycle-4",
            "press-cycle-5",
            "press-cycle-7",
            "press-cycle-8",
        ]
    )
    assert press_cycle_section["pcycle_closed_count"] == 6
    brine_batch_section = section(report, "brine_batch")
    assert brine_batch_section["bbatch_all_count"] == 9
    assert brine_batch_section["bbatch_by_status"] == {"active": 1, "archived": 3, "spent": 2}
    assert brine_batch_section["bbatch_closed_codes"] == (
        ["brine-batch-1", "brine-batch-2", "brine-batch-4", "brine-batch-5", "brine-batch-7"]
    )
    assert brine_batch_section["bbatch_closed_count"] == 5
    assert brine_batch_section["bbatch_concentration_bp_distribution"] == (
        {"count": 6, "max": 2600, "mean": 2366, "median": 2350, "min": 2200, "total": 14200}
    )
    assert brine_batch_section["bbatch_concentration_bp_total"] == 14200
    brine_immersion_section = section(report, "brine_immersion")
    assert brine_immersion_section["bimmersion_all_count"] == 9
    assert brine_immersion_section["bimmersion_by_status"] == (
        {"immersed": 1, "removed": 2, "void": 3}
    )
    assert brine_immersion_section["bimmersion_closed_codes"] == (
        [
            "brine-immersion-1",
            "brine-immersion-2",
            "brine-immersion-4",
            "brine-immersion-5",
            "brine-immersion-7",
        ]
    )
    assert brine_immersion_section["bimmersion_closed_count"] == 5
    assert brine_immersion_section["bimmersion_distinct_brine"] == 6
    assert brine_immersion_section["bimmersion_earliest"] == "2026-06-02"
    brine_test_section = section(report, "brine_test")
    assert brine_test_section["btest_all_count"] == 9
    assert brine_test_section["btest_by_status"] == {"recorded": 1, "void": 5}
    assert brine_test_section["btest_closed_codes"] == (
        ["brine-test-1", "brine-test-2", "brine-test-4", "brine-test-5", "brine-test-7"]
    )
    assert brine_test_section["btest_closed_count"] == 5
    assert brine_test_section["btest_concentration_bp_distribution"] == (
        {"count": 6, "max": 2550, "mean": 2316, "median": 2300, "min": 2150, "total": 13900}
    )
    assert brine_test_section["btest_concentration_bp_total"] == 13900
    press_cycle_agree = section(report, "press_cycle_agreement")
    assert press_cycle_agree["moulding_run_count"] == 9
    assert press_cycle_agree["moulding_run_cover_bp"] == 10000
    assert press_cycle_agree["moulding_run_with_press_cycle"] == (
        [
            "moulding-run-0",
            "moulding-run-1",
            "moulding-run-2",
            "moulding-run-3",
            "moulding-run-4",
            "moulding-run-5",
            "moulding-run-6",
            "moulding-run-7",
            "moulding-run-8",
        ]
    )
    assert press_cycle_agree["moulding_run_without_press_cycle"] == []
    assert press_cycle_agree["press_cycle_count"] == 9
    assert press_cycle_agree["press_cycle_minutes_per_moulding_run"] == (
        {
            "moulding-run-0": 3,
            "moulding-run-1": 11,
            "moulding-run-2": 19,
            "moulding-run-3": 27,
            "moulding-run-4": 35,
            "moulding-run-5": 43,
            "moulding-run-6": 51,
            "moulding-run-7": 59,
            "moulding-run-8": 67,
        }
    )
    assert press_cycle_agree["press_cycle_minutes_total"] == 315
    brine_immersion_agree = section(report, "brine_immersion_agreement")
    assert brine_immersion_agree["brine_batch_count"] == 9
    assert brine_immersion_agree["brine_batch_cover_bp"] == 10000
    assert brine_immersion_agree["brine_batch_with_brine_immersion"] == (
        [
            "brine-batch-0",
            "brine-batch-1",
            "brine-batch-2",
            "brine-batch-3",
            "brine-batch-4",
            "brine-batch-5",
            "brine-batch-6",
            "brine-batch-7",
            "brine-batch-8",
        ]
    )
    assert brine_immersion_agree["brine_batch_without_brine_immersion"] == []
    assert brine_immersion_agree["brine_immersion_count"] == 9
    assert brine_immersion_agree["brine_immersion_per_brine_batch"] == (
        {
            "brine-batch-0": 1,
            "brine-batch-1": 1,
            "brine-batch-2": 1,
            "brine-batch-3": 1,
            "brine-batch-4": 1,
            "brine-batch-5": 1,
            "brine-batch-6": 1,
            "brine-batch-7": 1,
            "brine-batch-8": 1,
        }
    )
    assert brine_immersion_agree["brine_immersion_wheel_count_per_brine_batch"] == (
        {
            "brine-batch-0": 1,
            "brine-batch-1": 2,
            "brine-batch-2": 3,
            "brine-batch-3": 1,
            "brine-batch-4": 2,
            "brine-batch-5": 3,
            "brine-batch-6": 1,
            "brine-batch-7": 2,
            "brine-batch-8": 3,
        }
    )
    cycle_section = section(report, "cycle")
    assert cycle_section["brine_batch_period_count"] == 6
    assert cycle_section["brine_immersion_period_count"] == 6
    assert cycle_section["brine_test_period_count"] == 6
    assert cycle_section["moulding_run_period_count"] == 6
    assert cycle_section["press_cycle_period_count"] == 9
    previous_section = section(report, "previous")
    assert previous_section["brine_batch_concentration_bp"] == 4400
    assert previous_section["brine_batch_count"] == 2
    assert previous_section["brine_immersion_count"] == 2
    assert previous_section["brine_immersion_wheel_count"] == 4
    assert previous_section["brine_test_concentration_bp"] == 4300
    assert previous_section["brine_test_count"] == 2
    assert previous_section["moulding_run_count"] == 2
    assert previous_section["moulding_run_count_delta"] == 4
    assert previous_section["moulding_run_mould_count"] == 14
    assert previous_section["period"] == "2026-05"
    assert previous_section["press_cycle_count"] == 9
    assert previous_section["press_cycle_sequence"] == 315
    gaps_section = section(report, "gaps")
    assert gaps_section["wheel_moisture_bp"] is None
    assert gaps_section["press_energy_kwh"] is None
    assert gaps_section["brine_disposal_cents"] is None
    assert gaps_section["operator_minutes"] is None
    basis_section = section(report, "basis")
    assert sorted(basis_section) == (
        [
            "brine_batch",
            "brine_immersion",
            "brine_immersion_agreement",
            "brine_test",
            "cohort",
            "gaps",
            "moulding_run",
            "press_cycle",
            "press_cycle_agreement",
            "previous",
        ]
    )
