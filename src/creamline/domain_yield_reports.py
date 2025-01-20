"""Yield-depth reports: investigations, curd loss, whey, deviations.

Read side of domain_yield_depth; one scan per joined entity,
grouped in memory, no per-row queries.
"""

from __future__ import annotations

from datetime import date

from creamline.domain_vats import expected_cheese_grams
from creamline.domain_yield_depth import INVESTIGATION_THRESHOLD_BP
from creamline.store_api import Store
from creamline.summaries import pick, ranked_by, sorted_by
from creamline.units import date_of, period_bounds, ratio_bp


def open_investigations(store: Store, today: date) -> dict[str, object]:
    """Unclosed yield investigations, worst variance first, with age."""
    batches = {str(row["code"]): row for row in store.all_records("vat_batch")}
    rows: list[dict[str, object]] = [
        {
            **pick(row, "code", "batch", "opened_on", "variance_bp", "cause", "owner", "status"),
            "cheese_style": batches[str(row["batch"])]["cheese_style"]
            if str(row["batch"]) in batches
            else "",
            "age_days": (today - (date_of(row["opened_on"]) or today)).days,
            "over_threshold": abs(int(row["variance_bp"] or 0)) >= INVESTIGATION_THRESHOLD_BP,
        }
        for row in store.all_records("yield_investigation")
        if row["status"] in ("open", "investigating", "escalated")
    ]
    rows.sort(key=lambda row: -abs(int(str(row["variance_bp"]))))
    return {
        "as_of": today.isoformat(),
        "investigations": rows,
        "open_count": len(rows),
        "escalated_count": sum(1 for row in rows if row["status"] == "escalated"),
        "oldest_age_days": max((int(str(row["age_days"])) for row in rows), default=0),
    }


def curd_loss_by_stage(store: Store, period: str) -> dict[str, object]:
    """Net curd loss by make stage for batches started in a period."""
    period_bounds(period)
    batches = {
        str(row["code"]): row
        for row in store.all_records("vat_batch")
        if str(row["started_on"]).startswith(period)
    }
    stages: dict[str, dict[str, int]] = {}
    for row in store.all_records("curd_loss_record"):
        if row["status"] == "void" or str(row["batch"]) not in batches:
            continue
        cell = stages.setdefault(
            str(row["stage"]), {"records": 0, "lost_grams": 0, "recovered_grams": 0}
        )
        cell["records"] += 1
        cell["lost_grams"] += int(row["lost_grams"] or 0)
        cell["recovered_grams"] += int(row["recovered_grams"] or 0)
    expected = sum(expected_cheese_grams(row) for row in batches.values())
    net = sum(cell["lost_grams"] - cell["recovered_grams"] for cell in stages.values())
    return {
        "period": period,
        "batches": len(batches),
        "by_stage": {
            stage: {**cell, "net_grams": cell["lost_grams"] - cell["recovered_grams"]}
            for stage, cell in sorted(stages.items())
        },
        "net_loss_grams": net,
        "expected_cheese_grams": expected,
        "net_loss_share_bp": ratio_bp(net, expected) if expected else 0,
    }


def whey_recovery(store: Store, period: str) -> dict[str, object]:
    """Whey disposition and residual fat for batches started in a period."""
    period_bounds(period)
    batches = {
        str(row["code"]): row
        for row in store.all_records("vat_batch")
        if str(row["started_on"]).startswith(period)
    }
    samples = [
        row
        for row in store.all_records("whey_quality_sample")
        if str(row["batch"]) in batches and row["status"] != "disposed"
    ]
    by_disposition: dict[str, int] = {}
    for row in samples:
        by_disposition[str(row["disposition"])] = by_disposition.get(str(row["disposition"]), 0) + 1
    whey_ml = sum(int(row["whey_ml"] or 0) for row in batches.values())
    fat_weighted = sum(
        int(batches[str(row["batch"])]["whey_ml"] or 0) * int(row["fat_bp"] or 0) for row in samples
    )
    sampled_whey = sum(int(batches[str(row["batch"])]["whey_ml"] or 0) for row in samples)
    return {
        "period": period,
        "batches": len(batches),
        "samples": len(samples),
        "by_disposition": by_disposition,
        "held": sum(1 for row in samples if row["status"] == "held"),
        "whey_ml": whey_ml,
        "weighted_whey_fat_bp": fat_weighted // sampled_whey if sampled_whey else 0,
        "fat_left_in_whey_grams": fat_weighted * whey_ml // (sampled_whey * 10000)
        if sampled_whey
        else 0,
    }


def deviation_register(store: Store, period: str) -> dict[str, object]:
    """Make deviations for batches started in a period, by step/severity."""
    period_bounds(period)
    batches = {
        str(row["code"]): row
        for row in store.all_records("vat_batch")
        if str(row["started_on"]).startswith(period)
    }
    sheets = {
        str(row["code"]): row
        for row in store.all_records("make_sheet")
        if str(row["batch"]) in batches
    }
    rows: list[dict[str, object]] = [
        {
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
        for row in store.all_records("make_deviation")
        if str(row["sheet"]) in sheets
    ]
    by_severity: dict[str, int] = {}
    by_step: dict[str, int] = {}
    for row in rows:
        by_severity[str(row["severity"])] = by_severity.get(str(row["severity"]), 0) + 1
        by_step[str(row["step_name"])] = by_step.get(str(row["step_name"]), 0) + 1
    return {
        "period": period,
        "deviations": sorted_by(rows, "step_name"),
        "by_severity": by_severity,
        "by_step": by_step,
        "unverified": sum(1 for row in rows if row["status"] != "verified"),
    }


def turnaround_report(store: Store, period: str) -> dict[str, object]:
    """Vat turnaround downtime by vat for turnarounds drained in a period."""
    period_bounds(period)
    rows = [
        row
        for row in store.all_records("vat_turnaround")
        if row["status"] != "void" and str(row["drained_on"]).startswith(period)
    ]
    by_vat: dict[str, dict[str, int]] = {}
    for row in rows:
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
    total_downtime = sum(int(row["downtime_minutes"] or 0) for row in rows)
    return {
        "period": period,
        "turnarounds": len(rows),
        "by_vat": ranked_by(ranked, "downtime_minutes"),
        "total_downtime_minutes": total_downtime,
        "average_downtime_minutes": total_downtime // len(rows) if rows else 0,
        "unreviewed": sum(1 for row in rows if row["status"] == "logged"),
    }
