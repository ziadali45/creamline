"""Moulding integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_moulding_integrity import _moulding_scenario

from creamline.domain_moulding_integrity import moulding_integrity_report


def test_moulding_integrity_cells(seeded: SeedStore) -> None:
    _moulding_scenario(seeded)
    report = moulding_integrity_report(seeded, "2026-06")
    moulding_run_cells = section(report, "moulding_run")["by_batch"]
    assert isinstance(moulding_run_cells, dict)
    assert moulding_run_cells["vat-batch-0"] == (
        {
            "mrun_by_status": {"planned": 1},
            "mrun_codes": ["moulding-run-3"],
            "mrun_count": 1,
            "mrun_live": 0,
            "mrun_mould_count_mean": 6,
            "mrun_mould_count_total": 6,
            "mrun_share_bp": 1667,
            "mrun_wheel_weight_grams_total": 2500,
        }
    )
    assert moulding_run_cells["vat-batch-1"] == (
        {
            "mrun_by_status": {"abandoned": 2, "moulding": 1},
            "mrun_codes": ["moulding-run-1", "moulding-run-4", "moulding-run-7"],
            "mrun_count": 3,
            "mrun_live": 1,
            "mrun_mould_count_mean": 7,
            "mrun_mould_count_total": 21,
            "mrun_share_bp": 5000,
            "mrun_wheel_weight_grams_total": 7500,
        }
    )
    assert section(report, "moulding_run")["mrun_status_matrix"] == (
        {
            "vat-batch-0|planned": 1,
            "vat-batch-1|abandoned": 2,
            "vat-batch-1|moulding": 1,
            "vat-batch-2|abandoned": 1,
            "vat-batch-2|moulding": 1,
        }
    )
    press_cycle_cells = section(report, "press_cycle")["by_run"]
    assert isinstance(press_cycle_cells, dict)
    assert press_cycle_cells["moulding-run-0"] == (
        {
            "pcycle_by_status": {"pending": 1},
            "pcycle_codes": ["press-cycle-0"],
            "pcycle_count": 1,
            "pcycle_live": 1,
            "pcycle_pressure_kpa_total": 3,
            "pcycle_sequence_mean": 3,
            "pcycle_sequence_total": 3,
            "pcycle_share_bp": 1111,
        }
    )
    assert press_cycle_cells["moulding-run-1"] == (
        {
            "pcycle_by_status": {"skipped": 1},
            "pcycle_codes": ["press-cycle-1"],
            "pcycle_count": 1,
            "pcycle_live": 0,
            "pcycle_pressure_kpa_total": 11,
            "pcycle_sequence_mean": 11,
            "pcycle_sequence_total": 11,
            "pcycle_share_bp": 1111,
        }
    )
    assert section(report, "press_cycle")["pcycle_status_matrix"] == (
        {
            "moulding-run-0|pending": 1,
            "moulding-run-1|skipped": 1,
            "moulding-run-2|done": 1,
            "moulding-run-3|pending": 1,
            "moulding-run-4|done": 1,
            "moulding-run-5|skipped": 1,
            "moulding-run-6|pending": 1,
            "moulding-run-7|skipped": 1,
            "moulding-run-8|done": 1,
        }
    )
    brine_batch_cells = section(report, "brine_batch")["by_status"]
    assert isinstance(brine_batch_cells, dict)
    assert brine_batch_cells["active"] == (
        {
            "bbatch_by_status": {"active": 1},
            "bbatch_codes": ["brine-batch-3"],
            "bbatch_concentration_bp_mean": 2400,
            "bbatch_concentration_bp_total": 2400,
            "bbatch_count": 1,
            "bbatch_live": 1,
            "bbatch_share_bp": 1667,
            "bbatch_volume_ml_total": 80020,
        }
    )
    assert brine_batch_cells["archived"] == (
        {
            "bbatch_by_status": {"archived": 3},
            "bbatch_codes": ["brine-batch-1", "brine-batch-5", "brine-batch-7"],
            "bbatch_concentration_bp_mean": 2333,
            "bbatch_concentration_bp_total": 7000,
            "bbatch_count": 3,
            "bbatch_live": 0,
            "bbatch_share_bp": 5000,
            "bbatch_volume_ml_total": 293420,
        }
    )
    assert section(report, "brine_batch")["bbatch_status_matrix"] == (
        {"active|active": 1, "archived|archived": 3, "spent|spent": 2}
    )
    brine_immersion_cells = section(report, "brine_immersion")["by_brine"]
    assert isinstance(brine_immersion_cells, dict)
    assert brine_immersion_cells["brine-batch-1"] == (
        {
            "bimmersion_by_status": {"void": 1},
            "bimmersion_codes": ["brine-immersion-1"],
            "bimmersion_count": 1,
            "bimmersion_live": 0,
            "bimmersion_planned_hours_total": 18,
            "bimmersion_share_bp": 1667,
            "bimmersion_wheel_count_mean": 2,
            "bimmersion_wheel_count_total": 2,
        }
    )
    assert brine_immersion_cells["brine-batch-2"] == (
        {
            "bimmersion_by_status": {"removed": 1},
            "bimmersion_codes": ["brine-immersion-2"],
            "bimmersion_count": 1,
            "bimmersion_live": 0,
            "bimmersion_planned_hours_total": 24,
            "bimmersion_share_bp": 1667,
            "bimmersion_wheel_count_mean": 3,
            "bimmersion_wheel_count_total": 3,
        }
    )
    assert section(report, "brine_immersion")["bimmersion_status_matrix"] == (
        {
            "brine-batch-1|void": 1,
            "brine-batch-2|removed": 1,
            "brine-batch-3|immersed": 1,
            "brine-batch-4|removed": 1,
            "brine-batch-5|void": 1,
            "brine-batch-7|void": 1,
        }
    )
    brine_test_cells = section(report, "brine_test")["by_brine"]
    assert isinstance(brine_test_cells, dict)
    assert brine_test_cells["brine-batch-1"] == (
        {
            "btest_by_status": {"void": 1},
            "btest_codes": ["brine-test-1"],
            "btest_concentration_bp_mean": 2150,
            "btest_concentration_bp_total": 2150,
            "btest_count": 1,
            "btest_live": 0,
            "btest_salt_added_grams_total": 3340,
            "btest_share_bp": 1667,
        }
    )
    assert brine_test_cells["brine-batch-2"] == (
        {
            "btest_by_status": {"void": 1},
            "btest_codes": ["brine-test-2"],
            "btest_concentration_bp_mean": 2250,
            "btest_concentration_bp_total": 2250,
            "btest_count": 1,
            "btest_live": 0,
            "btest_salt_added_grams_total": 0,
            "btest_share_bp": 1667,
        }
    )
    assert section(report, "brine_test")["btest_status_matrix"] == (
        {
            "brine-batch-1|void": 1,
            "brine-batch-2|void": 1,
            "brine-batch-3|recorded": 1,
            "brine-batch-4|void": 1,
            "brine-batch-5|void": 1,
            "brine-batch-7|void": 1,
        }
    )


def test_moulding_integrity_empty(seeded: SeedStore) -> None:
    report = moulding_integrity_report(seeded, "2027-01")
    assert section(report, "moulding_run")["mrun_period_count"] == 0
    assert section(report, "moulding_run")["mrun_live_bp"] is None
    assert section(report, "brine_batch")["bbatch_period_count"] == 0
    assert section(report, "brine_batch")["bbatch_live_bp"] is None
    assert section(report, "brine_immersion")["bimmersion_period_count"] == 0
    assert section(report, "brine_immersion")["bimmersion_live_bp"] is None
    assert section(report, "brine_test")["btest_period_count"] == 0
    assert section(report, "brine_test")["btest_live_bp"] is None
    assert section(report, "gaps")["wheel_moisture_bp"] is None
    assert section(report, "gaps")["press_energy_kwh"] is None
    assert section(report, "gaps")["brine_disposal_cents"] is None
    assert section(report, "gaps")["operator_minutes"] is None


def test_moulding_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("moulding")
    report = group.json("moulding-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["wheel_moisture_bp"] is None
    text = group.ok("moulding-integrity", "2026-06").out
    assert "wheel_moisture_bp" in text
