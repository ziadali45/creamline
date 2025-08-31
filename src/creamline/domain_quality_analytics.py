"""Quality outcomes: complaint turnaround, custody, panels, medals.

Each section cohorts on its own start date in the period --
complaints received, samples taken, trials sealed, proofs made,
panels held, entries entered -- and reads status as it stands, so
a cohort figure can still move after the period closes. Complaint
turnaround is resolved_on minus received_on in whole days; shelf
life has no concluded date, so pass rates are over the started
cohort's concluded trials, never a period completion rate. Gaps:
complaints store no root cause or reopen, retained samples no
disposal date, label proofs no approver, competition entries no
judging date or score -- each is None rather than inferred.
Sensory panellists are name text; the same name is one panellist.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_quality import ATTRIBUTES
from creamline.domain_quality_lab import bench_cells, repeat_rows
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
)
from creamline.units import date_of, period_bounds

_BASIS = {
    "cohort": "start-dated in period per section; status read as it stands now",
    "complaint_days": "resolved_on-received_on days; unresolved/draft registers as of period end",
    "shelf_life": "started cohort; pass bp over concluded only, no concluded date stored",
    "sensory_expected": "held panels' panellists x five attributes vs recorded scores",
    "gaps_none": "root cause/reopen, disposal date, label approver, judging date/score",
}


def _num(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _days(row: Record, start: str, end: date) -> int:
    began = date_of(row[start]) or end
    return (end - began).days


def _complaints(store: Store, rows: list[Record], end: date) -> dict[str, object]:
    resolved = [r for r in rows if r["status"] == "resolved" and r["resolved_on"]]
    spans = [_days(r, "received_on", date_of(r["resolved_on"]) or end) for r in resolved]
    unresolved = [
        r
        for r in store.all_records("customer_complaint")
        if r["status"] in ("open", "investigating") and str(r["received_on"]) <= end.isoformat()
    ]
    by_severity: dict[str, dict[str, object]] = {}
    for name, group in sorted(grouped_by(rows, "severity").items()):
        done = [r for r in group if r["status"] == "resolved" and r["resolved_on"]]
        days = [_days(r, "received_on", date_of(r["resolved_on"]) or end) for r in done]
        by_severity[name] = {
            "complaints": len(group),
            "resolved": len(done),
            "mean_resolution_days": sum(days) // len(days) if days else None,
            "unresolved": sum(1 for r in group if r["status"] in ("open", "investigating")),
        }
    lot_rows = [r for r in rows if r["lot_reference"]]
    return {
        "complaints": len(rows),
        "by_status": dict(sorted(count_by(rows, "status").items())),
        "by_category": dict(sorted(count_by(rows, "category").items())),
        "by_severity": by_severity,
        "critical_bp": ratio_bp_or_none(
            sum(1 for r in rows if r["severity"] == "critical"), len(rows)
        ),
        "lot_named_bp": ratio_bp_or_none(len(lot_rows), len(rows)),
        "rejected_bp": ratio_bp_or_none(
            sum(1 for r in rows if r["status"] == "rejected"), len(rows)
        ),
        "resolution_days": distribution(spans),
        "resolved_within_days": {
            str(limit): {
                "count": sum(1 for span in spans if span <= limit),
                "bp_of_resolved": ratio_bp_or_none(
                    sum(1 for span in spans if span <= limit), len(spans)
                ),
            }
            for limit in (7, 14, 30)
        },
        "unresolved_register_age_days": distribution(
            _days(r, "received_on", end) for r in unresolved
        ),
        "unresolved_register_over_30d_codes": sorted(
            str(r["code"]) for r in unresolved if _days(r, "received_on", end) > 30
        ),
        "repeat_products": repeat_rows(rows, "product_name", lambda r: r["severity"] == "critical"),
        "repeat_lots": repeat_rows(
            lot_rows, "lot_reference", lambda r: r["severity"] == "critical"
        ),
        "root_cause": None,
    }


def _retained(store: Store, rows: list[Record], period: str, end: date) -> dict[str, object]:
    held = [r for r in rows if r["status"] in ("stored", "tested")]
    overdue = [r for r in held if str(r["retain_until"]) < end.isoformat()]
    lots = period_rows(store, "finished_lot", "packed_on", period)
    sampled_lots = {str(r["finished_lot"]) for r in store.all_records("retained_sample")}
    covered = [r for r in lots if str(r["code"]) in sampled_lots]
    return {
        "samples": len(rows),
        "grams": sum(_num(r, "quantity_grams") for r in rows),
        "by_status": dict(sorted(count_by(rows, "status").items())),
        "retention_days": distribution(
            _days(r, "sampled_on", date_of(r["retain_until"]) or end) for r in rows
        ),
        "tested_bp": ratio_bp_or_none(sum(1 for r in rows if r["status"] == "tested"), len(rows)),
        "overdue_at_period_end_codes": sorted(str(r["code"]) for r in overdue),
        "overdue_grams": sum(_num(r, "quantity_grams") for r in overdue),
        "expiring_within_30d_after_end_codes": sorted(
            str(r["code"])
            for r in held
            if end.isoformat() <= str(r["retain_until"]) <= (end + timedelta(days=30)).isoformat()
        ),
        "lots_packed_in_period": len(lots),
        "lots_with_retained_sample": len(covered),
        "lot_coverage_bp": ratio_bp_or_none(len(covered), len(lots)),
        "lots_without_retained_sample_codes": sorted(
            str(r["code"]) for r in lots if str(r["code"]) not in sampled_lots
        ),
        "disposal_lag_days": None,
    }


def _shelf_life(rows: list[Record], end: date) -> dict[str, object]:
    passed = [r for r in rows if r["status"] == "passed"]
    failed = [r for r in rows if r["status"] == "failed"]
    running = [r for r in rows if r["status"] == "running"]
    overdue = [
        r
        for r in running
        if (date_of(r["started_on"]) or end) + timedelta(days=_num(r, "target_days")) < end
    ]
    proven: dict[str, int] = {}
    for row in passed:
        name = str(row["product_name"])
        proven[name] = max(proven.get(name, 0), _num(row, "target_days"))
    return {
        "trials": len(rows),
        "by_status": dict(sorted(count_by(rows, "status").items())),
        "pass_bp_of_concluded": ratio_bp_or_none(len(passed), len(passed) + len(failed)),
        "target_days": distribution(_num(r, "target_days") for r in rows),
        "packs_tested": sum(_num(r, "packs_tested") for r in rows),
        "packs_in_failed_trials": sum(_num(r, "packs_tested") for r in failed),
        "storage_mdeg": distribution(_num(r, "storage_mdeg") for r in rows if r["storage_mdeg"]),
        "storage_unstated": sum(1 for r in rows if not r["storage_mdeg"]),
        "running_overdue_to_conclude_codes": sorted(str(r["code"]) for r in overdue),
        "max_overdue_days": max(
            (
                (end - (date_of(r["started_on"]) or end)).days - _num(r, "target_days")
                for r in overdue
            ),
            default=None,
        ),
        "longest_proven_days_by_product": dict(sorted(proven.items())),
        "concluded_on": None,
    }


def _label_proofs(store: Store, rows: list[Record], end: date) -> dict[str, object]:
    decided = [r for r in rows if r["status"] in ("approved", "rejected")]
    drafts = [
        r
        for r in store.all_records("label_proof")
        if r["status"] == "draft" and str(r["proofed_on"]) <= end.isoformat()
    ]
    latest_version: dict[str, int] = {}
    for row in rows:
        name = str(row["product_name"])
        latest_version[name] = max(latest_version.get(name, 0), _num(row, "label_version"))
    return {
        "proofs": len(rows),
        "by_status": dict(sorted(count_by(rows, "status").items())),
        "approval_bp_of_decided": ratio_bp_or_none(
            sum(1 for r in decided if r["status"] == "approved"), len(decided)
        ),
        "draft_register_age_days": distribution(_days(r, "proofed_on", end) for r in drafts),
        "draft_register_over_30d_codes": sorted(
            str(r["code"]) for r in drafts if _days(r, "proofed_on", end) > 30
        ),
        "missing_allergen_panel": sum(1 for r in rows if not _num(r, "allergens_declared")),
        "missing_nutrition_panel": sum(1 for r in rows if not _num(r, "nutrition_declared")),
        "by_proofer": bench_cells(
            rows, lambda r: str(r["proofed_by"]), lambda r: r["status"] == "rejected"
        ),
        "repeat_products": repeat_rows(rows, "product_name", lambda r: r["status"] == "rejected"),
        "highest_version_by_product": dict(sorted(latest_version.items())),
        "approver": None,
    }


def _sensory(store: Store, panels: list[Record]) -> dict[str, object]:
    held = [r for r in panels if r["status"] == "held"]
    held_codes = {str(r["code"]) for r in held}
    scores = [
        r
        for r in store.all_records("sensory_score")
        if r["status"] == "recorded" and str(r["panel"]) in held_codes
    ]
    expected = sum(_num(r, "panellists") for r in held) * len(ATTRIBUTES)
    by_attribute: dict[str, dict[str, object]] = {}
    for name in ATTRIBUTES:
        values = [_num(r, "score") for r in scores if r["attribute"] == name]
        by_attribute[name] = {
            "scores": len(values),
            "mean_tenths": sum(values) * 10 // len(values) if values else None,
            "spread": distribution(values),
            "low_scores_at_most_40": sum(1 for value in values if value <= 40),
        }
    overall_tenths = sum(_num(r, "score") for r in scores) * 10 // len(scores) if scores else None
    panellists: dict[str, dict[str, object]] = {}
    for name, group in sorted(grouped_by(scores, "panellist").items()):
        mean_tenths = sum(_num(r, "score") for r in group) * 10 // len(group)
        panellists[name] = {
            "scores": len(group),
            "mean_tenths": mean_tenths,
            "deviation_from_overall_tenths": (
                mean_tenths - overall_tenths if overall_tenths is not None else None
            ),
            "panels": len({str(r["panel"]) for r in group}),
        }
    per_panel = count_by(scores, "panel")
    return {
        "panels": len(panels),
        "by_status": dict(sorted(count_by(panels, "status").items())),
        "cancelled_bp": ratio_bp_or_none(
            sum(1 for r in panels if r["status"] == "cancelled"), len(panels)
        ),
        "held_panels": len(held),
        "scores_recorded": len(scores),
        "scores_expected": expected,
        "completeness_bp": ratio_bp_or_none(len(scores), expected),
        "held_panels_without_scores_codes": sorted(held_codes - set(per_panel)),
        "scores_per_held_panel": distribution(per_panel.get(code, 0) for code in held_codes),
        "overall_mean_tenths": overall_tenths,
        "low_score_bp": ratio_bp_or_none(
            sum(1 for r in scores if _num(r, "score") <= 40), len(scores)
        ),
        "by_attribute": by_attribute,
        "by_panellist": panellists,
        "products": dict(sorted(count_by(held, "product_name").items())),
    }


def _competition(rows: list[Record]) -> dict[str, object]:
    judged = [r for r in rows if r["status"] == "judged"]
    medals = count_by(judged, "medal")
    by_category: dict[str, dict[str, object]] = {}
    for name, group in sorted(grouped_by(rows, "category").items()):
        done = [r for r in group if r["status"] == "judged"]
        won = sum(1 for r in done if r["medal"] not in (None, "none"))
        by_category[name] = {
            "entries": len(group),
            "judged": len(done),
            "medals": won,
            "medal_bp_of_judged": ratio_bp_or_none(won, len(done)),
        }
    return {
        "entries": len(rows),
        "by_status": dict(sorted(count_by(rows, "status").items())),
        "withdrawn_bp": ratio_bp_or_none(
            sum(1 for r in rows if r["status"] == "withdrawn"), len(rows)
        ),
        "judged": len(judged),
        "medals": {tier: medals.get(tier, 0) for tier in ("gold", "silver", "bronze", "none")},
        "medal_bp_of_judged": ratio_bp_or_none(
            sum(1 for r in judged if r["medal"] not in (None, "none")), len(judged)
        ),
        "gold_bp_of_judged": ratio_bp_or_none(medals.get("gold", 0), len(judged)),
        "by_category": by_category,
        "competitions": dict(sorted(count_by(rows, "competition").items())),
        "repeat_wheels": repeat_rows(rows, "wheel", lambda r: r["status"] == "withdrawn"),
        "judging_date": None,
    }


def quality_outcomes_report(store: Store, period: str) -> dict[str, object]:
    """Complaint, custody, proof, panel and medal outcomes by cohort."""
    _, end = period_bounds(period)
    return period_report(
        period,
        basis=_BASIS,
        complaints=_complaints(
            store, period_rows(store, "customer_complaint", "received_on", period), end
        ),
        retained=_retained(
            store, period_rows(store, "retained_sample", "sampled_on", period), period, end
        ),
        shelf_life=_shelf_life(period_rows(store, "shelf_life_test", "started_on", period), end),
        label_proofs=_label_proofs(
            store, period_rows(store, "label_proof", "proofed_on", period), end
        ),
        sensory=_sensory(store, period_rows(store, "sensory_panel", "held_on", period)),
        competition=_competition(period_rows(store, "competition_entry", "entered_on", period)),
    )
