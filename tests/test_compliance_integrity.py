"""Compliance integrity: inspections, corrective actions, and certificates agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_compliance_integrity import compliance_integrity_report


def _compliance_scenario(seeded: SeedStore) -> None:
    compliance_inspection_fields = (
        "inspector",
        "authority",
        "inspected_on",
        "scope",
        "result",
        "next_due_on",
    )
    # fmt: off
    compliance_inspection_rows = (
        ('inspection-0', 'inspector 0', 'authority 0', '2026-05-06', 'scope 0', 'pass',
            '2027-05-06'),
        ('inspection-1', 'inspector 1', 'authority 1', '2026-06-02', 'scope 1', 'conditional',
            '2027-06-02'),
        ('inspection-2', 'inspector 2', None, '2026-06-09', 'scope 2', 'fail', '2027-07-04'),
        ('inspection-3', 'inspector 3', 'authority 3', '2026-06-16', 'scope 3', 'pass',
            '2027-05-06'),
        ('inspection-4', 'inspector 4', 'authority 4', '2026-06-23', 'scope 4', 'conditional',
            '2027-06-02'),
        ('inspection-5', 'inspector 5', None, '2026-06-27', 'scope 5', 'fail', '2027-07-04'),
        ('inspection-6', 'inspector 6', 'authority 6', '2026-07-04', 'scope 6', 'pass',
            '2027-05-06'),
        ('inspection-7', 'inspector 7', 'authority 7', '2026-06-12', 'scope 7', 'conditional',
            '2027-06-02'),
        ('inspection-8', 'inspector 8', None, '2026-05-20', 'scope 8', 'fail', '2027-07-04'),
    )
    # fmt: on
    for inspection_row in compliance_inspection_rows:
        inspection_vals = {
            k: v
            for k, v in zip(compliance_inspection_fields, inspection_row[1:], strict=True)
            if v is not None
        }
        seeded.make("inspection", inspection_row[0], **inspection_vals)
    compliance_compliance_action_fields = (
        "inspection",
        "description",
        "due_on",
        "done_on",
        "owner",
    )
    # fmt: off
    compliance_compliance_action_rows = (
        ('compliance-action-0', 'inspection-0', 'description 0', '2026-05-06', '2026-05-10',
            'owner 0'),
        ('compliance-action-1', 'inspection-1', 'description 1', '2026-06-02', '2026-06-05',
            'owner 1'),
        ('compliance-action-2', 'inspection-2', 'description 2', '2026-06-09', '2026-06-12',
            None),
        ('compliance-action-3', 'inspection-3', 'description 3', '2026-06-16', '2026-06-19',
            'owner 3'),
        ('compliance-action-4', 'inspection-4', 'description 4', '2026-06-23', '2026-06-26',
            'owner 4'),
        ('compliance-action-5', 'inspection-5', 'description 5', '2026-06-27', '2026-06-30',
            None),
        ('compliance-action-6', 'inspection-6', 'description 6', '2026-07-04', '2026-07-07',
            'owner 6'),
        ('compliance-action-7', 'inspection-7', 'description 7', '2026-06-12', '2026-06-15',
            'owner 7'),
        ('compliance-action-8', 'inspection-8', 'description 8', '2026-05-20', '2026-05-23',
            None),
    )
    # fmt: on
    for caction_row in compliance_compliance_action_rows:
        caction_vals = {
            k: v
            for k, v in zip(compliance_compliance_action_fields, caction_row[1:], strict=True)
            if v is not None
        }
        seeded.make("compliance_action", caction_row[0], **caction_vals)
    compliance_certificate_fields = ("kind", "issuer", "reference", "issued_on", "expires_on")
    # fmt: off
    compliance_certificate_rows = (
        ('certificate-0', 'food_safety', 'issuer 0', 'reference 0', '2026-05-06',
            '2027-05-06'),
        ('certificate-1', 'organic', 'issuer 1', 'reference 1', '2026-06-02', '2027-06-02'),
        ('certificate-2', 'export_health', 'issuer 2', None, '2026-06-09', '2027-07-04'),
        ('certificate-3', 'animal_welfare', 'issuer 3', 'reference 3', '2026-06-16',
            '2027-05-06'),
        ('certificate-4', 'other', 'issuer 4', 'reference 4', '2026-06-23', '2027-06-02'),
        ('certificate-5', 'food_safety', 'issuer 5', None, '2026-06-27', '2027-07-04'),
        ('certificate-6', 'organic', 'issuer 6', 'reference 6', '2026-07-04', '2027-05-06'),
        ('certificate-7', 'export_health', 'issuer 7', 'reference 7', '2026-06-12',
            '2027-06-02'),
        ('certificate-8', 'animal_welfare', 'issuer 8', None, '2026-05-20', '2027-07-04'),
    )
    # fmt: on
    for certificate_row in compliance_certificate_rows:
        certificate_vals = {
            k: v
            for k, v in zip(compliance_certificate_fields, certificate_row[1:], strict=True)
            if v is not None
        }
        seeded.make("certificate", certificate_row[0], **certificate_vals)
    compliance_label_proof_fields = (
        "product_name",
        "label_version",
        "proofed_on",
        "proofed_by",
        "allergens_declared",
        "nutrition_declared",
    )
    # fmt: off
    compliance_label_proof_rows = (
        ('label-proof-0', 'product name 0', 3, '2026-05-06', 'proofed by 0', True, True),
        ('label-proof-1', 'product name 1', 11, '2026-06-02', 'proofed by 1', True, True),
        ('label-proof-2', 'product name 2', 19, '2026-06-09', 'proofed by 2', True, True),
        ('label-proof-3', 'product name 3', 27, '2026-06-16', 'proofed by 3', True, True),
        ('label-proof-4', 'product name 4', 35, '2026-06-23', 'proofed by 4', True, True),
        ('label-proof-5', 'product name 5', 43, '2026-06-27', 'proofed by 5', True, True),
        ('label-proof-6', 'product name 6', 51, '2026-07-04', 'proofed by 6', True, True),
        ('label-proof-7', 'product name 7', 59, '2026-06-12', 'proofed by 7', True, True),
        ('label-proof-8', 'product name 8', 67, '2026-05-20', 'proofed by 8', True, True),
    )
    # fmt: on
    for lproof_row in compliance_label_proof_rows:
        lproof_vals = {
            k: v
            for k, v in zip(compliance_label_proof_fields, lproof_row[1:], strict=True)
            if v is not None
        }
        seeded.make("label_proof", lproof_row[0], **lproof_vals)
    compliance_allergen_swab_fields = (
        "location",
        "swabbed_on",
        "allergen",
        "result",
        "corrective_action",
    )
    # fmt: off
    compliance_allergen_swab_rows = (
        ('allergen-swab-0', 'location 0', '2026-05-06', 'milk', 'pass', 'reclean and reswab'),
        ('allergen-swab-1', 'location 1', '2026-06-02', 'egg', 'fail', 'reclean and reswab'),
        ('allergen-swab-2', 'location 2', '2026-06-09', 'soy', 'pass', 'reclean and reswab'),
        ('allergen-swab-3', 'location 3', '2026-06-16', 'nut', 'fail', 'reclean and reswab'),
        ('allergen-swab-4', 'location 4', '2026-06-23', 'gluten', 'pass',
            'reclean and reswab'),
        ('allergen-swab-5', 'location 5', '2026-06-27', 'milk', 'fail', 'reclean and reswab'),
        ('allergen-swab-6', 'location 6', '2026-07-04', 'egg', 'pass', 'reclean and reswab'),
        ('allergen-swab-7', 'location 7', '2026-06-12', 'soy', 'fail', 'reclean and reswab'),
        ('allergen-swab-8', 'location 8', '2026-05-20', 'nut', 'pass', 'reclean and reswab'),
    )
    # fmt: on
    for aswab_row in compliance_allergen_swab_rows:
        aswab_vals = {
            k: v
            for k, v in zip(compliance_allergen_swab_fields, aswab_row[1:], strict=True)
            if v is not None
        }
        seeded.make("allergen_swab", aswab_row[0], **aswab_vals)
    compliance_instrument_check_fields = (
        "instrument",
        "checked_on",
        "reference_milli",
        "reading_milli",
        "tolerance_milli",
        "checked_by",
    )
    # fmt: off
    compliance_instrument_check_rows = (
        ('instrument-check-0', 'instrument 0', '2026-05-06', 40, 40, 3, 'checked by 0'),
        ('instrument-check-1', 'instrument 1', '2026-06-02', 60, 60, 11, 'checked by 1'),
        ('instrument-check-2', 'instrument 2', '2026-06-09', 80, 80, 19, None),
        ('instrument-check-3', 'instrument 3', '2026-06-16', 100, 100, 27, 'checked by 3'),
        ('instrument-check-4', 'instrument 4', '2026-06-23', 120, 120, 35, 'checked by 4'),
        ('instrument-check-5', 'instrument 5', '2026-06-27', 140, 140, 43, None),
        ('instrument-check-6', 'instrument 6', '2026-07-04', 160, 160, 51, 'checked by 6'),
        ('instrument-check-7', 'instrument 7', '2026-06-12', 180, 180, 59, 'checked by 7'),
        ('instrument-check-8', 'instrument 8', '2026-05-20', 200, 200, 67, None),
    )
    # fmt: on
    for icheck_row in compliance_instrument_check_rows:
        icheck_vals = {
            k: v
            for k, v in zip(compliance_instrument_check_fields, icheck_row[1:], strict=True)
            if v is not None
        }
        seeded.make("instrument_check", icheck_row[0], **icheck_vals)
    for instrument_check_code, instrument_check_target in [
        ("instrument-check-1", "void"),
        ("instrument-check-2", "void"),
        ("instrument-check-4", "void"),
        ("instrument-check-5", "void"),
        ("instrument-check-7", "void"),
        ("instrument-check-8", "void"),
    ]:
        seeded.move("instrument_check", instrument_check_code, instrument_check_target, actor=QA)
    for allergen_swab_code, allergen_swab_target in [
        ("allergen-swab-1", "void"),
        ("allergen-swab-2", "void"),
        ("allergen-swab-4", "void"),
        ("allergen-swab-5", "void"),
        ("allergen-swab-7", "void"),
        ("allergen-swab-8", "void"),
    ]:
        seeded.move("allergen_swab", allergen_swab_code, allergen_swab_target, actor=QA)
    for label_proof_code, label_proof_target in [
        ("label-proof-1", "rejected"),
        ("label-proof-2", "approved"),
        ("label-proof-4", "approved"),
        ("label-proof-5", "rejected"),
        ("label-proof-7", "rejected"),
        ("label-proof-8", "approved"),
    ]:
        seeded.move("label_proof", label_proof_code, label_proof_target, actor=QA)
    for certificate_code, certificate_target in [
        ("certificate-1", "expired"),
        ("certificate-2", "suspended"),
        ("certificate-4", "suspended"),
        ("certificate-5", "expired"),
        ("certificate-7", "expired"),
        ("certificate-8", "suspended"),
    ]:
        seeded.move("certificate", certificate_code, certificate_target, actor=QA)
    for compliance_action_code, compliance_action_target in [
        ("compliance-action-1", "waived"),
        ("compliance-action-2", "done"),
        ("compliance-action-4", "done"),
        ("compliance-action-5", "waived"),
        ("compliance-action-7", "waived"),
        ("compliance-action-8", "done"),
    ]:
        seeded.move("compliance_action", compliance_action_code, compliance_action_target, actor=QA)
    for inspection_code, inspection_target in [
        ("inspection-1", "void"),
        ("inspection-2", "closed"),
        ("inspection-4", "closed"),
        ("inspection-5", "void"),
        ("inspection-7", "void"),
        ("inspection-8", "closed"),
    ]:
        seeded.move("inspection", inspection_code, inspection_target, actor=QA)


def test_compliance_integrity_previous_month(seeded: SeedStore) -> None:
    _compliance_scenario(seeded)
    may_report = compliance_integrity_report(seeded, "2026-05")
    assert section(may_report, "inspection")["inspection_period_count"] == 2
    assert section(may_report, "inspection")["inspection_live_count"] == 1
    assert section(may_report, "compliance_action")["caction_period_count"] == 2
    assert section(may_report, "compliance_action")["caction_live_count"] == 1
    assert section(may_report, "certificate")["certificate_period_count"] == 2
    assert section(may_report, "certificate")["certificate_live_count"] == 2
    assert section(may_report, "label_proof")["lproof_period_count"] == 2
    assert section(may_report, "label_proof")["lproof_live_count"] == 1
    assert section(may_report, "allergen_swab")["aswab_period_count"] == 2
    assert section(may_report, "allergen_swab")["aswab_live_count"] == 1
    assert section(may_report, "instrument_check")["icheck_period_count"] == 2
    assert section(may_report, "instrument_check")["icheck_live_count"] == 1
