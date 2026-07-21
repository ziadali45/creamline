"""Packaging integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_packaging_integrity import _packaging_scenario

from creamline.domain_packaging_integrity import packaging_integrity_report


def test_packaging_integrity_figures(seeded: SeedStore) -> None:
    _packaging_scenario(seeded)
    report = packaging_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    packaging_run_section = section(report, "packaging_run")
    assert packaging_run_section["prun_all_count"] == 9
    assert packaging_run_section["prun_by_status"] == {"abandoned": 3, "packing": 2, "planned": 1}
    # fmt: off
    assert packaging_run_section["prun_closed_codes"] == [
        'packaging-run-1', 'packaging-run-5', 'packaging-run-7',
    ]
    # fmt: on
    assert packaging_run_section["prun_closed_count"] == 3
    label_batch_section = section(report, "label_batch")
    assert label_batch_section["lbatch_all_count"] == 9
    assert label_batch_section["lbatch_by_status"] == {"applied": 2, "printed": 1, "void": 3}
    # fmt: off
    assert label_batch_section["lbatch_closed_codes"] == [
        'label-batch-1', 'label-batch-2', 'label-batch-4', 'label-batch-5',
        'label-batch-7',
    ]
    # fmt: on
    assert label_batch_section["lbatch_closed_count"] == 5
    finished_lot_section = section(report, "finished_lot")
    assert finished_lot_section["flot_all_count"] == 9
    # fmt: off
    assert finished_lot_section["flot_by_status"] == {
        'available': 1, 'expired': 1, 'recalled': 1, 'reserved': 1, 'shipped': 2,
    }
    # fmt: on
    # fmt: off
    assert finished_lot_section["flot_closed_codes"] == [
        'finished-lot-1', 'finished-lot-2', 'finished-lot-5', 'finished-lot-7',
    ]
    # fmt: on
    assert finished_lot_section["flot_closed_count"] == 4
    pallet_section = section(report, "pallet")
    assert pallet_section["pallet_all_count"] == 9
    assert pallet_section["pallet_by_status"] == {"archived": 3, "shipped": 3, "stored": 3}
    # fmt: off
    assert pallet_section["pallet_closed_codes"] == [
        'pallet-1', 'pallet-2', 'pallet-4', 'pallet-5', 'pallet-7', 'pallet-8',
    ]
    # fmt: on
    assert pallet_section["pallet_closed_count"] == 6
    label_reprint_section = section(report, "label_reprint")
    assert label_reprint_section["lreprint_all_count"] == 9
    assert label_reprint_section["lreprint_by_status"] == {"recorded": 1, "void": 5}
    # fmt: off
    assert label_reprint_section["lreprint_closed_codes"] == [
        'label-reprint-1', 'label-reprint-2', 'label-reprint-4', 'label-reprint-5',
        'label-reprint-7',
    ]
    # fmt: on
    assert label_reprint_section["lreprint_closed_count"] == 5
    finished_lot_agree = section(report, "finished_lot_agreement")
    assert finished_lot_agree["finished_lot_count"] == 9
    # fmt: off
    assert finished_lot_agree["finished_lot_per_packaging_run"] == {
        'packaging-run-0': 1, 'packaging-run-1': 1, 'packaging-run-2': 1,
        'packaging-run-3': 1, 'packaging-run-4': 1, 'packaging-run-5': 1,
        'packaging-run-6': 1, 'packaging-run-7': 1, 'packaging-run-8': 1,
    }
    # fmt: on
    # fmt: off
    assert finished_lot_agree["finished_lot_units_per_packaging_run"] == {
        'packaging-run-0': 100, 'packaging-run-1': 120, 'packaging-run-2': 140,
        'packaging-run-3': 100, 'packaging-run-4': 120, 'packaging-run-5': 140,
        'packaging-run-6': 100, 'packaging-run-7': 120, 'packaging-run-8': 140,
    }
    # fmt: on
    assert finished_lot_agree["finished_lot_units_total"] == 1080
    assert finished_lot_agree["packaging_run_count"] == 9
    assert finished_lot_agree["packaging_run_cover_bp"] == 10000
    # fmt: off
    assert finished_lot_agree["packaging_run_with_finished_lot"] == [
        'packaging-run-0', 'packaging-run-1', 'packaging-run-2', 'packaging-run-3',
        'packaging-run-4', 'packaging-run-5', 'packaging-run-6', 'packaging-run-7',
        'packaging-run-8',
    ]
    # fmt: on
    label_reprint_agree = section(report, "label_reprint_agreement")
    assert label_reprint_agree["label_batch_count"] == 9
    assert label_reprint_agree["label_batch_cover_bp"] == 10000
    # fmt: off
    assert label_reprint_agree["label_batch_with_label_reprint"] == [
        'label-batch-0', 'label-batch-1', 'label-batch-2', 'label-batch-3',
        'label-batch-4', 'label-batch-5', 'label-batch-6', 'label-batch-7',
        'label-batch-8',
    ]
    # fmt: on
    assert label_reprint_agree["label_batch_without_label_reprint"] == []
    assert label_reprint_agree["label_reprint_count"] == 9
    # fmt: off
    assert label_reprint_agree["label_reprint_per_label_batch"] == {
        'label-batch-0': 1, 'label-batch-1': 1, 'label-batch-2': 1, 'label-batch-3': 1,
        'label-batch-4': 1, 'label-batch-5': 1, 'label-batch-6': 1, 'label-batch-7': 1,
        'label-batch-8': 1,
    }
    # fmt: on
    # fmt: off
    assert label_reprint_agree["label_reprint_units_per_label_batch"] == {
        'label-batch-0': 5, 'label-batch-1': 10, 'label-batch-2': 15, 'label-batch-3': 5,
        'label-batch-4': 10, 'label-batch-5': 15, 'label-batch-6': 5,
        'label-batch-7': 10, 'label-batch-8': 15,
    }
    # fmt: on
    cycle_section = section(report, "cycle")
    assert cycle_section["finished_lot_period_count"] == 6
    assert cycle_section["label_batch_period_count"] == 6
    assert cycle_section["label_reprint_period_count"] == 6
    assert cycle_section["packaging_run_period_count"] == 6
    assert cycle_section["pallet_period_count"] == 9
    previous_section = section(report, "previous")
    assert previous_section["finished_lot_count"] == 2
    assert previous_section["finished_lot_units"] == 240
    assert previous_section["label_batch_count"] == 2
    assert previous_section["label_batch_label_count"] == 1200
    assert previous_section["label_reprint_count"] == 2
    assert previous_section["label_reprint_units"] == 20
    assert previous_section["packaging_run_count"] == 2
    assert previous_section["packaging_run_count_delta"] == 4
    assert previous_section["packaging_run_units"] == 1200
    assert previous_section["pallet_count"] == 9
    assert previous_section["pallet_units"] == 270
    assert previous_section["period"] == "2026-05"
    gaps_section = section(report, "gaps")
    assert gaps_section["film_waste_grams"] is None
    assert gaps_section["line_energy_kwh"] is None
    assert gaps_section["operator_minutes"] is None
    assert gaps_section["label_cost_cents"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'cohort', 'finished_lot', 'finished_lot_agreement', 'gaps', 'label_batch',
        'label_reprint', 'label_reprint_agreement', 'packaging_run', 'pallet',
        'previous',
    ]
    # fmt: on
