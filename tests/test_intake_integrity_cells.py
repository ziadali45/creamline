"""Intake integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_intake_integrity import _intake_scenario

from creamline.domain_intake_integrity import intake_integrity_report


def test_intake_integrity_cells(seeded: SeedStore) -> None:
    _intake_scenario(seeded)
    report = intake_integrity_report(seeded, "2026-06")
    milk_intake_cells = section(report, "milk_intake")["by_supplier"]
    assert isinstance(milk_intake_cells, dict)
    # fmt: off
    assert milk_intake_cells["supplier-1"] == {
        'mintake_by_status': {'rejected': 1}, 'mintake_codes': ['milk-intake-1'],
        'mintake_count': 1, 'mintake_live': 0, 'mintake_share_bp': 1667,
        'mintake_temperature_mdeg_total': 4000, 'mintake_volume_ml_mean': 53340,
        'mintake_volume_ml_total': 53340,
    }
    # fmt: on
    # fmt: off
    assert milk_intake_cells["supplier-2"] == {
        'mintake_by_status': {'accepted': 1}, 'mintake_codes': ['milk-intake-2'],
        'mintake_count': 1, 'mintake_live': 1, 'mintake_share_bp': 1667,
        'mintake_temperature_mdeg_total': 4500, 'mintake_volume_ml_mean': 66680,
        'mintake_volume_ml_total': 66680,
    }
    # fmt: on
    # fmt: off
    assert section(report, "milk_intake")["mintake_status_matrix"] == {
        'supplier-1|rejected': 1, 'supplier-2|accepted': 1, 'supplier-3|received': 1,
        'supplier-4|accepted': 1, 'supplier-5|rejected': 1, 'supplier-7|rejected': 1,
    }
    # fmt: on
    intake_test_cells = section(report, "intake_test")["by_test_type"]
    assert isinstance(intake_test_cells, dict)
    # fmt: off
    assert intake_test_cells["antibiotic"] == {
        'itest_by_status': {'verified': 1}, 'itest_codes': ['intake-test-4'],
        'itest_count': 1, 'itest_live': 0, 'itest_own_count': 1,
        'itest_result_value_mean': 35, 'itest_result_value_total': 35,
        'itest_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert intake_test_cells["bacterial"] == {
        'itest_by_status': {'recorded': 1}, 'itest_codes': ['intake-test-3'],
        'itest_count': 1, 'itest_live': 1, 'itest_own_count': 1,
        'itest_result_value_mean': 27, 'itest_result_value_total': 27,
        'itest_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "intake_test")["itest_status_matrix"] == {
        'antibiotic|verified': 1, 'bacterial|recorded': 1, 'fat|void': 1,
        'protein|void': 1, 'somatic_cell|verified': 1, 'temperature|void': 1,
    }
    # fmt: on
    rejection_notice_cells = section(report, "rejection_notice")["by_disposition"]
    assert isinstance(rejection_notice_cells, dict)
    # fmt: off
    assert rejection_notice_cells["destroyed"] == {
        'rnotice_by_status': {'closed': 1}, 'rnotice_codes': ['rejection-notice-1'],
        'rnotice_count': 1, 'rnotice_live': 0, 'rnotice_own_count': 1,
        'rnotice_share_bp': 1667, 'rnotice_version_mean': 2, 'rnotice_version_total': 2,
    }
    # fmt: on
    # fmt: off
    assert rejection_notice_cells["held"] == {
        'rnotice_by_status': {'acknowledged': 1, 'closed': 2, 'issued': 1},
        'rnotice_codes': ['rejection-notice-2', 'rejection-notice-3',
        'rejection-notice-5', 'rejection-notice-7'], 'rnotice_count': 4,
        'rnotice_live': 2, 'rnotice_own_count': 4, 'rnotice_share_bp': 6667,
        'rnotice_version_mean': 1, 'rnotice_version_total': 7,
    }
    # fmt: on
    # fmt: off
    assert section(report, "rejection_notice")["rnotice_status_matrix"] == {
        'destroyed|closed': 1, 'held|acknowledged': 1, 'held|closed': 2,
        'held|issued': 1, 'returned|acknowledged': 1,
    }
    # fmt: on
    supplier_cells = section(report, "supplier")["by_region"]
    assert isinstance(supplier_cells, dict)
    # fmt: off
    assert supplier_cells["None"] == {
        'supplier_by_status': {'active': 3}, 'supplier_codes': ['supplier-2',
        'supplier-5', 'supplier-8'], 'supplier_count': 3,
        'supplier_distance_km_total': 0, 'supplier_herd_size_mean': 0,
        'supplier_herd_size_total': 0, 'supplier_live': 3, 'supplier_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert supplier_cells["region 0"] == {
        'supplier_by_status': {'active': 1}, 'supplier_codes': ['supplier-0'],
        'supplier_count': 1, 'supplier_distance_km_total': 3,
        'supplier_herd_size_mean': 3, 'supplier_herd_size_total': 3, 'supplier_live': 1,
        'supplier_share_bp': 1111,
    }
    # fmt: on
    # fmt: off
    assert section(report, "supplier")["supplier_status_matrix"] == {
        'None|active': 3, 'region 0|active': 1, 'region 1|active': 1,
        'region 3|active': 1, 'region 4|active': 1, 'region 6|active': 1,
        'region 7|active': 1,
    }
    # fmt: on
    delivery_slot_cells = section(report, "delivery_slot")["by_weekday"]
    assert isinstance(delivery_slot_cells, dict)
    # fmt: off
    assert delivery_slot_cells["friday"] == {
        'dslot_by_status': {'paused': 1}, 'dslot_capacity_ml_mean': 4666692,
        'dslot_capacity_ml_total': 4666692, 'dslot_codes': ['delivery-slot-4'],
        'dslot_count': 1, 'dslot_live': 0, 'dslot_own_count': 1, 'dslot_share_bp': 1111,
    }
    # fmt: on
    # fmt: off
    assert delivery_slot_cells["monday"] == {
        'dslot_by_status': {'active': 1, 'archived': 1},
        'dslot_capacity_ml_mean': 4333355, 'dslot_capacity_ml_total': 8666711,
        'dslot_codes': ['delivery-slot-0', 'delivery-slot-7'], 'dslot_count': 2,
        'dslot_live': 1, 'dslot_own_count': 2, 'dslot_share_bp': 2222,
    }
    # fmt: on
    # fmt: off
    assert section(report, "delivery_slot")["dslot_status_matrix"] == {
        'friday|paused': 1, 'monday|active': 1, 'monday|archived': 1,
        'saturday|archived': 1, 'sunday|active': 1, 'thursday|active': 1,
        'tuesday|archived': 1, 'tuesday|paused': 1, 'wednesday|paused': 1,
    }
    # fmt: on
    price_schedule_cells = section(report, "price_schedule")["by_supplier"]
    assert isinstance(price_schedule_cells, dict)
    # fmt: off
    assert price_schedule_cells["supplier-1"] == {
        'pschedule_base_price_cents_per_litre_mean': 60,
        'pschedule_base_price_cents_per_litre_total': 60,
        'pschedule_by_status': {'void': 1}, 'pschedule_codes': ['price-schedule-1'],
        'pschedule_count': 1, 'pschedule_fat_premium_bp_total': 1207,
        'pschedule_live': 0, 'pschedule_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert price_schedule_cells["supplier-2"] == {
        'pschedule_base_price_cents_per_litre_mean': 80,
        'pschedule_base_price_cents_per_litre_total': 80,
        'pschedule_by_status': {'approved': 1}, 'pschedule_codes': ['price-schedule-2'],
        'pschedule_count': 1, 'pschedule_fat_premium_bp_total': 0, 'pschedule_live': 1,
        'pschedule_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "price_schedule")["pschedule_status_matrix"] == {
        'supplier-1|void': 1, 'supplier-2|approved': 1, 'supplier-3|draft': 1,
        'supplier-4|approved': 1, 'supplier-5|void': 1, 'supplier-7|void': 1,
    }
    # fmt: on


def test_intake_integrity_empty(seeded: SeedStore) -> None:
    report = intake_integrity_report(seeded, "2027-01")
    assert section(report, "milk_intake")["mintake_period_count"] == 0
    assert section(report, "milk_intake")["mintake_live_bp"] is None
    assert section(report, "intake_test")["itest_period_count"] == 0
    assert section(report, "intake_test")["itest_live_bp"] is None
    assert section(report, "rejection_notice")["rnotice_period_count"] == 0
    assert section(report, "rejection_notice")["rnotice_live_bp"] is None
    assert section(report, "price_schedule")["pschedule_period_count"] == 0
    assert section(report, "price_schedule")["pschedule_live_bp"] is None
    assert section(report, "gaps")["tanker_fuel_ml"] is None
    assert section(report, "gaps")["dock_labour_minutes"] is None
    assert section(report, "gaps")["sample_cost_cents"] is None
    assert section(report, "gaps")["seal_cost_cents"] is None


def test_intake_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("intake")
    report = group.json("intake-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["tanker_fuel_ml"] is None
    text = group.ok("intake-integrity", "2026-06").out
    assert "tanker_fuel_ml" in text
