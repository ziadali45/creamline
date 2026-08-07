"""Compliance integrity: inspections, corrective actions, and certificates agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_compliance_agreement import aswab_cells, icheck_cells, lproof_cells
from creamline.domain_compliance_sections import caction_cells, certificate_cells, inspection_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_COMPLIANCE_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "inspection": "period by inspected_on, grouped by result, sums of version",
    "compliance_action": "period by due_on, grouped by owner, sums of version",
    "certificate": "period by issued_on, grouped by kind, sums of version",
    "label_proof": "period by proofed_on, grouped by product_name, sums of label_version",
    "allergen_swab": "period by swabbed_on, grouped by allergen, sums of version",
    "instrument_check": "period by checked_on, grouped by instrument, sums of "
    "reference_milli, reading_milli, tolerance_milli",
    "compliance_action_agreement": "compliance_action grouped by inspection against every "
    "inspection; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "audit_cost_cents, inspector_travel_minutes, "
    "evidence_pages, fine_cents None; no record carries them",
}

_COMPLIANCE_GAPS = {
    "audit_cost_cents": None, "inspector_travel_minutes": None, "evidence_pages": None,
    "fine_cents": None,
}  # fmt: skip


def _compliance_headline(rows: dict[str, list[Record]], period: str) -> dict[str, int]:
    inspection = rows["inspection"]
    compliance_action = rows["compliance_action"]
    certificate = rows["certificate"]
    label_proof = rows["label_proof"]
    allergen_swab = rows["allergen_swab"]
    instrument_check = rows["instrument_check"]
    return {
        "inspection_count": len(in_period(inspection, "inspected_on", period)),
        "inspection_version": sum(
            int_field(r, "version") for r in in_period(inspection, "inspected_on", period)
        ),
        "compliance_action_count": len(in_period(compliance_action, "due_on", period)),
        "compliance_action_version": sum(
            int_field(r, "version") for r in in_period(compliance_action, "due_on", period)
        ),
        "certificate_count": len(in_period(certificate, "issued_on", period)),
        "certificate_version": sum(
            int_field(r, "version") for r in in_period(certificate, "issued_on", period)
        ),
        "label_proof_count": len(in_period(label_proof, "proofed_on", period)),
        "label_proof_label_version": sum(
            int_field(r, "label_version") for r in in_period(label_proof, "proofed_on", period)
        ),
        "allergen_swab_count": len(in_period(allergen_swab, "swabbed_on", period)),
        "allergen_swab_version": sum(
            int_field(r, "version") for r in in_period(allergen_swab, "swabbed_on", period)
        ),
        "instrument_check_count": len(in_period(instrument_check, "checked_on", period)),
        "instrument_check_reference_milli": sum(
            int_field(r, "reference_milli")
            for r in in_period(instrument_check, "checked_on", period)
        ),
    }


def _compliance_action_agreement(
    inspection: list[Record], compliance_action: list[Record]
) -> dict[str, object]:
    compliance_action_by_parent = grouped_by(compliance_action, "inspection")
    inspection_codes = sorted(str(r["code"]) for r in inspection)
    compliance_action_with = sorted(c for c in inspection_codes if c in compliance_action_by_parent)
    compliance_action_without = sorted(
        c for c in inspection_codes if c not in compliance_action_by_parent
    )
    compliance_action_cover = ratio_bp_or_none(len(compliance_action_with), len(inspection_codes))
    compliance_action_amt_by = {
        c: total_of(compliance_action_by_parent.get(c, []), "version") for c in inspection_codes
    }
    compliance_action_n_by = {
        c: len(compliance_action_by_parent.get(c, [])) for c in inspection_codes
    }
    compliance_action_amt_total = total_of(compliance_action, "version")
    return {
        "inspection_count": len(inspection), "compliance_action_count": len(compliance_action),
        "inspection_with_compliance_action": compliance_action_with,
        "inspection_without_compliance_action": compliance_action_without,
        "inspection_cover_bp": compliance_action_cover,
        "compliance_action_version_total": compliance_action_amt_total,
        "compliance_action_per_inspection": compliance_action_n_by,
        "compliance_action_version_per_inspection": compliance_action_amt_by,
    }  # fmt: skip


def compliance_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Compliance integrity: inspections, corrective actions, and certificates agreed."""
    compliance_start, compliance_end = period_bounds(period)
    inspection = store.all_records("inspection")
    compliance_action = store.all_records("compliance_action")
    certificate = store.all_records("certificate")
    label_proof = store.all_records("label_proof")
    allergen_swab = store.all_records("allergen_swab")
    instrument_check = store.all_records("instrument_check")
    compliance_cohorts = {
        "inspection": inspection, "compliance_action": compliance_action,
        "certificate": certificate, "label_proof": label_proof, "allergen_swab": allergen_swab,
        "instrument_check": instrument_check,
    }  # fmt: skip
    compliance_headline_now = _compliance_headline(compliance_cohorts, period)
    compliance_previous = _compliance_headline(compliance_cohorts, previous_period(period))
    inspection_section = inspection_cells(inspection, compliance_start, compliance_end)
    compliance_action_section = caction_cells(compliance_action, compliance_start, compliance_end)
    certificate_section = certificate_cells(certificate, compliance_start, compliance_end)
    label_proof_section = lproof_cells(label_proof, compliance_start, compliance_end)
    allergen_swab_section = aswab_cells(allergen_swab, compliance_start, compliance_end)
    instrument_check_section = icheck_cells(instrument_check, compliance_start, compliance_end)
    compliance_sections: dict[str, object] = {
        "inspection": inspection_section,
        "compliance_action": compliance_action_section,
        "certificate": certificate_section,
        "label_proof": label_proof_section,
        "allergen_swab": allergen_swab_section,
        "instrument_check": instrument_check_section,
        "compliance_action_agreement": _compliance_action_agreement(inspection, compliance_action),
        "cycle": {
            "inspection_period_count": inspection_section["inspection_period_count"],
            "compliance_action_period_count": compliance_action_section["caction_period_count"],
            "certificate_period_count": certificate_section["certificate_period_count"],
            "label_proof_period_count": label_proof_section["lproof_period_count"],
            "allergen_swab_period_count": allergen_swab_section["aswab_period_count"],
            "instrument_check_period_count": instrument_check_section["icheck_period_count"],
        },
        "previous": previous_section(
            period,
            compliance_previous,
            inspection_count_delta=compliance_headline_now["inspection_count"]
            - compliance_previous["inspection_count"],
        ),
    }
    return analytics_report(
        period, _COMPLIANCE_BASIS, compliance_sections, gaps=dict(_COMPLIANCE_GAPS)
    )
