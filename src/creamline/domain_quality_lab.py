"""Laboratory quality rules and reports.

Proficiency z-scores must agree with the assigned value and
scheme deviation. Instrument checks judge deviation against
tolerance, one per instrument per day. A failed allergen swab
states its corrective action. Label approval requires both
declared panels, segregated from the proofer. Microbiology
exceedances are named, never averaged.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    ratio_bp_or_none,
)
from creamline.units import int_field, ratio_bp

Z_QUESTIONABLE_MILLI = 2000
Z_ACTION_MILLI = 3000


def expected_z_milli(assigned: int, measured: int, sd: int) -> int:
    """Signed z-score in milli-units, rounded half away from zero."""
    numerator = (measured - assigned) * 1000
    quotient, remainder = divmod(abs(numerator), sd)
    if remainder * 2 >= sd:
        quotient += 1
    return quotient if numerator >= 0 else -quotient


def headroom_bp(result: int, limit: int) -> int | None:
    """Margin under a maximum limit in bp of it; None at a zero limit."""
    return (limit - result) * 10000 // limit if limit > 0 else None


def bench_cell(rows: list[Record], bad: Callable[[Record], bool]) -> dict[str, object]:
    """One bench tally: results, nonconforming count and its bp."""
    fails = sum(1 for row in rows if bad(row))
    return {
        "results": len(rows),
        "nonconforming": fails,
        "nonconforming_bp": ratio_bp_or_none(fails, len(rows)),
    }


def bench_cells(
    rows: list[Record], key: Callable[[Record], str], bad: Callable[[Record], bool]
) -> dict[str, dict[str, object]]:
    """Bench tallies per key value, keys sorted for stable reports."""
    return {name: bench_cell(group, bad) for name, group in sorted(grouped_by(rows, key).items())}


def repeat_rows(
    rows: list[Record], field: str, bad: Callable[[Record], bool]
) -> list[dict[str, object]]:
    """Field values seen at least twice, busiest first, with fail counts."""
    found = [
        {field: name, "results": len(group), "nonconforming": sum(1 for r in group if bad(r))}
        for name, group in grouped_by(rows, field).items()
        if len(group) >= 2
    ]
    return sorted(found, key=lambda row: (-int(str(row["results"])), str(row[field])))


def _proficiency_validate(store: Store, values: Record, existing: Record | None) -> None:
    expected = expected_z_milli(
        int_field(values, "assigned_milli"),
        int_field(values, "measured_milli"),
        int_field(values, "sd_milli"),
    )
    if abs(int_field(values, "z_score_milli") - expected) > 1:
        raise ValidationError(
            "lab_proficiency_z_mismatch",
            f"measured {int_field(values, 'measured_milli')} against assigned "
            f"{int_field(values, 'assigned_milli')} with sd {int_field(values, 'sd_milli')} "
            f"is z {expected} milli, not {int_field(values, 'z_score_milli')}",
        )
    store.require_unique(
        "lab_proficiency",
        {
            "scheme": values.get("scheme"),
            "round_on": values.get("round_on"),
            "analyte": values.get("analyte"),
            "status": "recorded",
        },
        "lab_proficiency_duplicate",
        f"a {values.get('analyte')} result in scheme "
        f"{values.get('scheme')!r} round {values.get('round_on')}",
        existing=existing,
    )


def _instrument_validate(store: Store, values: Record, existing: Record | None) -> None:
    store.require_unique(
        "instrument_check",
        {
            "instrument": values.get("instrument"),
            "checked_on": values.get("checked_on"),
            "status": "recorded",
        },
        "instrument_check_duplicate",
        f"a check of {values.get('instrument')!r} on {values.get('checked_on')}",
        existing=existing,
    )


def _swab_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("result") == "fail" and not str(values.get("corrective_action") or "").strip():
        raise ValidationError(
            "allergen_swab_fail_no_action",
            f"failed {values.get('allergen')} swab at "
            f"{values.get('location')!r} states no corrective action",
        )


def _proof_validate(store: Store, values: Record, existing: Record | None) -> None:
    store.require_unique(
        "label_proof",
        {
            "product_name": values.get("product_name"),
            "label_version": values.get("label_version"),
        },
        "label_proof_duplicate_version",
        f"a proof of {values.get('product_name')!r} version {values.get('label_version')}",
        existing=existing,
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
        if not int_field(record, field)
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
        if Z_QUESTIONABLE_MILLI < abs(int_field(row, "z_score_milli")) <= Z_ACTION_MILLI
    ]
    action = [row for row in proficiency if abs(int_field(row, "z_score_milli")) > Z_ACTION_MILLI]
    failed_checks = [
        row
        for row in checks
        if abs(int_field(row, "reading_milli") - int_field(row, "reference_milli"))
        > int_field(row, "tolerance_milli")
    ]
    drift_by_instrument = {
        name: int_field(row, "reading_milli") - int_field(row, "reference_milli")
        for name, row in latest_by(checks, "instrument", "checked_on", "code").items()
    }
    failed_swabs = [row for row in swabs if row["result"] == "fail"]
    exceedances = [
        {
            "result": row["code"],
            **pick(row, "sample_reference", "organism", "sampled_on"),
            "count_cfu": int_field(row, "count_cfu"),
            "limit_cfu": int_field(row, "limit_cfu"),
        }
        for row in sorted(micro, key=lambda item: str(item["sampled_on"]))
        if int_field(row, "count_cfu") > int_field(row, "limit_cfu")
    ]
    lab_quality_report_figures: dict[str, object] = {
        "proficiency_results": len(proficiency),
        "proficiency_questionable": [
            {
                "result": row["code"],
                "analyte": row["analyte"],
                "z_score_milli": int_field(row, "z_score_milli"),
            }
            for row in questionable
        ],
        "proficiency_action": [
            {
                "result": row["code"],
                "analyte": row["analyte"],
                "z_score_milli": int_field(row, "z_score_milli"),
            }
            for row in action
        ],
        "instrument_checks": len(checks),
        "instrument_failures": len(failed_checks),
        "instrument_pass_bp": (
            ratio_bp(len(checks) - len(failed_checks), len(checks)) if checks else 0
        ),
        "latest_drift_milli": drift_by_instrument,
        "swabs": len(swabs),
        "swab_failures": len(failed_swabs),
        "swab_fail_bp": ratio_bp(len(failed_swabs), len(swabs)) if swabs else 0,
        "swab_failures_by_location": count_by(failed_swabs, "location"),
        "micro_results": len(micro),
        "micro_exceedances": exceedances,
    }
    return period_report(period, **lab_quality_report_figures)


def label_proof_report(store: Store, today: date) -> dict[str, object]:
    """Current approved label version per product, drafts waiting."""
    proofs = store.all_records("label_proof")
    approved: dict[str, Record] = {}
    for row in proofs:
        if row["status"] != "approved":
            continue
        current = approved.get(str(row["product_name"]))
        if current is None or int_field(row, "label_version") > int_field(current, "label_version"):
            approved[str(row["product_name"])] = row
    drafts = grouped_by(proofs, "product_name", where=lambda row: row["status"] == "draft")
    products = [
        {
            "product_name": product,
            "approved_version": (
                int_field(approved[product], "label_version") if product in approved else 0
            ),
            "draft_versions": sorted(
                int_field(row, "label_version") for row in drafts.get(product, [])
            ),
        }
        for product in sorted({str(row["product_name"]) for row in proofs})
    ]
    label_proof_report_figures: dict[str, object] = {
        "products": len(products),
        "without_approved": sum(1 for row in products if not row["approved_version"]),
        "drafts_waiting": sum(len(rows) for rows in drafts.values()),
        "register": products,
    }
    return as_of_report(today, **label_proof_report_figures)


register("lab_proficiency", validate=_proficiency_validate)
register("instrument_check", validate=_instrument_validate)
register("allergen_swab", validate=_swab_validate)
register("label_proof", validate=_proof_validate, before_transition=_proof_before_transition)
