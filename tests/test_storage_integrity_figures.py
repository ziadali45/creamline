"""Storage integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_storage_integrity import _storage_scenario

from creamline.domain_storage_integrity import storage_integrity_report


def test_storage_integrity_figures(seeded: SeedStore) -> None:
    _storage_scenario(seeded)
    report = storage_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    silo_section = section(report, "silo")
    assert silo_section["silo_all_count"] == 9
    assert silo_section["silo_by_status"] == {"active": 9}
    # fmt: off
    assert silo_section["silo_capacity_ml_distribution"] == {
        'count': 9, 'max': 7333384, 'mean': 4666692, 'median': 4666692, 'min': 2000000,
        'total': 42000228,
    }
    # fmt: on
    assert silo_section["silo_capacity_ml_total"] == 42000228
    silo_transfer_section = section(report, "silo_transfer")
    assert silo_transfer_section["stransfer_all_count"] == 9
    # fmt: off
    assert silo_transfer_section["stransfer_by_status"] == {
        'cancelled': 3, 'completed': 2, 'planned': 1,
    }
    # fmt: on
    # fmt: off
    assert silo_transfer_section["stransfer_closed_codes"] == [
        'silo-transfer-1', 'silo-transfer-2', 'silo-transfer-4', 'silo-transfer-5',
        'silo-transfer-7',
    ]
    # fmt: on
    assert silo_transfer_section["stransfer_closed_count"] == 5
    pasteurisation_run_section = section(report, "pasteurisation_run")
    assert pasteurisation_run_section["past_all_count"] == 9
    assert pasteurisation_run_section["past_by_status"] == {"failed": 3, "planned": 1, "running": 2}
    # fmt: off
    assert pasteurisation_run_section["past_closed_codes"] == [
        'pasteurisation-run-1', 'pasteurisation-run-5', 'pasteurisation-run-7',
    ]
    # fmt: on
    assert pasteurisation_run_section["past_closed_count"] == 3
    starter_culture_section = section(report, "starter_culture")
    assert starter_culture_section["sculture_all_count"] == 9
    # fmt: off
    assert starter_culture_section["sculture_by_status"] == {
        'active': 1, 'archived': 2, 'used_up': 3,
    }
    # fmt: on
    # fmt: off
    assert starter_culture_section["sculture_closed_codes"] == [
        'starter-culture-1', 'starter-culture-2', 'starter-culture-4',
        'starter-culture-5', 'starter-culture-7',
    ]
    # fmt: on
    assert starter_culture_section["sculture_closed_count"] == 5
    rennet_lot_section = section(report, "rennet_lot")
    assert rennet_lot_section["rlot_all_count"] == 9
    assert rennet_lot_section["rlot_by_status"] == {"active": 1, "archived": 2, "used_up": 3}
    # fmt: off
    assert rennet_lot_section["rlot_closed_codes"] == [
        'rennet-lot-1', 'rennet-lot-2', 'rennet-lot-4', 'rennet-lot-5', 'rennet-lot-7',
    ]
    # fmt: on
    assert rennet_lot_section["rlot_closed_count"] == 5
    pasteurisation_run_agree = section(report, "pasteurisation_run_agreement")
    assert pasteurisation_run_agree["pasteurisation_run_count"] == 9
    # fmt: off
    assert pasteurisation_run_agree["pasteurisation_run_per_silo"] == {
        'silo-0': 1, 'silo-1': 1, 'silo-2': 1, 'silo-3': 1, 'silo-4': 1, 'silo-5': 1,
        'silo-6': 1, 'silo-7': 1, 'silo-8': 1,
    }
    # fmt: on
    # fmt: off
    assert pasteurisation_run_agree["pasteurisation_run_volume_ml_per_silo"] == {
        'silo-0': 50000, 'silo-1': 60000, 'silo-2': 70000, 'silo-3': 50000,
        'silo-4': 60000, 'silo-5': 70000, 'silo-6': 50000, 'silo-7': 60000,
        'silo-8': 70000,
    }
    # fmt: on
    assert pasteurisation_run_agree["pasteurisation_run_volume_ml_total"] == 540000
    assert pasteurisation_run_agree["silo_count"] == 9
    assert pasteurisation_run_agree["silo_cover_bp"] == 10000
    # fmt: off
    assert pasteurisation_run_agree["silo_with_pasteurisation_run"] == [
        'silo-0', 'silo-1', 'silo-2', 'silo-3', 'silo-4', 'silo-5', 'silo-6', 'silo-7',
        'silo-8',
    ]
    # fmt: on
    silo_transfer_agree = section(report, "silo_transfer_agreement")
    assert silo_transfer_agree["silo_count"] == 9
    assert silo_transfer_agree["silo_cover_bp"] == 10000
    assert silo_transfer_agree["silo_transfer_count"] == 9
    # fmt: off
    assert silo_transfer_agree["silo_transfer_per_silo"] == {
        'silo-0': 1, 'silo-1': 1, 'silo-2': 1, 'silo-3': 1, 'silo-4': 1, 'silo-5': 1,
        'silo-6': 1, 'silo-7': 1, 'silo-8': 1,
    }
    # fmt: on
    # fmt: off
    assert silo_transfer_agree["silo_transfer_volume_ml_per_silo"] == {
        'silo-0': 10000, 'silo-1': 20000, 'silo-2': 30000, 'silo-3': 10000,
        'silo-4': 20000, 'silo-5': 30000, 'silo-6': 10000, 'silo-7': 20000,
        'silo-8': 30000,
    }
    # fmt: on
    assert silo_transfer_agree["silo_transfer_volume_ml_total"] == 180000
    # fmt: off
    assert silo_transfer_agree["silo_with_silo_transfer"] == [
        'silo-0', 'silo-1', 'silo-2', 'silo-3', 'silo-4', 'silo-5', 'silo-6', 'silo-7',
        'silo-8',
    ]
    # fmt: on
    cycle_section = section(report, "cycle")
    assert cycle_section["pasteurisation_run_period_count"] == 6
    assert cycle_section["rennet_lot_period_count"] == 6
    assert cycle_section["silo_period_count"] == 9
    assert cycle_section["silo_transfer_period_count"] == 6
    assert cycle_section["starter_culture_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["pasteurisation_run_count"] == 2
    assert previous_section["pasteurisation_run_temperature_mdeg"] == 56056
    assert previous_section["period"] == "2026-05"
    assert previous_section["rennet_lot_count"] == 2
    assert previous_section["rennet_lot_strength_imcu"] == 3
    assert previous_section["silo_capacity_ml"] == 42000228
    assert previous_section["silo_count"] == 9
    assert previous_section["silo_count_delta"] == 0
    assert previous_section["silo_transfer_count"] == 2
    assert previous_section["silo_transfer_volume_ml"] == 40000
    assert previous_section["starter_culture_count"] == 2
    assert previous_section["starter_culture_doses"] == 3
    gaps_section = section(report, "gaps")
    assert gaps_section["silo_energy_kwh"] is None
    assert gaps_section["cleaning_water_ml"] is None
    assert gaps_section["culture_viability_bp"] is None
    assert gaps_section["rennet_activity_loss_bp"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'cohort', 'gaps', 'pasteurisation_run', 'pasteurisation_run_agreement',
        'previous', 'rennet_lot', 'silo', 'silo_transfer', 'silo_transfer_agreement',
        'starter_culture',
    ]
    # fmt: on
