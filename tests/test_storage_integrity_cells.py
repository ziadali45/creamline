"""Storage integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_storage_integrity import _storage_scenario

from creamline.domain_storage_integrity import storage_integrity_report


def test_storage_integrity_cells(seeded: SeedStore) -> None:
    _storage_scenario(seeded)
    report = storage_integrity_report(seeded, "2026-06")
    silo_cells = section(report, "silo")["by_contents"]
    assert isinstance(silo_cells, dict)
    # fmt: off
    assert silo_cells["cream"] == {
        'silo_by_status': {'active': 1}, 'silo_capacity_ml_mean': 4000019,
        'silo_capacity_ml_total': 4000019, 'silo_codes': ['silo-3'], 'silo_count': 1,
        'silo_current_ml_total': 430000, 'silo_live': 1, 'silo_share_bp': 1111,
    }
    # fmt: on
    # fmt: off
    assert section(report, "silo")["silo_status_matrix"] == {
        'cream|active': 1, 'empty|active': 5, 'raw_milk|active': 2, 'whey|active': 1,
    }
    # fmt: on
    silo_transfer_cells = section(report, "silo_transfer")["by_from_silo"]
    assert isinstance(silo_transfer_cells, dict)
    # fmt: off
    assert silo_transfer_cells["silo-1"] == {
        'stransfer_by_status': {'cancelled': 1}, 'stransfer_codes': ['silo-transfer-1'],
        'stransfer_count': 1, 'stransfer_live': 0, 'stransfer_own_count': 1,
        'stransfer_share_bp': 1667, 'stransfer_volume_ml_mean': 20000,
        'stransfer_volume_ml_total': 20000,
    }
    # fmt: on
    # fmt: off
    assert section(report, "silo_transfer")["stransfer_status_matrix"] == {
        'silo-1|cancelled': 1, 'silo-2|completed': 1, 'silo-3|planned': 1,
        'silo-4|completed': 1, 'silo-5|cancelled': 1, 'silo-7|cancelled': 1,
    }
    # fmt: on
    pasteurisation_run_cells = section(report, "pasteurisation_run")["by_method"]
    assert isinstance(pasteurisation_run_cells, dict)
    # fmt: off
    assert pasteurisation_run_cells["batch"] == {
        'past_by_status': {'failed': 2, 'running': 1},
        'past_codes': ['pasteurisation-run-1', 'pasteurisation-run-4',
        'pasteurisation-run-7'], 'past_count': 3, 'past_hold_seconds_total': 105,
        'past_live': 1, 'past_share_bp': 5000, 'past_temperature_mdeg_mean': 28028,
        'past_temperature_mdeg_total': 84084,
    }
    # fmt: on
    # fmt: off
    assert section(report, "pasteurisation_run")["past_status_matrix"] == {
        'batch|failed': 2, 'batch|running': 1, 'htst|failed': 1, 'htst|planned': 1,
        'htst|running': 1,
    }
    # fmt: on
    starter_culture_cells = section(report, "starter_culture")["by_supplier_name"]
    assert isinstance(starter_culture_cells, dict)
    # fmt: off
    assert starter_culture_cells["None"] == {
        'sculture_by_status': {'archived': 2}, 'sculture_codes': ['starter-culture-2',
        'starter-culture-5'], 'sculture_count': 2, 'sculture_doses_mean': 0,
        'sculture_doses_total': 0, 'sculture_live': 0, 'sculture_own_count': 2,
        'sculture_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert section(report, "starter_culture")["sculture_status_matrix"] == {
        'None|archived': 2, 'supplier name 1|used_up': 1, 'supplier name 3|active': 1,
        'supplier name 4|used_up': 1, 'supplier name 7|used_up': 1,
    }
    # fmt: on
    rennet_lot_cells = section(report, "rennet_lot")["by_source"]
    assert isinstance(rennet_lot_cells, dict)
    # fmt: off
    assert rennet_lot_cells["None"] == {
        'rlot_by_status': {'archived': 2}, 'rlot_codes': ['rennet-lot-2',
        'rennet-lot-5'], 'rlot_count': 2, 'rlot_live': 0, 'rlot_remaining_ml_total': 0,
        'rlot_share_bp': 3333, 'rlot_strength_imcu_mean': 0,
        'rlot_strength_imcu_total': 0,
    }
    # fmt: on
    # fmt: off
    assert section(report, "rennet_lot")["rlot_status_matrix"] == {
        'None|archived': 2, 'source 1|used_up': 1, 'source 3|active': 1,
        'source 4|used_up': 1, 'source 7|used_up': 1,
    }
    # fmt: on


def test_storage_integrity_empty(seeded: SeedStore) -> None:
    report = storage_integrity_report(seeded, "2027-01")
    assert section(report, "silo_transfer")["stransfer_period_count"] == 0
    assert section(report, "silo_transfer")["stransfer_live_bp"] is None
    assert section(report, "pasteurisation_run")["past_period_count"] == 0
    assert section(report, "pasteurisation_run")["past_live_bp"] is None
    assert section(report, "starter_culture")["sculture_period_count"] == 0
    assert section(report, "starter_culture")["sculture_live_bp"] is None
    assert section(report, "rennet_lot")["rlot_period_count"] == 0
    assert section(report, "rennet_lot")["rlot_live_bp"] is None
    assert section(report, "gaps")["silo_energy_kwh"] is None
    assert section(report, "gaps")["cleaning_water_ml"] is None
    assert section(report, "gaps")["culture_viability_bp"] is None
    assert section(report, "gaps")["rennet_activity_loss_bp"] is None


def test_storage_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("storage")
    report = group.json("storage-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["silo_energy_kwh"] is None
    text = group.ok("storage-integrity", "2026-06").out
    assert "silo_energy_kwh" in text
