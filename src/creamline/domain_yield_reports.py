"""Yield-depth reports: investigations, curd loss, whey, deviations.

Read side of domain_yield_depth; one scan per joined entity,
grouped in memory, no per-row queries.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_vats import expected_cheese_grams
from creamline.domain_yield_depth import INVESTIGATION_THRESHOLD_BP
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
    ranked_by,
    records_by_code,
    sorted_by,
)
from creamline.units import date_of, period_bounds, ratio_bp


def _investigation_row(
    row: Record, yield_batches: dict[str, Record], today: date
) -> dict[str, object]:
    batch = yield_batches.get(str(row["batch"]))
    return {
        **pick(row, "code", "batch", "opened_on", "variance_bp", "cause", "owner", "status"),
        "cheese_style": batch["cheese_style"] if batch else "",
        "age_days": (today - (date_of(row["opened_on"]) or today)).days,
        "over_threshold": abs(int(row["variance_bp"] or 0)) >= INVESTIGATION_THRESHOLD_BP,
    }


def open_investigations(store: Store, today: date) -> dict[str, object]:
    """Unclosed yield investigations, worst variance first, with age."""
    yield_batches = records_by_code(store, "vat_batch")
    open_cases = [
        row
        for row in store.all_records("yield_investigation")
        if row["status"] in ("open", "investigating", "escalated")
    ]
    yield_rows = [_investigation_row(row, yield_batches, today) for row in open_cases]
    yield_rows.sort(key=lambda row: -abs(int(str(row["variance_bp"]))))
    open_investigations_figures: dict[str, object] = {
        "investigations": yield_rows,
        "open_count": len(yield_rows),
        "escalated_count": count_where(yield_rows, "status", "escalated"),
        "oldest_age_days": max((int(str(row["age_days"])) for row in yield_rows), default=0),
    }
    return as_of_report(today, **open_investigations_figures)


def curd_loss_by_stage(store: Store, period: str) -> dict[str, object]:
    """Net curd loss by make stage for batches started in a period."""
    yield_batches = {
        str(row["code"]): row for row in period_rows(store, "vat_batch", "started_on", period)
    }
    grouped = grouped_by(
        store.all_records("curd_loss_record"),
        "stage",
        where=lambda row: row["status"] != "void" and str(row["batch"]) in yield_batches,
    )
    stages = {
        stage: {
            "records": len(yield_rows),
            "lost_grams": sum(int(row["lost_grams"] or 0) for row in yield_rows),
            "recovered_grams": sum(int(row["recovered_grams"] or 0) for row in yield_rows),
        }
        for stage, yield_rows in grouped.items()
    }
    expected = sum(expected_cheese_grams(row) for row in yield_batches.values())
    net = sum(cell["lost_grams"] - cell["recovered_grams"] for cell in stages.values())
    curd_loss_by_stage_figures: dict[str, object] = {
        "batches": len(yield_batches),
        "by_stage": {
            stage: {**cell, "net_grams": cell["lost_grams"] - cell["recovered_grams"]}
            for stage, cell in sorted(stages.items())
        },
        "net_loss_grams": net,
        "expected_cheese_grams": expected,
        "net_loss_share_bp": ratio_bp(net, expected) if expected else 0,
    }
    return period_report(period, **curd_loss_by_stage_figures)


def whey_recovery(store: Store, period: str) -> dict[str, object]:
    """Whey disposition and residual fat for batches started in a period."""
    yield_batches = {
        str(row["code"]): row for row in period_rows(store, "vat_batch", "started_on", period)
    }
    samples = [
        row
        for row in store.all_records("whey_quality_sample")
        if str(row["batch"]) in yield_batches and row["status"] != "disposed"
    ]
    by_disposition = count_by(samples, "disposition")
    whey_ml = sum(int(row["whey_ml"] or 0) for row in yield_batches.values())
    fat_weighted = sum(
        int(yield_batches[str(row["batch"])]["whey_ml"] or 0) * int(row["fat_bp"] or 0)
        for row in samples
    )
    sampled_whey = sum(int(yield_batches[str(row["batch"])]["whey_ml"] or 0) for row in samples)
    whey_recovery_figures: dict[str, object] = {
        "batches": len(yield_batches),
        "samples": len(samples),
        "by_disposition": by_disposition,
        "held": count_where(samples, "status", "held"),
        "whey_ml": whey_ml,
        "weighted_whey_fat_bp": fat_weighted // sampled_whey if sampled_whey else 0,
        "fat_left_in_whey_grams": fat_weighted * whey_ml // (sampled_whey * 10000)
        if sampled_whey
        else 0,
    }
    return period_report(period, **whey_recovery_figures)


def _deviation_row(row: Record, sheets: dict[str, Record]) -> dict[str, object]:
    return {
        **pick(
            row,
            "code",
            "sheet",
            "step_name",
            "planned_value",
            "actual_value",
            "unit",
            "severity",
            "status",
        ),
        "batch": sheets[str(row["sheet"])]["batch"],
        "delta": int(row["actual_value"] or 0) - int(row["planned_value"] or 0),
    }


def deviation_register(store: Store, period: str) -> dict[str, object]:
    """Make deviations for batches started in a period, by step/severity."""
    yield_batches = {
        str(row["code"]): row for row in period_rows(store, "vat_batch", "started_on", period)
    }
    sheets = {
        str(row["code"]): row
        for row in store.all_records("make_sheet")
        if str(row["batch"]) in yield_batches
    }
    deviations = [r for r in store.all_records("make_deviation") if str(r["sheet"]) in sheets]
    yield_rows = [_deviation_row(row, sheets) for row in deviations]
    deviation_register_figures: dict[str, object] = {
        "deviations": sorted_by(yield_rows, "step_name"),
        "by_severity": count_by(yield_rows, "severity"),
        "by_step": count_by(yield_rows, "step_name"),
        "unverified": sum(1 for row in yield_rows if row["status"] != "verified"),
    }
    return period_report(period, **deviation_register_figures)


def turnaround_report(store: Store, period: str) -> dict[str, object]:
    """Vat turnaround downtime by vat for turnarounds drained in a period."""
    period_bounds(period)
    yield_rows = [
        row
        for row in store.all_records("vat_turnaround")
        if row["status"] != "void" and str(row["drained_on"]).startswith(period)
    ]
    by_vat: dict[str, dict[str, int]] = {}
    for row in yield_rows:
        cell = by_vat.setdefault(str(row["vat"]), {"turnarounds": 0, "downtime_minutes": 0})
        cell["turnarounds"] += 1
        cell["downtime_minutes"] += int(row["downtime_minutes"] or 0)
    ranked: list[dict[str, object]] = [
        {
            "vat": vat,
            **cell,
            "average_downtime_minutes": cell["downtime_minutes"] // cell["turnarounds"],
        }
        for vat, cell in by_vat.items()
    ]
    total_downtime = sum(int(row["downtime_minutes"] or 0) for row in yield_rows)
    turnaround_report_figures: dict[str, object] = {
        "turnarounds": len(yield_rows),
        "by_vat": ranked_by(ranked, "downtime_minutes"),
        "total_downtime_minutes": total_downtime,
        "average_downtime_minutes": total_downtime // len(yield_rows) if yield_rows else 0,
        "unreviewed": count_where(yield_rows, "status", "logged"),
    }
    return period_report(period, **turnaround_report_figures)
