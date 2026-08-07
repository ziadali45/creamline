"""Compliance integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_compliance_integrity import _compliance_scenario

from creamline.domain_compliance_integrity import compliance_integrity_report


def test_compliance_integrity_cells(seeded: SeedStore) -> None:
    _compliance_scenario(seeded)
    report = compliance_integrity_report(seeded, "2026-06")
    inspection_cells = section(report, "inspection")["by_result"]
    assert isinstance(inspection_cells, dict)
    # fmt: off
    assert inspection_cells["conditional"] == {
        'inspection_by_status': {'closed': 1, 'void': 2},
        'inspection_codes': ['inspection-1', 'inspection-4', 'inspection-7'],
        'inspection_count': 3, 'inspection_live': 0, 'inspection_own_count': 3,
        'inspection_share_bp': 5000, 'inspection_version_mean': 2,
        'inspection_version_total': 6,
    }
    # fmt: on
    # fmt: off
    assert inspection_cells["fail"] == {
        'inspection_by_status': {'closed': 1, 'void': 1},
        'inspection_codes': ['inspection-2', 'inspection-5'], 'inspection_count': 2,
        'inspection_live': 0, 'inspection_own_count': 2, 'inspection_share_bp': 3333,
        'inspection_version_mean': 2, 'inspection_version_total': 4,
    }
    # fmt: on
    # fmt: off
    assert section(report, "inspection")["inspection_status_matrix"] == {
        'conditional|closed': 1, 'conditional|void': 2, 'fail|closed': 1, 'fail|void': 1,
        'pass|recorded': 1,
    }
    # fmt: on
    compliance_action_cells = section(report, "compliance_action")["by_owner"]
    assert isinstance(compliance_action_cells, dict)
    # fmt: off
    assert compliance_action_cells["None"] == {
        'caction_by_status': {'done': 1, 'waived': 1},
        'caction_codes': ['compliance-action-2', 'compliance-action-5'],
        'caction_count': 2, 'caction_live': 0, 'caction_own_count': 2,
        'caction_share_bp': 3333, 'caction_version_mean': 2, 'caction_version_total': 4,
    }
    # fmt: on
    # fmt: off
    assert compliance_action_cells["owner 1"] == {
        'caction_by_status': {'waived': 1}, 'caction_codes': ['compliance-action-1'],
        'caction_count': 1, 'caction_live': 0, 'caction_own_count': 1,
        'caction_share_bp': 1667, 'caction_version_mean': 2, 'caction_version_total': 2,
    }
    # fmt: on
    # fmt: off
    assert section(report, "compliance_action")["caction_status_matrix"] == {
        'None|done': 1, 'None|waived': 1, 'owner 1|waived': 1, 'owner 3|open': 1,
        'owner 4|done': 1, 'owner 7|waived': 1,
    }
    # fmt: on
    certificate_cells = section(report, "certificate")["by_kind"]
    assert isinstance(certificate_cells, dict)
    # fmt: off
    assert certificate_cells["animal_welfare"] == {
        'certificate_by_status': {'active': 1}, 'certificate_codes': ['certificate-3'],
        'certificate_count': 1, 'certificate_live': 1, 'certificate_own_count': 1,
        'certificate_share_bp': 1667, 'certificate_version_mean': 1,
        'certificate_version_total': 1,
    }
    # fmt: on
    # fmt: off
    assert certificate_cells["export_health"] == {
        'certificate_by_status': {'expired': 1, 'suspended': 1},
        'certificate_codes': ['certificate-2', 'certificate-7'], 'certificate_count': 2,
        'certificate_live': 1, 'certificate_own_count': 2, 'certificate_share_bp': 3333,
        'certificate_version_mean': 2, 'certificate_version_total': 4,
    }
    # fmt: on
    # fmt: off
    assert section(report, "certificate")["certificate_status_matrix"] == {
        'animal_welfare|active': 1, 'export_health|expired': 1,
        'export_health|suspended': 1, 'food_safety|expired': 1, 'organic|expired': 1,
        'other|suspended': 1,
    }
    # fmt: on
    label_proof_cells = section(report, "label_proof")["by_product_name"]
    assert isinstance(label_proof_cells, dict)
    # fmt: off
    assert label_proof_cells["product name 1"] == {
        'lproof_by_status': {'rejected': 1}, 'lproof_codes': ['label-proof-1'],
        'lproof_count': 1, 'lproof_label_version_mean': 11,
        'lproof_label_version_total': 11, 'lproof_live': 0, 'lproof_own_count': 1,
        'lproof_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert label_proof_cells["product name 2"] == {
        'lproof_by_status': {'approved': 1}, 'lproof_codes': ['label-proof-2'],
        'lproof_count': 1, 'lproof_label_version_mean': 19,
        'lproof_label_version_total': 19, 'lproof_live': 0, 'lproof_own_count': 1,
        'lproof_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "label_proof")["lproof_status_matrix"] == {
        'product name 1|rejected': 1, 'product name 2|approved': 1,
        'product name 3|draft': 1, 'product name 4|approved': 1,
        'product name 5|rejected': 1, 'product name 7|rejected': 1,
    }
    # fmt: on
    allergen_swab_cells = section(report, "allergen_swab")["by_allergen"]
    assert isinstance(allergen_swab_cells, dict)
    # fmt: off
    assert allergen_swab_cells["egg"] == {
        'aswab_by_status': {'void': 1}, 'aswab_codes': ['allergen-swab-1'],
        'aswab_count': 1, 'aswab_live': 0, 'aswab_own_count': 1, 'aswab_share_bp': 1667,
        'aswab_version_mean': 2, 'aswab_version_total': 2,
    }
    # fmt: on
    # fmt: off
    assert allergen_swab_cells["gluten"] == {
        'aswab_by_status': {'void': 1}, 'aswab_codes': ['allergen-swab-4'],
        'aswab_count': 1, 'aswab_live': 0, 'aswab_own_count': 1, 'aswab_share_bp': 1667,
        'aswab_version_mean': 2, 'aswab_version_total': 2,
    }
    # fmt: on
    # fmt: off
    assert section(report, "allergen_swab")["aswab_status_matrix"] == {
        'egg|void': 1, 'gluten|void': 1, 'milk|void': 1, 'nut|recorded': 1,
        'soy|void': 2,
    }
    # fmt: on
    instrument_check_cells = section(report, "instrument_check")["by_instrument"]
    assert isinstance(instrument_check_cells, dict)
    # fmt: off
    assert instrument_check_cells["instrument 1"] == {
        'icheck_by_status': {'void': 1}, 'icheck_codes': ['instrument-check-1'],
        'icheck_count': 1, 'icheck_live': 0, 'icheck_reading_milli_total': 60,
        'icheck_reference_milli_mean': 60, 'icheck_reference_milli_total': 60,
        'icheck_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert instrument_check_cells["instrument 2"] == {
        'icheck_by_status': {'void': 1}, 'icheck_codes': ['instrument-check-2'],
        'icheck_count': 1, 'icheck_live': 0, 'icheck_reading_milli_total': 80,
        'icheck_reference_milli_mean': 80, 'icheck_reference_milli_total': 80,
        'icheck_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "instrument_check")["icheck_status_matrix"] == {
        'instrument 1|void': 1, 'instrument 2|void': 1, 'instrument 3|recorded': 1,
        'instrument 4|void': 1, 'instrument 5|void': 1, 'instrument 7|void': 1,
    }
    # fmt: on


def test_compliance_integrity_empty(seeded: SeedStore) -> None:
    report = compliance_integrity_report(seeded, "2027-01")
    assert section(report, "inspection")["inspection_period_count"] == 0
    assert section(report, "inspection")["inspection_live_bp"] is None
    assert section(report, "compliance_action")["caction_period_count"] == 0
    assert section(report, "compliance_action")["caction_live_bp"] is None
    assert section(report, "certificate")["certificate_period_count"] == 0
    assert section(report, "certificate")["certificate_live_bp"] is None
    assert section(report, "label_proof")["lproof_period_count"] == 0
    assert section(report, "label_proof")["lproof_live_bp"] is None
    assert section(report, "allergen_swab")["aswab_period_count"] == 0
    assert section(report, "allergen_swab")["aswab_live_bp"] is None
    assert section(report, "instrument_check")["icheck_period_count"] == 0
    assert section(report, "instrument_check")["icheck_live_bp"] is None
    assert section(report, "gaps")["audit_cost_cents"] is None
    assert section(report, "gaps")["inspector_travel_minutes"] is None
    assert section(report, "gaps")["evidence_pages"] is None
    assert section(report, "gaps")["fine_cents"] is None


def test_compliance_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("compliance")
    report = group.json("compliance-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["audit_cost_cents"] is None
    text = group.ok("compliance-integrity", "2026-06").out
    assert "audit_cost_cents" in text
