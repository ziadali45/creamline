"""HACCP monitoring reports: compliance, breaches, exercises, notices.

Read side of domain_haccp_monitoring. Each report scans the entities
it joins once and groups in memory; monitoring compliance is judged
against the limit band each record was taken under, never restated.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_haccp_monitoring import exercise_passed
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    latest_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
    sorted_by,
)
from creamline.units import date_of, ratio_bp


def monitoring_compliance(store: Store, period: str) -> dict[str, object]:
    """Monitoring records in a period by checkpoint, with breach share."""
    limits = records_by_code(store, "critical_limit")
    records = period_rows(
        store, "monitoring_record", "recorded_on", period, exclude_statuses=("void",)
    )
    checkpoints: dict[str, dict[str, int]] = {}
    breaches: list[dict[str, object]] = []
    for row in records:
        limit = limits.get(str(row["limit"]))
        checkpoint = str(limit["checkpoint"]) if limit else "unknown"
        cell = checkpoints.setdefault(checkpoint, {"records": 0, "breaches": 0})
        cell["records"] += 1
        if not row["within_limit"]:
            cell["breaches"] += 1
            breaches.append(
                {
                    **pick(row, "code", "limit", "recorded_on", "recorded_at", "measured_value"),
                    "checkpoint": checkpoint,
                    "parameter": limit["parameter"] if limit else "",
                    "band": (
                        f"{limit['minimum_value']}-{limit['maximum_value']} {limit['unit']}"
                        if limit
                        else ""
                    ),
                }
            )
    total = len(records)
    breach_count = sum(cell["breaches"] for cell in checkpoints.values())
    monitoring_compliance_figures: dict[str, object] = {
        "records": total,
        "breaches": breach_count,
        "compliance_bp": ratio_bp(total - breach_count, total) if total else 0,
        "by_checkpoint": {
            name: {
                **cell,
                "compliance_bp": ratio_bp(cell["records"] - cell["breaches"], cell["records"]),
            }
            for name, cell in sorted(checkpoints.items())
        },
        "breach_records": sorted_by(breaches, "recorded_on"),
        "active_limits": count_where(limits.values(), "status", "active"),
    }
    return period_report(period, **monitoring_compliance_figures)


def _incident_limit(
    row: Record, monitoring: dict[str, Record], limits: dict[str, Record]
) -> Record | None:
    breach = monitoring.get(str(row["monitoring"]))
    return limits.get(str(breach["limit"])) if breach else None


def _incident_row(row: Record, limit: Record | None, today: date) -> dict[str, object]:
    age = (today - (date_of(row["detected_on"]) or today)).days
    return {
        **pick(
            row,
            "code",
            "monitoring",
            "detected_on",
            "severity",
            "product_held_grams",
            "disposition",
            "status",
        ),
        "checkpoint": limit["checkpoint"] if limit else "",
        "age_days": age if row["status"] != "closed" else 0,
    }


def incident_register(store: Store, today: date) -> dict[str, object]:
    """Deviation incidents, open first by severity, with held product."""
    monitoring = records_by_code(store, "monitoring_record")
    limits = records_by_code(store, "critical_limit")
    incidents = store.all_records("deviation_incident")
    rows = [
        _incident_row(row, _incident_limit(row, monitoring, limits), today) for row in incidents
    ]
    severity_rank = {"critical": 0, "major": 1, "minor": 2}
    rows.sort(
        key=lambda row: (
            row["status"] == "closed",
            severity_rank.get(str(row["severity"]), 3),
            str(row["detected_on"]),
        )
    )
    open_rows = [row for row in rows if row["status"] != "closed"]
    incident_register_figures: dict[str, object] = {
        "incidents": rows,
        "open_count": len(open_rows),
        "critical_open": count_where(open_rows, "severity", "critical"),
        "held_grams": sum(int(str(row["product_held_grams"])) for row in open_rows),
        "oldest_open_age_days": max((int(str(row["age_days"])) for row in open_rows), default=0),
    }
    return as_of_report(today, **incident_register_figures)


def exercise_report(store: Store, period: str) -> dict[str, object]:
    """Recall exercises in a period: pass evidence and trace speed."""
    exercises = period_rows(
        store, "recall_exercise", "exercised_on", period, exclude_statuses=("cancelled",)
    )
    rows: list[dict[str, object]] = [
        {
            **pick(
                row,
                "code",
                "scenario",
                "exercised_on",
                "target_minutes",
                "traced_minutes",
                "lots_total",
                "lots_traced",
                "customers_total",
                "customers_reached",
                "status",
            ),
            "passed": exercise_passed(row),
            "lot_trace_bp": ratio_bp(int(row["lots_traced"] or 0), int(row["lots_total"] or 1)),
            "customer_reach_bp": ratio_bp(
                int(row["customers_reached"] or 0), int(row["customers_total"] or 1)
            )
            if int(row["customers_total"] or 0)
            else 10000,
        }
        for row in exercises
    ]
    finished = [row for row in rows if row["status"] in ("completed", "failed", "reviewed")]
    passed = [row for row in finished if row["passed"]]
    exercise_report_figures: dict[str, object] = {
        "exercises": sorted_by(rows, "exercised_on"),
        "finished": len(finished),
        "passed": len(passed),
        "pass_rate_bp": ratio_bp(len(passed), len(finished)) if finished else 0,
        "fastest_trace_minutes": min(
            (
                int(str(row["traced_minutes"]))
                for row in finished
                if int(str(row["traced_minutes"]))
            ),
            default=0,
        ),
        "unreviewed": sum(1 for row in finished if row["status"] != "reviewed"),
    }
    return period_report(period, **exercise_report_figures)


def notification_coverage(store: Store, recall_code: str) -> dict[str, object]:
    """Customer notification coverage for one recall case."""
    recall = store.get("recall_case", recall_code)
    rows = store.all_records("customer_notification", filters={"recall": recall_code})
    by_status = count_by(rows, "status")
    by_channel = count_by(rows, "channel")
    acknowledged = by_status.get("acknowledged", 0)
    return {
        "recall": recall["code"],
        "lot": recall["lot"],
        "recall_status": recall["status"],
        "notifications": sorted_by(
            [
                pick(row, "code", "customer", "notified_on", "channel", "acknowledged_on", "status")
                for row in rows
            ],
            "customer",
        ),
        "by_status": by_status,
        "by_channel": by_channel,
        "acknowledged": acknowledged,
        "acknowledgement_bp": ratio_bp(acknowledged, len(rows)) if rows else 0,
        "bounced_awaiting_resend": by_status.get("bounced", 0),
    }


def limit_register(store: Store, today: date) -> dict[str, object]:
    """Active critical limits with their latest monitoring verdict."""
    haccp_latest = {
        key: {
            "stamp": f"{row['recorded_on']} {row['recorded_at']}",
            **pick(row, "code", "measured_value"),
            "within_limit": bool(row["within_limit"]),
            "recorded_on": row["recorded_on"],
        }
        for key, row in latest_by(
            (row for row in store.all_records("monitoring_record") if row["status"] != "void"),
            "limit",
            "recorded_on",
            "recorded_at",
        ).items()
    }
    rows: list[dict[str, object]] = [
        {
            **pick(
                row,
                "code",
                "checkpoint",
                "parameter",
                "minimum_value",
                "maximum_value",
                "unit",
                "monitoring_interval_minutes",
            ),
            "latest": haccp_latest.get(str(row["code"])),
            "monitored": str(row["code"]) in haccp_latest,
        }
        for row in store.all_records("critical_limit", filters={"status": "active"})
    ]
    limit_register_figures: dict[str, object] = {
        "limits": sorted_by(rows, "checkpoint"),
        "active_limits": len(rows),
        "unmonitored": [row["code"] for row in rows if not row["monitored"]],
        "currently_breaching": [
            row["code"]
            for row in rows
            if isinstance(row["latest"], dict) and not row["latest"]["within_limit"]
        ],
    }
    return as_of_report(today, **limit_register_figures)
