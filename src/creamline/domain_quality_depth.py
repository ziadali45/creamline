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
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp


def _complaint_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    if values.get("severity") == "critical" and not str(values.get("lot_reference") or "").strip():
        raise ValidationError(
            "complaint_lot_required",
            "a critical complaint must name the lot code from the pack",
        )
    if values.get("category") == "foreign_body" and values.get("severity") == "minor":
        raise ValidationError(
            "complaint_severity_floor",
            "a foreign-body complaint is at least major severity",
        )


def _complaint_after(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "resolved" and not record.get("resolved_on"):
        store.adjust(
            "customer_complaint",
            str(record["code"]),
            {"resolved_on": date.today().isoformat()},
            actor,
            "complaint_resolved",
            str(record["category"]),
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
    after_transition=_complaint_after,
)
register("retained_sample", validate=_retained_validate)
register("shelf_life_test", before_transition=_shelf_life_transition)
register("composition_result", validate=_composition_validate)


def complaints_report(store: Store, period: str) -> dict[str, object]:
    """Complaint volume by category and severity, resolution ageing."""
    start, end = period_bounds(period)
    complaints = [
        row
        for row in store.all_records("customer_complaint")
        if start.isoformat() <= str(row["received_on"]) <= end.isoformat()
    ]
    by_category: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for row in complaints:
        by_category[str(row["category"])] = by_category.get(str(row["category"]), 0) + 1
        by_severity[str(row["severity"])] = by_severity.get(str(row["severity"]), 0) + 1
    resolved = [r for r in complaints if r["status"] == "resolved" and r["resolved_on"]]
    resolution_days = [
        ((date_of(r["resolved_on"]) or end) - (date_of(r["received_on"]) or start)).days
        for r in resolved
    ]
    open_rows = [r for r in complaints if r["status"] in ("open", "investigating")]
    return {
        "period": period,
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


def retained_samples(store: Store, today: date) -> dict[str, object]:
    """Stored retained samples, disposal overdue and expiring named."""
    samples = store.all_records("retained_sample")
    stored = [s for s in samples if s["status"] in ("stored", "tested")]
    horizon = (today + timedelta(days=30)).isoformat()
    return {
        "as_of": today.isoformat(),
        "stored_count": len(stored),
        "stored_grams": sum(int(s["quantity_grams"] or 0) for s in stored),
        "disposal_overdue": [
            pick(s, "code", "finished_lot", "retain_until", "storage_location")
            for s in stored
            if str(s["retain_until"]) < today.isoformat()
        ],
        "expiring_within_30d": [
            pick(s, "code", "finished_lot", "retain_until")
            for s in stored
            if today.isoformat() <= str(s["retain_until"]) <= horizon
        ],
        "tested_count": sum(1 for s in samples if s["status"] == "tested"),
        "disposed_count": sum(1 for s in samples if s["status"] == "disposed"),
        "lots_covered": len({str(s["finished_lot"]) for s in stored}),
    }


def shelf_life_report(store: Store, today: date) -> dict[str, object]:
    """Running trials with progress, and proven shelf lives."""
    tests = store.all_records("shelf_life_test")
    running: list[dict[str, object]] = []
    for test in tests:
        if test["status"] != "running":
            continue
        started = date_of(test["started_on"]) or today
        elapsed = max(0, (today - started).days)
        target = int(test["target_days"] or 1)
        running.append(
            {
                **pick(test, "code", "product_name", "started_on", "target_days"),
                "elapsed_days": elapsed,
                "progress_bp": ratio_bp(min(elapsed, target), target),
                "completes_on": (started + timedelta(days=target)).isoformat(),
                "overdue_to_conclude": elapsed > target,
            }
        )
    passed = [t for t in tests if t["status"] == "passed"]
    return {
        "as_of": today.isoformat(),
        "running": sorted(running, key=lambda row: str(row["completes_on"])),
        "running_count": len(running),
        "passed_count": len(passed),
        "failed_count": sum(1 for t in tests if t["status"] == "failed"),
        "longest_proven_days": max((int(t["target_days"] or 0) for t in passed), default=0),
        "products_proven": sorted({str(t["product_name"]) for t in passed}),
    }


def composition_report(store: Store, period: str) -> dict[str, object]:
    """Composition pass rate by test type, failures named."""
    start, end = period_bounds(period)
    results = [
        row
        for row in store.all_records("composition_result", filters={"status": "recorded"})
        if start.isoformat() <= str(row["sampled_on"]) <= end.isoformat()
    ]
    by_type: dict[str, dict[str, int]] = {}
    for row in results:
        bucket = by_type.setdefault(str(row["test_type"]), {"results": 0, "within_spec": 0})
        bucket["results"] += 1
        bucket["within_spec"] += 1 if row["within_spec"] else 0
    failures = [
        pick(
            r, "code", "sample_reference", "test_type", "sampled_on", "result_milli", "limit_milli"
        )
        for r in results
        if not r["within_spec"]
    ]
    return {
        "period": period,
        "results": len(results),
        "within_spec": sum(1 for r in results if r["within_spec"]),
        "pass_rate_bp": ratio_bp(sum(1 for r in results if r["within_spec"]), len(results))
        if results
        else 0,
        "by_test_type": [
            {
                "test_type": test_type,
                **totals,
                "pass_rate_bp": ratio_bp(totals["within_spec"], totals["results"]),
            }
            for test_type, totals in sorted(by_type.items())
        ],
        "failures": failures,
    }
