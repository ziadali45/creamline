"""Complaints, retained samples, shelf-life proof, composition.

Critical complaints name their lot before investigation starts.
Retained samples are weighed against the lot they came from.
Shelf life is proven by elapsed time, not by optimism. Composition
results cannot be filed with a pass flag that contradicts the
measured value against its limit.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record, Value
from creamline.domain_quality_lab import bench_cells
from creamline.errors import ValidationError, conflict
from creamline.guards import stamp_when
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    distinct_of,
    due_within,
    period_report,
    period_rows,
    pick,
)
from creamline.units import date_of, period_bounds, ratio_bp


def _complaint_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    if values.get("severity") == "critical" and not str(values.get("lot_reference") or "").strip():
        raise ValidationError(
            "complaint_lot_required", "a critical complaint must name the lot code from the pack"
        )
    if values.get("category") == "foreign_body" and values.get("severity") == "minor":
        raise ValidationError(
            "complaint_severity_floor", "a foreign-body complaint is at least major severity"
        )


def _retained_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    sampled, retain = date_of(values.get("sampled_on")), date_of(values.get("retain_until"))
    if sampled and retain and retain <= sampled:
        raise ValidationError(
            "retained_window", f"sample retained until {retain} no later than sampled {sampled}"
        )
    lot = store.get("finished_lot", str(values.get("finished_lot")))
    lot_grams = int(lot["units"] or 0) * int(lot["unit_weight_grams"] or 0)
    if int(values.get("quantity_grams") or 0) > lot_grams:
        raise conflict(
            "retained_exceeds_lot",
            f"sample of {values.get('quantity_grams')}g exceeds lot "
            f"{lot['code']!r} at {lot_grams}g",
        )
    if sampled and date_of(lot["packed_on"]) and sampled < date_of(lot["packed_on"]):  # type: ignore[operator]
        raise ValidationError(
            "retained_before_packing",
            f"sampled {sampled} before lot {lot['code']!r} was packed {lot['packed_on']}",
        )


def _shelf_life_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "passed":
        return
    started = date_of(record["started_on"]) or date.today()
    elapsed = (date.today() - started).days
    target_days = int(record["target_days"] or 0)
    if elapsed < target_days:
        raise conflict(
            "shelf_life_not_elapsed",
            f"test {record['code']!r} has run {elapsed} of {target_days} days; "
            f"it can pass on {started + timedelta(days=target_days)}",
        )


def _composition_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    result = int(values.get("result_milli") or 0)
    limit = int(values.get("limit_milli") or 0)
    within = bool(values.get("within_spec"))
    # pH is a band in practice, but the declared limit is its ceiling
    # here; every test type in this area is a maximum specification.
    if within and result > limit:
        raise ValidationError(
            "composition_pass_contradiction",
            f"result {result} exceeds limit {limit} but is filed within spec",
        )
    if not within and result <= limit:
        raise ValidationError(
            "composition_fail_contradiction",
            f"result {result} meets limit {limit} but is filed out of spec",
        )


register(
    "customer_complaint",
    validate=_complaint_validate,
    after_transition=stamp_when(
        "customer_complaint", "resolved", "resolved_on", "complaint_resolved", "category"
    ),
)
register("retained_sample", validate=_retained_validate)
register("shelf_life_test", before_transition=_shelf_life_transition)
register("composition_result", validate=_composition_validate)


def complaints_report(store: Store, period: str) -> dict[str, object]:
    """Complaint volume by category and severity, resolution ageing."""
    quality_depth_start, quality_depth_end = period_bounds(period)
    complaints = period_rows(store, "customer_complaint", "received_on", period)
    by_category = count_by(complaints, "category")
    by_severity = count_by(complaints, "severity")
    resolved = [r for r in complaints if r["status"] == "resolved" and r["resolved_on"]]
    resolution_days = [
        (
            (date_of(r["resolved_on"]) or quality_depth_end)
            - (date_of(r["received_on"]) or quality_depth_start)
        ).days
        for r in resolved
    ]
    open_rows = [r for r in complaints if r["status"] in ("open", "investigating")]
    complaints_report_figures: dict[str, object] = {
        "complaints": len(complaints),
        "by_category": by_category,
        "by_severity": by_severity,
        "open_count": len(open_rows),
        "open_critical": [
            pick(r, "code", "received_on", "product_name", "lot_reference")
            for r in open_rows
            if r["severity"] == "critical"
        ],
        "resolved_count": len(resolved),
        "average_resolution_days_tenths": (
            sum(resolution_days) * 10 // len(resolution_days) if resolution_days else 0
        ),
        "foreign_body_count": by_category.get("foreign_body", 0),
        "lots_named": len({str(r["lot_reference"]) for r in complaints if r["lot_reference"]}),
    }
    return period_report(period, **complaints_report_figures)


def retained_samples(store: Store, today: date) -> dict[str, object]:
    """Stored retained samples, disposal overdue and expiring named."""
    samples = store.all_records("retained_sample")
    stored = [s for s in samples if s["status"] in ("stored", "tested")]
    retained_samples_figures: dict[str, object] = {
        "stored_count": len(stored),
        "stored_grams": sum(int(s["quantity_grams"] or 0) for s in stored),
        "disposal_overdue": [
            pick(s, "code", "finished_lot", "retain_until", "storage_location")
            for s in stored
            if str(s["retain_until"]) < today.isoformat()
        ],
        "expiring_within_30d": [
            pick(s, "code", "finished_lot", "retain_until")
            for s in due_within(stored, "retain_until", today, 30)
        ],
        "tested_count": count_where(samples, "status", "tested"),
        "disposed_count": count_where(samples, "status", "disposed"),
        "lots_covered": distinct_of(stored, "finished_lot"),
    }
    return as_of_report(today, **retained_samples_figures)


def _running_row(test: Record, today: date) -> dict[str, object]:
    started = date_of(test["started_on"]) or today
    elapsed = max(0, (today - started).days)
    target = int(test["target_days"] or 1)
    return {
        **pick(test, "code", "product_name", "started_on", "target_days"),
        "elapsed_days": elapsed,
        "progress_bp": ratio_bp(min(elapsed, target), target),
        "completes_on": (started + timedelta(days=target)).isoformat(),
        "overdue_to_conclude": elapsed > target,
    }


def shelf_life_report(store: Store, today: date) -> dict[str, object]:
    """Running trials with progress, and proven shelf lives."""
    tests = store.all_records("shelf_life_test")
    running = [_running_row(test, today) for test in tests if test["status"] == "running"]
    passed = [t for t in tests if t["status"] == "passed"]
    shelf_life_report_figures: dict[str, object] = {
        "running": sorted(running, key=lambda row: str(row["completes_on"])),
        "running_count": len(running),
        "passed_count": len(passed),
        "failed_count": count_where(tests, "status", "failed"),
        "longest_proven_days": max((int(t["target_days"] or 0) for t in passed), default=0),
        "products_proven": sorted({str(t["product_name"]) for t in passed}),
    }
    return as_of_report(today, **shelf_life_report_figures)


def composition_report(store: Store, period: str) -> dict[str, object]:
    """Composition pass rate by test type, failures named."""
    results = period_rows(
        store, "composition_result", "sampled_on", period, only_statuses=("recorded",)
    )
    cells = bench_cells(results, lambda row: str(row["test_type"]), lambda r: not r["within_spec"])
    failures = [
        pick(
            r, "code", "sample_reference", "test_type", "sampled_on", "result_milli", "limit_milli"
        )
        for r in results
        if not r["within_spec"]
    ]
    composition_report_figures: dict[str, object] = {
        "results": len(results),
        "within_spec": sum(1 for r in results if r["within_spec"]),
        "pass_rate_bp": ratio_bp(sum(1 for r in results if r["within_spec"]), len(results))
        if results
        else 0,
        "by_test_type": [
            {
                "test_type": test_type,
                "results": cell["results"],
                "within_spec": int(str(cell["results"])) - int(str(cell["nonconforming"])),
                "pass_rate_bp": ratio_bp(
                    int(str(cell["results"])) - int(str(cell["nonconforming"])),
                    int(str(cell["results"])),
                ),
            }
            for test_type, cell in cells.items()
        ],
        "failures": failures,
    }
    return period_report(period, **composition_report_figures)
