"""Intake integrity: milk loads, dock tests, and rejection notices agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_intake_integrity import intake_integrity_report


def _intake_scenario(seeded: SeedStore) -> None:
    # fmt: off
    intake_supplier_fields = (
        'name', 'region', 'contact_email', 'herd_size', 'distance_km', 'payment_terms_days',
        'certification',
    )
    # fmt: on
    # fmt: off
    intake_supplier_rows = (
        ('supplier-0', 'name 0', 'region 0', 'contact email 0', 3, 3, 3, 'certification 0'),
        ('supplier-1', 'name 1', 'region 1', 'contact email 1', 11, 11, 11, 'certification 1'),
        ('supplier-2', 'name 2', None, None, None, None, None, None),
        ('supplier-3', 'name 3', 'region 3', 'contact email 3', 27, 27, 27, 'certification 3'),
        ('supplier-4', 'name 4', 'region 4', 'contact email 4', 35, 35, 35, 'certification 4'),
        ('supplier-5', 'name 5', None, None, None, None, None, None),
        ('supplier-6', 'name 6', 'region 6', 'contact email 6', 51, 51, 51, 'certification 6'),
        ('supplier-7', 'name 7', 'region 7', 'contact email 7', 59, 59, 59, 'certification 7'),
        ('supplier-8', 'name 8', None, None, None, None, None, None),
    )
    # fmt: on
    for supplier_row in intake_supplier_rows:
        supplier_vals = {
            k: v
            for k, v in zip(intake_supplier_fields, supplier_row[1:], strict=True)
            if v is not None
        }
        seeded.make("supplier", supplier_row[0], **supplier_vals)
        seeded.move("supplier", supplier_row[0], "active", actor=QA)
    # fmt: off
    intake_milk_intake_fields = (
        'supplier', 'received_on', 'volume_ml', 'temperature_mdeg', 'fat_bp', 'protein_bp',
        'antibiotic', 'tanker', 'seal_number',
    )
    # fmt: on
    # fmt: off
    intake_milk_intake_rows = (
        ('milk-intake-0', 'supplier-0', '2026-05-06', 40000, 3500, 380, 320, 'negative',
            'tanker 0', 'seal number 0'),
        ('milk-intake-1', 'supplier-1', '2026-06-02', 53340, 4000, 390, 330, 'negative',
            'tanker 1', 'seal number 1'),
        ('milk-intake-2', 'supplier-2', '2026-06-09', 66680, 4500, 400, 340, 'negative', None,
            None),
        ('milk-intake-3', 'supplier-3', '2026-06-16', 80020, 3500, 380, 320, 'negative',
            'tanker 3', 'seal number 3'),
        ('milk-intake-4', 'supplier-4', '2026-06-23', 93360, 4000, 390, 330, 'negative',
            'tanker 4', 'seal number 4'),
        ('milk-intake-5', 'supplier-5', '2026-06-27', 106700, 4500, 400, 340, 'negative',
            None, None),
        ('milk-intake-6', 'supplier-6', '2026-07-04', 120040, 3500, 380, 320, 'negative',
            'tanker 6', 'seal number 6'),
        ('milk-intake-7', 'supplier-7', '2026-06-12', 133380, 4000, 390, 330, 'negative',
            'tanker 7', 'seal number 7'),
        ('milk-intake-8', 'supplier-8', '2026-05-20', 146720, 4500, 400, 340, 'negative',
            None, None),
    )
    # fmt: on
    for mintake_row in intake_milk_intake_rows:
        mintake_vals = {
            k: v
            for k, v in zip(intake_milk_intake_fields, mintake_row[1:], strict=True)
            if v is not None
        }
        seeded.make("milk_intake", mintake_row[0], **mintake_vals)
    # fmt: off
    intake_intake_test_fields = (
        'intake', 'tested_on', 'test_type', 'result_value', 'unit', 'passed', 'method',
    )
    # fmt: on
    # fmt: off
    intake_intake_test_rows = (
        ('intake-test-0', 'milk-intake-0', '2026-05-06', 'fat', 3, 'unit 0', 0, 'method 0'),
        ('intake-test-1', 'milk-intake-1', '2026-06-02', 'protein', 11, 'unit 1', 1,
            'method 1'),
        ('intake-test-2', 'milk-intake-2', '2026-06-09', 'somatic_cell', None, None, None,
            None),
        ('intake-test-3', 'milk-intake-3', '2026-06-16', 'bacterial', 27, 'unit 3', 1,
            'method 3'),
        ('intake-test-4', 'milk-intake-4', '2026-06-23', 'antibiotic', 35, 'unit 4', 0,
            'method 4'),
        ('intake-test-5', 'milk-intake-5', '2026-06-27', 'temperature', None, None, None,
            None),
        ('intake-test-6', 'milk-intake-6', '2026-07-04', 'freezing_point', 51, 'unit 6', 0,
            'method 6'),
        ('intake-test-7', 'milk-intake-7', '2026-06-12', 'fat', 59, 'unit 7', 1, 'method 7'),
        ('intake-test-8', 'milk-intake-8', '2026-05-20', 'protein', None, None, None, None),
    )
    # fmt: on
    for itest_row in intake_intake_test_rows:
        itest_vals = {
            k: v
            for k, v in zip(intake_intake_test_fields, itest_row[1:], strict=True)
            if v is not None
        }
        seeded.make("intake_test", itest_row[0], **itest_vals)
    intake_rejection_notice_fields = ("intake", "reason", "notified_on", "disposition")
    # fmt: off
    intake_rejection_notice_rows = (
        ('rejection-notice-0', 'milk-intake-0', 'reason 0', '2026-05-06', 'returned'),
        ('rejection-notice-1', 'milk-intake-1', 'reason 1', '2026-06-02', 'destroyed'),
        ('rejection-notice-2', 'milk-intake-2', 'reason 2', '2026-06-09', None),
        ('rejection-notice-3', 'milk-intake-3', 'reason 3', '2026-06-16', 'held'),
        ('rejection-notice-4', 'milk-intake-4', 'reason 4', '2026-06-23', 'returned'),
        ('rejection-notice-5', 'milk-intake-5', 'reason 5', '2026-06-27', None),
        ('rejection-notice-6', 'milk-intake-6', 'reason 6', '2026-07-04', 'animal_feed'),
        ('rejection-notice-7', 'milk-intake-7', 'reason 7', '2026-06-12', 'held'),
        ('rejection-notice-8', 'milk-intake-8', 'reason 8', '2026-05-20', None),
    )
    # fmt: on
    for rnotice_row in intake_rejection_notice_rows:
        rnotice_vals = {
            k: v
            for k, v in zip(intake_rejection_notice_fields, rnotice_row[1:], strict=True)
            if v is not None
        }
        seeded.make("rejection_notice", rnotice_row[0], **rnotice_vals)
    # fmt: off
    intake_delivery_slot_fields = (
        'supplier', 'weekday', 'window_start', 'window_end', 'capacity_ml',
    )
    # fmt: on
    # fmt: off
    intake_delivery_slot_rows = (
        ('delivery-slot-0', 'supplier-0', 'monday', '06:00', '09:00', 2000000),
        ('delivery-slot-1', 'supplier-1', 'tuesday', '07:00', '10:00', 2666673),
        ('delivery-slot-2', 'supplier-2', 'wednesday', '08:00', '11:00', None),
        ('delivery-slot-3', 'supplier-3', 'thursday', '06:00', '09:00', 4000019),
        ('delivery-slot-4', 'supplier-4', 'friday', '07:00', '10:00', 4666692),
        ('delivery-slot-5', 'supplier-5', 'saturday', '08:00', '11:00', None),
        ('delivery-slot-6', 'supplier-6', 'sunday', '06:00', '09:00', 6000038),
        ('delivery-slot-7', 'supplier-7', 'monday', '07:00', '10:00', 6666711),
        ('delivery-slot-8', 'supplier-8', 'tuesday', '08:00', '11:00', None),
    )
    # fmt: on
    for dslot_row in intake_delivery_slot_rows:
        dslot_vals = {
            k: v
            for k, v in zip(intake_delivery_slot_fields, dslot_row[1:], strict=True)
            if v is not None
        }
        seeded.make("delivery_slot", dslot_row[0], **dslot_vals)
    # fmt: off
    intake_price_schedule_fields = (
        'supplier', 'effective_from', 'effective_to', 'base_price_cents_per_litre',
        'fat_premium_bp', 'protein_premium_bp',
    )
    # fmt: on
    # fmt: off
    intake_price_schedule_rows = (
        ('price-schedule-0', 'supplier-0', '2026-05-06', '2027-05-06', 40, 900, 900),
        ('price-schedule-1', 'supplier-1', '2026-06-02', '2027-06-02', 60, 1207, 1207),
        ('price-schedule-2', 'supplier-2', '2026-06-09', '2027-07-04', 80, None, None),
        ('price-schedule-3', 'supplier-3', '2026-06-16', '2027-05-06', 100, 1821, 1821),
        ('price-schedule-4', 'supplier-4', '2026-06-23', '2027-06-02', 120, 2128, 2128),
        ('price-schedule-5', 'supplier-5', '2026-06-27', '2027-07-04', 140, None, None),
        ('price-schedule-6', 'supplier-6', '2026-07-04', '2027-05-06', 160, 2742, 2742),
        ('price-schedule-7', 'supplier-7', '2026-06-12', '2027-06-02', 180, 3049, 3049),
        ('price-schedule-8', 'supplier-8', '2026-05-20', '2027-07-04', 200, None, None),
    )
    # fmt: on
    for pschedule_row in intake_price_schedule_rows:
        pschedule_vals = {
            k: v
            for k, v in zip(intake_price_schedule_fields, pschedule_row[1:], strict=True)
            if v is not None
        }
        seeded.make("price_schedule", pschedule_row[0], **pschedule_vals)
    for price_schedule_code, price_schedule_target in [
        ("price-schedule-1", "void"),
        ("price-schedule-2", "approved"),
        ("price-schedule-4", "approved"),
        ("price-schedule-5", "void"),
        ("price-schedule-7", "void"),
        ("price-schedule-8", "approved"),
    ]:
        seeded.move("price_schedule", price_schedule_code, price_schedule_target, actor=QA)
    for delivery_slot_code, delivery_slot_target in [
        ("delivery-slot-1", "archived"),
        ("delivery-slot-2", "paused"),
        ("delivery-slot-4", "paused"),
        ("delivery-slot-5", "archived"),
        ("delivery-slot-7", "archived"),
        ("delivery-slot-8", "paused"),
    ]:
        seeded.move("delivery_slot", delivery_slot_code, delivery_slot_target, actor=QA)
    for rejection_notice_code, rejection_notice_target in [
        ("rejection-notice-1", "closed"),
        ("rejection-notice-2", "acknowledged"),
        ("rejection-notice-4", "acknowledged"),
        ("rejection-notice-5", "closed"),
        ("rejection-notice-7", "closed"),
        ("rejection-notice-8", "acknowledged"),
    ]:
        seeded.move("rejection_notice", rejection_notice_code, rejection_notice_target, actor=QA)
    for intake_test_code, intake_test_target in [
        ("intake-test-1", "void"),
        ("intake-test-2", "verified"),
        ("intake-test-4", "verified"),
        ("intake-test-5", "void"),
        ("intake-test-7", "void"),
        ("intake-test-8", "verified"),
    ]:
        seeded.move("intake_test", intake_test_code, intake_test_target, actor=QA)
    for milk_intake_code, milk_intake_target in [
        ("milk-intake-1", "rejected"),
        ("milk-intake-2", "accepted"),
        ("milk-intake-4", "accepted"),
        ("milk-intake-5", "rejected"),
        ("milk-intake-7", "rejected"),
        ("milk-intake-8", "accepted"),
    ]:
        seeded.move("milk_intake", milk_intake_code, milk_intake_target, actor=QA)


def test_intake_integrity_previous_month(seeded: SeedStore) -> None:
    _intake_scenario(seeded)
    may_report = intake_integrity_report(seeded, "2026-05")
    assert section(may_report, "milk_intake")["mintake_period_count"] == 2
    assert section(may_report, "milk_intake")["mintake_live_count"] == 2
    assert section(may_report, "intake_test")["itest_period_count"] == 2
    assert section(may_report, "intake_test")["itest_live_count"] == 1
    assert section(may_report, "rejection_notice")["rnotice_period_count"] == 2
    assert section(may_report, "rejection_notice")["rnotice_live_count"] == 2
    assert section(may_report, "supplier")["supplier_period_count"] == 9
    assert section(may_report, "supplier")["supplier_live_count"] == 9
    assert section(may_report, "delivery_slot")["dslot_period_count"] == 9
    assert section(may_report, "delivery_slot")["dslot_live_count"] == 3
    assert section(may_report, "price_schedule")["pschedule_period_count"] == 2
    assert section(may_report, "price_schedule")["pschedule_live_count"] == 2
