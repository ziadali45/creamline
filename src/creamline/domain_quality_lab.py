"""Laboratory quality rules and reports.

Proficiency z-scores must agree with the assigned value and
scheme deviation. Instrument checks judge deviation against
tolerance, one per instrument per day. A failed allergen swab
states its corrective action. Label approval requires both
declared panels, segregated from the proofer. Microbiology
exceedances are named, never averaged.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import as_of_report, count_by, period_report, period_rows
from creamline.units import ratio_bp

Z_QUESTIONABLE_MILLI = 2000
Z_ACTION_MILLI = 3000


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def expected_z_milli(assigned: int, measured: int, sd: int) -> int:
    """Signed z-score in milli-units, rounded half away from zero."""
    numerator = (measured - assigned) * 1000
    quotient, remainder = divmod(abs(numerator), sd)
    if remainder * 2 >= sd:
        quotient += 1
    return quotient if numerator >= 0 else -quotient


def _proficiency_validate(store: Store, values: Record, existing: Record | None) -> None:
    expected = expected_z_milli(
        _int(values, "assigned_milli"),
        _int(values, "measured_milli"),
        _int(values, "sd_milli"),
    )
    if abs(_int(values, "z_score_milli") - expected) > 1:
        raise ValidationError(
            "lab_proficiency_z_mismatch",
            f"measured {_int(values, 'measured_milli')} against assigned "
            f"{_int(values, 'assigned_milli')} with sd {_int(values, 'sd_milli')} "
            f"is z {expected} milli, not {_int(values, 'z_score_milli')}",
        )
    require_unique(
        store,
        "lab_proficiency",
        {
            "scheme": values.get("scheme"),
            "round_on": values.get("round_on"),
            "analyte": values.get("analyte"),
            "status": "recorded",
        },
        existing,
        "lab_proficiency_duplicate",
        f"a {values.get('analyte')} result in scheme "
        f"{values.get('scheme')!r} round {values.get('round_on')}",
    )


def _instrument_validate(store: Store, values: Record, existing: Record | None) -> None:
    require_unique(
        store,
        "instrument_check",
        {
            "instrument": values.get("instrument"),
            "checked_on": values.get("checked_on"),
            "status": "recorded",
        },
        existing,
        "instrument_check_duplicate",
        f"a check of {values.get('instrument')!r} on {values.get('checked_on')}",
    )


def _swab_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("result") == "fail" and not str(values.get("corrective_action") or "").strip():
        raise ValidationError(
            "allergen_swab_fail_no_action",
            f"failed {values.get('allergen')} swab at "
            f"{values.get('location')!r} states no corrective action",
        )


def _proof_validate(store: Store, values: Record, existing: Record | None) -> None:
    require_unique(
        store,
        "label_proof",
        {
            "product_name": values.get("product_name"),
            "label_version": values.get("label_version"),
        },
        existing,
        "label_proof_duplicate_version",
        f"a proof of {values.get('product_name')!r} version {values.get('label_version')}",
        where=lambda row: row["status"] in ("draft", "approved"),
    )


def _proof_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "approved":
        return
    missing = [
        panel
        for panel, field in (
            ("allergen", "allergens_declared"),
            ("nutrition", "nutrition_declared"),
        )
        if not _int(record, field)
    ]
    if missing:
        raise conflict(
            "label_proof_panels_missing",
            f"label proof {record['code']!r} lacks {' and '.join(missing)} "
            "panel declaration and cannot be approved",
        )


def lab_quality_report(store: Store, period: str) -> dict[str, object]:
    """Proficiency bands, instrument drift, swabs, micro exceedances."""
    proficiency = period_rows(
        store, "lab_proficiency", "round_on", period, only_statuses=("recorded",)
    )
    checks = period_rows(
        store, "instrument_check", "checked_on", period, only_statuses=("recorded",)
    )
    swabs = period_rows(store, "allergen_swab", "swabbed_on", period, only_statuses=("recorded",))
    micro = period_rows(store, "micro_result", "sampled_on", period, only_statuses=("recorded",))
    questionable = [
        row
        for row in proficiency
        if Z_QUESTIONABLE_MILLI < abs(_int(row, "z_score_milli")) <= Z_ACTION_MILLI
    ]
    action = [row for row in proficiency if abs(_int(row, "z_score_milli")) > Z_ACTION_MILLI]
    failed_checks = [
        row
        for row in checks
        if abs(_int(row, "reading_milli") - _int(row, "reference_milli"))
        > _int(row, "tolerance_milli")
    ]
    drift_by_instrument: dict[str, int] = {}
    for row in sorted(checks, key=lambda item: str(item["checked_on"])):
        drift_by_instrument[str(row["instrument"])] = _int(row, "reading_milli") - _int(
            row, "reference_milli"
        )
    failed_swabs = [row for row in swabs if row["result"] == "fail"]
    exceedances = [
        {
            "result": row["code"],
            "sample_reference": row["sample_reference"],
            "organism": row["organism"],
            "sampled_on": row["sampled_on"],
            "count_cfu": _int(row, "count_cfu"),
            "limit_cfu": _int(row, "limit_cfu"),
        }
        for row in sorted(micro, key=lambda item: str(item["sampled_on"]))
        if _int(row, "count_cfu") > _int(row, "limit_cfu")
    ]
    return period_report(
        period,
        proficiency_results=len(proficiency),
        proficiency_questionable=[
            {
                "result": row["code"],
                "analyte": row["analyte"],
                "z_score_milli": _int(row, "z_score_milli"),
            }
            for row in questionable
        ],
        proficiency_action=[
            {
                "result": row["code"],
                "analyte": row["analyte"],
                "z_score_milli": _int(row, "z_score_milli"),
            }
            for row in action
        ],
        instrument_checks=len(checks),
        instrument_failures=len(failed_checks),
        instrument_pass_bp=(
            ratio_bp(len(checks) - len(failed_checks), len(checks)) if checks else 0
        ),
        latest_drift_milli=drift_by_instrument,
        swabs=len(swabs),
        swab_failures=len(failed_swabs),
        swab_fail_bp=ratio_bp(len(failed_swabs), len(swabs)) if swabs else 0,
        swab_failures_by_location=count_by(failed_swabs, "location"),
        micro_results=len(micro),
        micro_exceedances=exceedances,
    )


def label_proof_report(store: Store, today: date) -> dict[str, object]:
    """Current approved label version per product, drafts waiting."""
    proofs = store.all_records("label_proof")
    approved: dict[str, Record] = {}
    for row in proofs:
        if row["status"] != "approved":
            continue
        current = approved.get(str(row["product_name"]))
        if current is None or _int(row, "label_version") > _int(current, "label_version"):
            approved[str(row["product_name"])] = row
    drafts: dict[str, list[Record]] = defaultdict(list)
    for row in proofs:
        if row["status"] == "draft":
            drafts[str(row["product_name"])].append(row)
    products = [
        {
            "product_name": product,
            "approved_version": (
                _int(approved[product], "label_version") if product in approved else 0
            ),
            "draft_versions": sorted(_int(row, "label_version") for row in drafts.get(product, [])),
        }
        for product in sorted({str(row["product_name"]) for row in proofs})
    ]
    return as_of_report(
        today,
        products=len(products),
        without_approved=sum(1 for row in products if not row["approved_version"]),
        drafts_waiting=sum(len(rows) for rows in drafts.values()),
        register=products,
    )


register("lab_proficiency", validate=_proficiency_validate)
register("instrument_check", validate=_instrument_validate)
register("allergen_swab", validate=_swab_validate)
register("label_proof", validate=_proof_validate, before_transition=_proof_before_transition)
