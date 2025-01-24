"""HACCP monitoring reports: compliance, breaches, exercises, notices.

Read side of domain_haccp_monitoring. Each report scans the entities
it joins once and groups in memory; monitoring compliance is judged
against the limit band each record was taken under, never restated.
"""

from __future__ import annotations

from datetime import date

from creamline.domain_haccp_monitoring import exercise_passed
from creamline.store_api import Store
from creamline.summaries import as_of_report, period_report, pick, sorted_by
from creamline.units import date_of, period_bounds, ratio_bp


def monitoring_compliance(store: Store, period: str) -> dict[str, object]:
    """Monitoring records in a period by checkpoint, with breach share."""
    period_bounds(period)
    limits = {str(row["code"]): row for row in store.all_records("critical_limit")}
    records = [
        row
        for row in store.all_records("monitoring_record")
        if row["status"] != "void" and str(row["recorded_on"]).startswith(period)
    ]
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
    return period_report(
        period,
        records=total,
        breaches=breach_count,
        compliance_bp=ratio_bp(total - breach_count, total) if total else 0,
        by_checkpoint={
            name: {
                **cell,
                "compliance_bp": ratio_bp(cell["records"] - cell["breaches"], cell["records"]),
            }
            for name, cell in sorted(checkpoints.items())
        },
        breach_records=sorted_by(breaches, "recorded_on"),
        active_limits=sum(1 for row in limits.values() if row["status"] == "active"),
    )


def incident_register(store: Store, today: date) -> dict[str, object]:
    """Deviation incidents, open first by severity, with held product."""
    monitoring = {str(row["code"]): row for row in store.all_records("monitoring_record")}
    limits = {str(row["code"]): row for row in store.all_records("critical_limit")}
    rows: list[dict[str, object]] = []
    for row in store.all_records("deviation_incident"):
        breach = monitoring.get(str(row["monitoring"]))
        limit = limits.get(str(breach["limit"])) if breach else None
        rows.append(
            {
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
                "age_days": (today - (date_of(row["detected_on"]) or today)).days
                if row["status"] != "closed"
                else 0,
            }
        )
    severity_rank = {"critical": 0, "major": 1, "minor": 2}
    rows.sort(
        key=lambda row: (
            row["status"] == "closed",
            severity_rank.get(str(row["severity"]), 3),
            str(row["detected_on"]),
        )
    )
    open_rows = [row for row in rows if row["status"] != "closed"]
    return as_of_report(
        today,
        incidents=rows,
        open_count=len(open_rows),
        critical_open=sum(1 for row in open_rows if row["severity"] == "critical"),
        held_grams=sum(int(str(row["product_held_grams"])) for row in open_rows),
        oldest_open_age_days=max((int(str(row["age_days"])) for row in open_rows), default=0),
    )


def exercise_report(store: Store, period: str) -> dict[str, object]:
    """Recall exercises in a period: pass evidence and trace speed."""
    period_bounds(period)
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
        for row in store.all_records("recall_exercise")
        if row["status"] != "cancelled" and str(row["exercised_on"]).startswith(period)
    ]
    finished = [row for row in rows if row["status"] in ("completed", "failed", "reviewed")]
    passed = [row for row in finished if row["passed"]]
    return period_report(
        period,
        exercises=sorted_by(rows, "exercised_on"),
        finished=len(finished),
        passed=len(passed),
        pass_rate_bp=ratio_bp(len(passed), len(finished)) if finished else 0,
        fastest_trace_minutes=min(
            (
                int(str(row["traced_minutes"]))
                for row in finished
                if int(str(row["traced_minutes"]))
            ),
            default=0,
        ),
        unreviewed=sum(1 for row in finished if row["status"] != "reviewed"),
    )


def notification_coverage(store: Store, recall_code: str) -> dict[str, object]:
    """Customer notification coverage for one recall case."""
    recall = store.get("recall_case", recall_code)
    rows = store.all_records("customer_notification", filters={"recall": recall_code})
    by_status: dict[str, int] = {}
    by_channel: dict[str, int] = {}
    for row in rows:
        by_status[str(row["status"])] = by_status.get(str(row["status"]), 0) + 1
        by_channel[str(row["channel"])] = by_channel.get(str(row["channel"]), 0) + 1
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
    latest: dict[str, dict[str, object]] = {}
    for row in store.all_records("monitoring_record"):
        if row["status"] == "void":
            continue
        key = str(row["limit"])
        stamp = f"{row['recorded_on']} {row['recorded_at']}"
        if key not in latest or stamp > str(latest[key]["stamp"]):
            latest[key] = {
                "stamp": stamp,
                "code": row["code"],
                "measured_value": row["measured_value"],
                "within_limit": bool(row["within_limit"]),
                "recorded_on": row["recorded_on"],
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
            "latest": latest.get(str(row["code"])),
            "monitored": str(row["code"]) in latest,
        }
        for row in store.all_records("critical_limit", filters={"status": "active"})
    ]
    return as_of_report(
        today,
        limits=sorted_by(rows, "checkpoint"),
        active_limits=len(rows),
        unmonitored=[row["code"] for row in rows if not row["monitored"]],
        currently_breaching=[
            row["code"]
            for row in rows
            if isinstance(row["latest"], dict) and not row["latest"]["within_limit"]
        ],
    )
