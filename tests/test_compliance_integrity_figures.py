"""Compliance integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_compliance_integrity import _compliance_scenario

from creamline.domain_compliance_integrity import compliance_integrity_report


def test_compliance_integrity_figures(seeded: SeedStore) -> None:
    _compliance_scenario(seeded)
    report = compliance_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    inspection_section = section(report, "inspection")
    assert inspection_section["inspection_all_count"] == 9
    assert inspection_section["inspection_by_status"] == {"closed": 2, "recorded": 1, "void": 3}
    # fmt: off
    assert inspection_section["inspection_closed_codes"] == [
        'inspection-1', 'inspection-2', 'inspection-4', 'inspection-5', 'inspection-7',
    ]
    # fmt: on
    assert inspection_section["inspection_closed_count"] == 5
    assert inspection_section["inspection_distinct_result"] == 3
    assert inspection_section["inspection_earliest"] == "2026-06-02"
    # fmt: off
    assert inspection_section["inspection_lag_distribution"] == {
        'count': 6, 'max': 390, 'mean': 358, 'median': 360, 'min': 324, 'total': 2150,
    }
    # fmt: on
    compliance_action_section = section(report, "compliance_action")
    assert compliance_action_section["caction_all_count"] == 9
    assert compliance_action_section["caction_by_status"] == {"done": 2, "open": 1, "waived": 3}
    # fmt: off
    assert compliance_action_section["caction_closed_codes"] == [
        'compliance-action-1', 'compliance-action-2', 'compliance-action-4',
        'compliance-action-5', 'compliance-action-7',
    ]
    # fmt: on
    assert compliance_action_section["caction_closed_count"] == 5
    assert compliance_action_section["caction_distinct_owner"] == 5
    assert compliance_action_section["caction_earliest"] == "2026-06-02"
    # fmt: off
    assert compliance_action_section["caction_lag_distribution"] == {
        'count': 6, 'max': 3, 'mean': 3, 'median': 3, 'min': 3, 'total': 18,
    }
    # fmt: on
    certificate_section = section(report, "certificate")
    assert certificate_section["certificate_all_count"] == 9
    # fmt: off
    assert certificate_section["certificate_by_status"] == {
        'active': 1, 'expired': 3, 'suspended': 2,
    }
    # fmt: on
    # fmt: off
    assert certificate_section["certificate_closed_codes"] == [
        'certificate-1', 'certificate-5', 'certificate-7',
    ]
    # fmt: on
    assert certificate_section["certificate_closed_count"] == 3
    assert certificate_section["certificate_distinct_kind"] == 5
    assert certificate_section["certificate_earliest"] == "2026-06-02"
    # fmt: off
    assert certificate_section["certificate_lag_distribution"] == {
        'count': 6, 'max': 390, 'mean': 358, 'median': 360, 'min': 324, 'total': 2150,
    }
    # fmt: on
    label_proof_section = section(report, "label_proof")
    assert label_proof_section["lproof_all_count"] == 9
    assert label_proof_section["lproof_by_status"] == {"approved": 2, "draft": 1, "rejected": 3}
    # fmt: off
    assert label_proof_section["lproof_closed_codes"] == [
        'label-proof-1', 'label-proof-2', 'label-proof-4', 'label-proof-5',
        'label-proof-7',
    ]
    # fmt: on
    assert label_proof_section["lproof_closed_count"] == 5
    assert label_proof_section["lproof_distinct_product_name"] == 6
    assert label_proof_section["lproof_earliest"] == "2026-06-02"
    # fmt: off
    assert label_proof_section["lproof_label_version_distribution"] == {
        'count': 6, 'max': 59, 'mean': 32, 'median': 31, 'min': 11, 'total': 194,
    }
    # fmt: on
    allergen_swab_section = section(report, "allergen_swab")
    assert allergen_swab_section["aswab_all_count"] == 9
    assert allergen_swab_section["aswab_by_status"] == {"recorded": 1, "void": 5}
    # fmt: off
    assert allergen_swab_section["aswab_closed_codes"] == [
        'allergen-swab-1', 'allergen-swab-2', 'allergen-swab-4', 'allergen-swab-5',
        'allergen-swab-7',
    ]
    # fmt: on
    assert allergen_swab_section["aswab_closed_count"] == 5
    assert allergen_swab_section["aswab_distinct_allergen"] == 5
    assert allergen_swab_section["aswab_earliest"] == "2026-06-02"
    # fmt: off
    assert allergen_swab_section["aswab_lag_distribution"] == {
        'count': 6, 'max': 0, 'mean': 0, 'median': 0, 'min': 0, 'total': 0,
    }
    # fmt: on
    assert allergen_swab_section["aswab_largest"] == "allergen-swab-1"
    instrument_check_section = section(report, "instrument_check")
    assert instrument_check_section["icheck_all_count"] == 9
    assert instrument_check_section["icheck_by_status"] == {"recorded": 1, "void": 5}
    # fmt: off
    assert instrument_check_section["icheck_closed_codes"] == [
        'instrument-check-1', 'instrument-check-2', 'instrument-check-4',
        'instrument-check-5', 'instrument-check-7',
    ]
    # fmt: on
    assert instrument_check_section["icheck_closed_count"] == 5
    assert instrument_check_section["icheck_distinct_instrument"] == 6
    assert instrument_check_section["icheck_earliest"] == "2026-06-02"
    # fmt: off
    assert instrument_check_section["icheck_lag_distribution"] == {
        'count': 6, 'max': 0, 'mean': 0, 'median': 0, 'min': 0, 'total': 0,
    }
    # fmt: on
    compliance_action_agree = section(report, "compliance_action_agreement")
    assert compliance_action_agree["compliance_action_count"] == 9
    # fmt: off
    assert compliance_action_agree["compliance_action_per_inspection"] == {
        'inspection-0': 1, 'inspection-1': 1, 'inspection-2': 1, 'inspection-3': 1,
        'inspection-4': 1, 'inspection-5': 1, 'inspection-6': 1, 'inspection-7': 1,
        'inspection-8': 1,
    }
    # fmt: on
    # fmt: off
    assert compliance_action_agree["compliance_action_version_per_inspection"] == {
        'inspection-0': 1, 'inspection-1': 2, 'inspection-2': 2, 'inspection-3': 1,
        'inspection-4': 2, 'inspection-5': 2, 'inspection-6': 1, 'inspection-7': 2,
        'inspection-8': 2,
    }
    # fmt: on
    assert compliance_action_agree["compliance_action_version_total"] == 15
    assert compliance_action_agree["inspection_count"] == 9
    assert compliance_action_agree["inspection_cover_bp"] == 10000
    # fmt: off
    assert compliance_action_agree["inspection_with_compliance_action"] == [
        'inspection-0', 'inspection-1', 'inspection-2', 'inspection-3', 'inspection-4',
        'inspection-5', 'inspection-6', 'inspection-7', 'inspection-8',
    ]
    # fmt: on
    cycle_section = section(report, "cycle")
    assert cycle_section["allergen_swab_period_count"] == 6
    assert cycle_section["certificate_period_count"] == 6
    assert cycle_section["compliance_action_period_count"] == 6
    assert cycle_section["inspection_period_count"] == 6
    assert cycle_section["instrument_check_period_count"] == 6
    assert cycle_section["label_proof_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["allergen_swab_count"] == 2
    assert previous_section["allergen_swab_version"] == 3
    assert previous_section["certificate_count"] == 2
    assert previous_section["certificate_version"] == 3
    assert previous_section["compliance_action_count"] == 2
    assert previous_section["compliance_action_version"] == 3
    assert previous_section["inspection_count"] == 2
    assert previous_section["inspection_count_delta"] == 4
    assert previous_section["inspection_version"] == 3
    assert previous_section["instrument_check_count"] == 2
    assert previous_section["instrument_check_reference_milli"] == 240
    assert previous_section["label_proof_count"] == 2
    assert previous_section["label_proof_label_version"] == 70
    assert previous_section["period"] == "2026-05"
    gaps_section = section(report, "gaps")
    assert gaps_section["audit_cost_cents"] is None
    assert gaps_section["inspector_travel_minutes"] is None
    assert gaps_section["evidence_pages"] is None
    assert gaps_section["fine_cents"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'allergen_swab', 'certificate', 'cohort', 'compliance_action',
        'compliance_action_agreement', 'gaps', 'inspection', 'instrument_check',
        'label_proof', 'previous',
    ]
    # fmt: on
