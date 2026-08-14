"""Intake integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_intake_integrity import _intake_scenario

from creamline.domain_intake_integrity import intake_integrity_report


def test_intake_integrity_figures(seeded: SeedStore) -> None:
    _intake_scenario(seeded)
    report = intake_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    milk_intake_section = section(report, "milk_intake")
    assert milk_intake_section["mintake_all_count"] == 9
    assert milk_intake_section["mintake_by_status"] == {"accepted": 2, "received": 1, "rejected": 3}
    # fmt: off
    assert milk_intake_section["mintake_closed_codes"] == [
        'milk-intake-1', 'milk-intake-5', 'milk-intake-7',
    ]
    # fmt: on
    assert milk_intake_section["mintake_closed_count"] == 3
    assert milk_intake_section["mintake_distinct_supplier"] == 6
    assert milk_intake_section["mintake_earliest"] == "2026-06-02"
    assert milk_intake_section["mintake_fat_bp_total"] == 2350
    intake_test_section = section(report, "intake_test")
    assert intake_test_section["itest_all_count"] == 9
    assert intake_test_section["itest_by_status"] == {"recorded": 1, "verified": 2, "void": 3}
    # fmt: off
    assert intake_test_section["itest_closed_codes"] == [
        'intake-test-1', 'intake-test-2', 'intake-test-4', 'intake-test-5',
        'intake-test-7',
    ]
    # fmt: on
    assert intake_test_section["itest_closed_count"] == 5
    assert intake_test_section["itest_distinct_test_type"] == 6
    assert intake_test_section["itest_earliest"] == "2026-06-02"
    # fmt: off
    assert intake_test_section["itest_lag_distribution"] == {
        'count': 6, 'max': 0, 'mean': 0, 'median': 0, 'min': 0, 'total': 0,
    }
    # fmt: on
    rejection_notice_section = section(report, "rejection_notice")
    assert rejection_notice_section["rnotice_all_count"] == 9
    # fmt: off
    assert rejection_notice_section["rnotice_by_status"] == {
        'acknowledged': 2, 'closed': 3, 'issued': 1,
    }
    # fmt: on
    # fmt: off
    assert rejection_notice_section["rnotice_closed_codes"] == [
        'rejection-notice-1', 'rejection-notice-5', 'rejection-notice-7',
    ]
    # fmt: on
    assert rejection_notice_section["rnotice_closed_count"] == 3
    assert rejection_notice_section["rnotice_distinct_disposition"] == 3
    assert rejection_notice_section["rnotice_earliest"] == "2026-06-02"
    # fmt: off
    assert rejection_notice_section["rnotice_lag_distribution"] == {
        'count': 6, 'max': 0, 'mean': 0, 'median': 0, 'min': 0, 'total': 0,
    }
    # fmt: on
    supplier_section = section(report, "supplier")
    assert supplier_section["supplier_all_count"] == 9
    assert supplier_section["supplier_by_status"] == {"active": 9}
    assert supplier_section["supplier_closed_codes"] == []
    assert supplier_section["supplier_closed_count"] == 0
    # fmt: off
    assert supplier_section["supplier_distance_km_distribution"] == {
        'count': 9, 'max': 59, 'mean': 20, 'median': 11, 'min': 0, 'total': 186,
    }
    # fmt: on
    assert supplier_section["supplier_distance_km_per_herd_size_bp"] == 10000
    assert supplier_section["supplier_distance_km_total"] == 186
    delivery_slot_section = section(report, "delivery_slot")
    assert delivery_slot_section["dslot_all_count"] == 9
    assert delivery_slot_section["dslot_by_status"] == {"active": 3, "archived": 3, "paused": 3}
    # fmt: off
    assert delivery_slot_section["dslot_capacity_ml_distribution"] == {
        'count': 9, 'max': 6666711, 'mean': 2888903, 'median': 2666673, 'min': 0,
        'total': 26000133,
    }
    # fmt: on
    assert delivery_slot_section["dslot_capacity_ml_total"] == 26000133
    # fmt: off
    assert delivery_slot_section["dslot_closed_codes"] == [
        'delivery-slot-1', 'delivery-slot-2', 'delivery-slot-4', 'delivery-slot-5',
        'delivery-slot-7', 'delivery-slot-8',
    ]
    # fmt: on
    assert delivery_slot_section["dslot_closed_count"] == 6
    assert delivery_slot_section["dslot_distinct_weekday"] == 7
    price_schedule_section = section(report, "price_schedule")
    assert price_schedule_section["pschedule_all_count"] == 9
    # fmt: off
    assert price_schedule_section["pschedule_base_price_cents_per_litre_distribution"] == {
        'count': 6, 'max': 180, 'mean': 113, 'median': 110, 'min': 60, 'total': 680,
    }
    # fmt: on
    assert price_schedule_section["pschedule_base_price_cents_per_litre_total"] == 680
    assert price_schedule_section["pschedule_by_status"] == {"approved": 2, "draft": 1, "void": 3}
    # fmt: off
    assert price_schedule_section["pschedule_closed_codes"] == [
        'price-schedule-1', 'price-schedule-5', 'price-schedule-7',
    ]
    # fmt: on
    assert price_schedule_section["pschedule_closed_count"] == 3
    assert price_schedule_section["pschedule_distinct_supplier"] == 6
    intake_test_agree = section(report, "intake_test_agreement")
    assert intake_test_agree["intake_test_count"] == 9
    # fmt: off
    assert intake_test_agree["intake_test_per_milk_intake"] == {
        'milk-intake-0': 1, 'milk-intake-1': 1, 'milk-intake-2': 1, 'milk-intake-3': 1,
        'milk-intake-4': 1, 'milk-intake-5': 1, 'milk-intake-6': 1, 'milk-intake-7': 1,
        'milk-intake-8': 1,
    }
    # fmt: on
    # fmt: off
    assert intake_test_agree["intake_test_result_value_per_milk_intake"] == {
        'milk-intake-0': 3, 'milk-intake-1': 11, 'milk-intake-2': 0, 'milk-intake-3': 27,
        'milk-intake-4': 35, 'milk-intake-5': 0, 'milk-intake-6': 51,
        'milk-intake-7': 59, 'milk-intake-8': 0,
    }
    # fmt: on
    assert intake_test_agree["intake_test_result_value_total"] == 186
    assert intake_test_agree["milk_intake_count"] == 9
    assert intake_test_agree["milk_intake_cover_bp"] == 10000
    # fmt: off
    assert intake_test_agree["milk_intake_with_intake_test"] == [
        'milk-intake-0', 'milk-intake-1', 'milk-intake-2', 'milk-intake-3',
        'milk-intake-4', 'milk-intake-5', 'milk-intake-6', 'milk-intake-7',
        'milk-intake-8',
    ]
    # fmt: on
    rejection_notice_agree = section(report, "rejection_notice_agreement")
    assert rejection_notice_agree["milk_intake_count"] == 9
    assert rejection_notice_agree["milk_intake_cover_bp"] == 10000
    # fmt: off
    assert rejection_notice_agree["milk_intake_with_rejection_notice"] == [
        'milk-intake-0', 'milk-intake-1', 'milk-intake-2', 'milk-intake-3',
        'milk-intake-4', 'milk-intake-5', 'milk-intake-6', 'milk-intake-7',
        'milk-intake-8',
    ]
    # fmt: on
    assert rejection_notice_agree["milk_intake_without_rejection_notice"] == []
    assert rejection_notice_agree["rejection_notice_count"] == 9
    # fmt: off
    assert rejection_notice_agree["rejection_notice_per_milk_intake"] == {
        'milk-intake-0': 1, 'milk-intake-1': 1, 'milk-intake-2': 1, 'milk-intake-3': 1,
        'milk-intake-4': 1, 'milk-intake-5': 1, 'milk-intake-6': 1, 'milk-intake-7': 1,
        'milk-intake-8': 1,
    }
    # fmt: on
    # fmt: off
    assert rejection_notice_agree["rejection_notice_version_per_milk_intake"] == {
        'milk-intake-0': 1, 'milk-intake-1': 2, 'milk-intake-2': 2, 'milk-intake-3': 1,
        'milk-intake-4': 2, 'milk-intake-5': 2, 'milk-intake-6': 1, 'milk-intake-7': 2,
        'milk-intake-8': 2,
    }
    # fmt: on
    cycle_section = section(report, "cycle")
    assert cycle_section["delivery_slot_period_count"] == 9
    assert cycle_section["intake_test_period_count"] == 6
    assert cycle_section["milk_intake_period_count"] == 6
    assert cycle_section["price_schedule_period_count"] == 6
    assert cycle_section["rejection_notice_period_count"] == 6
    assert cycle_section["supplier_period_count"] == 9
    previous_section = section(report, "previous")
    assert previous_section["delivery_slot_capacity_ml"] == 26000133
    assert previous_section["delivery_slot_count"] == 9
    assert previous_section["intake_test_count"] == 2
    assert previous_section["intake_test_result_value"] == 3
    assert previous_section["milk_intake_count"] == 2
    assert previous_section["milk_intake_count_delta"] == 4
    assert previous_section["milk_intake_volume_ml"] == 186720
    assert previous_section["period"] == "2026-05"
    assert previous_section["price_schedule_base_price_cents_per_litre"] == 240
    assert previous_section["price_schedule_count"] == 2
    assert previous_section["rejection_notice_count"] == 2
    assert previous_section["rejection_notice_version"] == 3
    assert previous_section["supplier_count"] == 9
    assert previous_section["supplier_herd_size"] == 186
    gaps_section = section(report, "gaps")
    assert gaps_section["tanker_fuel_ml"] is None
    assert gaps_section["dock_labour_minutes"] is None
    assert gaps_section["sample_cost_cents"] is None
    assert gaps_section["seal_cost_cents"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'cohort', 'delivery_slot', 'gaps', 'intake_test', 'intake_test_agreement',
        'milk_intake', 'previous', 'price_schedule', 'rejection_notice',
        'rejection_notice_agreement', 'supplier',
    ]
    # fmt: on
