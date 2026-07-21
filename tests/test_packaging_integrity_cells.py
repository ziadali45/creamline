"""Packaging integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_packaging_integrity import _packaging_scenario

from creamline.domain_packaging_integrity import packaging_integrity_report


def test_packaging_integrity_cells(seeded: SeedStore) -> None:
    _packaging_scenario(seeded)
    report = packaging_integrity_report(seeded, "2026-06")
    packaging_run_cells = section(report, "packaging_run")["by_product_name"]
    assert isinstance(packaging_run_cells, dict)
    # fmt: off
    assert packaging_run_cells["product name 1"] == {
        'prun_by_status': {'abandoned': 1}, 'prun_codes': ['packaging-run-1'],
        'prun_count': 1, 'prun_live': 0, 'prun_share_bp': 1667,
        'prun_unit_weight_grams_total': 3340, 'prun_units_mean': 600,
        'prun_units_total': 600,
    }
    # fmt: on
    # fmt: off
    assert section(report, "packaging_run")["prun_status_matrix"] == {
        'product name 1|abandoned': 1, 'product name 2|packing': 1,
        'product name 3|planned': 1, 'product name 4|packing': 1,
        'product name 5|abandoned': 1, 'product name 7|abandoned': 1,
    }
    # fmt: on
    label_batch_cells = section(report, "label_batch")["by_run"]
    assert isinstance(label_batch_cells, dict)
    # fmt: off
    assert label_batch_cells["packaging-run-1"] == {
        'lbatch_by_status': {'void': 1}, 'lbatch_codes': ['label-batch-1'],
        'lbatch_count': 1, 'lbatch_label_count_mean': 600,
        'lbatch_label_count_total': 600, 'lbatch_live': 0, 'lbatch_own_count': 1,
        'lbatch_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "label_batch")["lbatch_status_matrix"] == {
        'packaging-run-1|void': 1, 'packaging-run-2|applied': 1,
        'packaging-run-3|printed': 1, 'packaging-run-4|applied': 1,
        'packaging-run-5|void': 1, 'packaging-run-7|void': 1,
    }
    # fmt: on
    finished_lot_cells = section(report, "finished_lot")["by_channel"]
    assert isinstance(finished_lot_cells, dict)
    # fmt: off
    assert finished_lot_cells["retail"] == {
        'flot_by_status': {'shipped': 1}, 'flot_codes': ['finished-lot-1'],
        'flot_count': 1, 'flot_live': 0, 'flot_share_bp': 1667,
        'flot_unit_weight_grams_total': 3340, 'flot_units_mean': 120,
        'flot_units_total': 120,
    }
    # fmt: on
    # fmt: off
    assert section(report, "finished_lot")["flot_status_matrix"] == {
        'retail|shipped': 1, 'subscription|available': 1, 'subscription|recalled': 1,
        'wholesale|expired': 1, 'wholesale|reserved': 1, 'wholesale|shipped': 1,
    }
    # fmt: on
    pallet_cells = section(report, "pallet")["by_location"]
    assert isinstance(pallet_cells, dict)
    # fmt: off
    assert pallet_cells["location 0"] == {
        'pallet_by_status': {'stored': 1}, 'pallet_codes': ['pallet-0'],
        'pallet_count': 1, 'pallet_live': 1, 'pallet_own_count': 1,
        'pallet_share_bp': 1111, 'pallet_units_mean': 20, 'pallet_units_total': 20,
    }
    # fmt: on
    # fmt: off
    assert section(report, "pallet")["pallet_status_matrix"] == {
        'location 0|stored': 1, 'location 1|archived': 1, 'location 2|shipped': 1,
        'location 3|stored': 1, 'location 4|shipped': 1, 'location 5|archived': 1,
        'location 6|stored': 1, 'location 7|archived': 1, 'location 8|shipped': 1,
    }
    # fmt: on
    label_reprint_cells = section(report, "label_reprint")["by_reason"]
    assert isinstance(label_reprint_cells, dict)
    # fmt: off
    assert label_reprint_cells["damaged"] == {
        'lreprint_by_status': {'void': 1}, 'lreprint_codes': ['label-reprint-4'],
        'lreprint_count': 1, 'lreprint_live': 0, 'lreprint_own_count': 1,
        'lreprint_share_bp': 1667, 'lreprint_units_mean': 10, 'lreprint_units_total': 10,
    }
    # fmt: on
    # fmt: off
    assert section(report, "label_reprint")["lreprint_status_matrix"] == {
        'damaged|void': 1, 'lost|void': 1, 'misprinted|void': 2,
        'template_change|recorded': 1, 'template_change|void': 1,
    }
    # fmt: on


def test_packaging_integrity_empty(seeded: SeedStore) -> None:
    report = packaging_integrity_report(seeded, "2027-01")
    assert section(report, "packaging_run")["prun_period_count"] == 0
    assert section(report, "packaging_run")["prun_live_bp"] is None
    assert section(report, "label_batch")["lbatch_period_count"] == 0
    assert section(report, "label_batch")["lbatch_live_bp"] is None
    assert section(report, "finished_lot")["flot_period_count"] == 0
    assert section(report, "finished_lot")["flot_live_bp"] is None
    assert section(report, "label_reprint")["lreprint_period_count"] == 0
    assert section(report, "label_reprint")["lreprint_live_bp"] is None
    assert section(report, "gaps")["film_waste_grams"] is None
    assert section(report, "gaps")["line_energy_kwh"] is None
    assert section(report, "gaps")["operator_minutes"] is None
    assert section(report, "gaps")["label_cost_cents"] is None


def test_packaging_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("packaging")
    report = group.json("packaging-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["film_waste_grams"] is None
    text = group.ok("packaging-integrity", "2026-06").out
    assert "film_waste_grams" in text
