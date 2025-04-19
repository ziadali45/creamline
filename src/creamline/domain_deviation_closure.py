"""Deviation closure analytics: how fast breaches close, what repeats.

Read side over deviation incidents detected in a period, deepening
the incident register with closure time, SLA pressure, repeat limits
and causes, corrective-action linkage, and monitoring coverage.
Definitions stated once: closure days are ``closed_on - detected_on``
(a closed incident without ``closed_on`` is named, never dated by
guesswork); the severity SLA is critical 7, major 30, minor 90 days,
and an open incident is overdue when its age at period end exceeds
its SLA, a closed one late when its closure days do. Open age
buckets are 0-7, 8-30, 31-90, and 91+ days at period end. Means
floor-divide and medians floor the middle pair (summaries).
Corrective actions carry no deviation source type, so linkage is by
``source_code`` naming the incident or its monitoring record, a basis
stated in the report. Each entity is scanned once, grouped in memory.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import SEVERITIES, Record
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    records_by_code,
    sum_by,
)
from creamline.units import date_of, period_bounds, ratio_bp

SLA_DAYS = {"critical": 7, "major": 30, "minor": 90}
_ACTION_OPEN = ("open", "in_progress", "reopened")
_AGE_BUCKETS = ((7, "0_7"), (30, "8_30"), (90, "31_90"))


def _bp(part: int, whole: int) -> int | None:
    """Basis points, or None when the denominator does not exist."""
    return ratio_bp(part, whole) if whole else None


def _age_bucket(age_days: int) -> str:
    for ceiling, label in _AGE_BUCKETS:
        if age_days <= ceiling:
            return label
    return "91_plus"


def _limit_rows(
    incidents: list[Record], limit_of: dict[str, Record | None]
) -> list[dict[str, object]]:
    """Incidents per critical limit, busiest first, share of period."""
    grouped = grouped_by(
        incidents,
        lambda row: str(limit["code"]) if (limit := limit_of.get(str(row["code"]))) else "unknown",
    )
    rows: list[dict[str, object]] = []
    for code, group in grouped.items():
        limit = limit_of.get(str(group[0]["code"]))
        rows.append(
            {
                "limit": code,
                "checkpoint": limit["checkpoint"] if limit else "unknown",
                "parameter": limit["parameter"] if limit else "",
                "incidents": len(group),
                "share_bp": _bp(len(group), len(incidents)),
                "closed": sum(1 for row in group if row["status"] == "closed"),
                "open": sum(1 for row in group if row["status"] != "closed"),
                "severities": count_by(group, "severity"),
            }
        )
    rows.sort(key=lambda row: (-int(str(row["incidents"])), str(row["limit"])))
    return rows


def _closure(
    incidents: list[Record], detected: dict[str, date]
) -> tuple[dict[str, object], dict[str, int]]:
    """Closure-day distributions overall and by severity, SLA verdicts."""
    days: dict[str, int] = {}
    undated: list[str] = []
    for row in incidents:
        if row["status"] != "closed":
            continue
        closed_on = date_of(row["closed_on"])
        if closed_on is None:
            undated.append(str(row["code"]))
        else:
            days[str(row["code"])] = (closed_on - detected[str(row["code"])]).days
    by_severity = {
        severity: distribution(
            days[str(row["code"])]
            for row in incidents
            if row["severity"] == severity and str(row["code"]) in days
        )
        for severity in SEVERITIES
    }
    late = sorted(
        (
            {
                "code": row["code"],
                "severity": row["severity"],
                "closure_days": days[str(row["code"])],
                "sla_days": SLA_DAYS[str(row["severity"])],
                "days_late": days[str(row["code"])] - SLA_DAYS[str(row["severity"])],
            }
            for row in incidents
            if str(row["code"]) in days and days[str(row["code"])] > SLA_DAYS[str(row["severity"])]
        ),
        key=lambda row: (-int(str(row["days_late"])), str(row["code"])),
    )
    report = {
        **distribution(days.values()),
        "by_severity": by_severity,
        "closed_late": late,
        "within_sla_bp": _bp(len(days) - len(late), len(days)),
        "closed_without_date": sorted(undated),
    }
    return report, days


def _open_pressure(
    incidents: list[Record], detected: dict[str, date], period_end: date
) -> dict[str, object]:
    """Open incidents at period end: age buckets, SLA overdue, held grams."""
    open_rows = [row for row in incidents if row["status"] != "closed"]
    ages = {str(row["code"]): (period_end - detected[str(row["code"])]).days for row in open_rows}
    buckets = {label: 0 for _, label in _AGE_BUCKETS} | {"91_plus": 0}
    for age in ages.values():
        buckets[_age_bucket(age)] += 1
    overdue = sorted(
        (
            {
                "code": row["code"],
                "severity": row["severity"],
                "status": row["status"],
                "age_days": ages[str(row["code"])],
                "sla_days": SLA_DAYS[str(row["severity"])],
                "days_overdue": ages[str(row["code"])] - SLA_DAYS[str(row["severity"])],
            }
            for row in open_rows
            if ages[str(row["code"])] > SLA_DAYS[str(row["severity"])]
        ),
        key=lambda row: (-int(str(row["days_overdue"])), str(row["code"])),
    )
    return {
        "count": len(open_rows),
        "age_buckets": buckets,
        "age_days": distribution(ages.values()),
        "overdue": overdue,
        "escalated": sum(1 for row in open_rows if row["status"] == "escalated"),
        "held_grams_by_severity": sum_by(open_rows, "severity", "product_held_grams"),
        "held_grams": sum(int(row["product_held_grams"] or 0) for row in open_rows),
    }


def _linkage(store: Store, incidents: list[Record], period_end: date) -> dict[str, object]:
    """Corrective actions linked by source_code, and their due pressure."""
    by_source = grouped_by(store.all_records("corrective_action"), "source_code")
    linked: dict[str, Record] = {}
    covered: list[str] = []
    for row in incidents:
        actions = by_source.get(str(row["code"]), []) + by_source.get(str(row["monitoring"]), [])
        if actions:
            covered.append(str(row["code"]))
        for action in actions:
            linked[str(action["code"])] = action

    def due_before_end(action: Record) -> bool:
        due = date_of(action["due_on"])
        return due is not None and due < period_end

    def named(actions: list[Record]) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = [
            {
                "code": action["code"],
                "source_code": action["source_code"],
                "owner": action["owner"],
                "severity": action["severity"],
                "status": action["status"],
                "due_on": action["due_on"],
                "days_past_due": (period_end - (date_of(action["due_on"]) or period_end)).days,
            }
            for action in actions
        ]
        return sorted(rows, key=lambda row: (str(row["due_on"]), str(row["code"])))

    actions = list(linked.values())
    return {
        "basis": "source_code names the incident or its monitoring record",
        "incidents_with_action": len(covered),
        "incidents_without_action": sorted(
            str(row["code"]) for row in incidents if str(row["code"]) not in covered
        ),
        "coverage_bp": _bp(len(covered), len(incidents)),
        "linked_actions": len(actions),
        "actions_by_status": count_by(actions, "status"),
        "actions_overdue": named(
            [a for a in actions if a["status"] in _ACTION_OPEN and due_before_end(a)]
        ),
        "verification_pending_past_due": named(
            [a for a in actions if a["status"] == "completed" and due_before_end(a)]
        ),
        "verified_actions": sum(1 for a in actions if a["status"] == "verified"),
    }


def _monitoring(store: Store, period: str, limits: dict[str, Record]) -> dict[str, object]:
    """Deviation rate per limit in period; active limits never monitored."""
    records = period_rows(
        store, "monitoring_record", "recorded_on", period, exclude_statuses=("void",)
    )
    grouped = grouped_by(records, "limit")
    rows = []
    for code, group in grouped.items():
        breaches = sum(1 for row in group if not row["within_limit"])
        limit = limits.get(code)
        rows.append(
            {
                "limit": code,
                "checkpoint": limit["checkpoint"] if limit else "unknown",
                "records": len(group),
                "breaches": breaches,
                "deviation_bp": _bp(breaches, len(group)),
            }
        )
    rows.sort(key=lambda row: (-int(str(row["deviation_bp"] or 0)), str(row["limit"])))
    breaches = sum(int(str(row["breaches"])) for row in rows)
    return {
        "records": len(records),
        "breaches": breaches,
        "deviation_bp": _bp(breaches, len(records)),
        "by_limit": rows,
        "unmonitored_active_limits": sorted(
            str(row["code"])
            for row in limits.values()
            if row["status"] == "active" and str(row["code"]) not in grouped
        ),
    }


def deviation_closure_report(store: Store, period: str) -> dict[str, object]:
    """Closure, repeat, linkage, and coverage analytics for one period.

    Incidents are those detected in the period; open pressure is
    judged at period end, so an incident detected in period and
    still open ages to that date even if it closed later.
    """
    _, period_end = period_bounds(period)
    incidents = period_rows(store, "deviation_incident", "detected_on", period)
    monitoring = records_by_code(store, "monitoring_record")
    limits = records_by_code(store, "critical_limit")
    limit_of: dict[str, Record | None] = {}
    detected: dict[str, date] = {}
    for row in incidents:
        breach = monitoring.get(str(row["monitoring"]))
        limit_of[str(row["code"])] = limits.get(str(breach["limit"])) if breach else None
        detected[str(row["code"])] = date_of(row["detected_on"]) or period_end
    by_limit = _limit_rows(incidents, limit_of)
    repeats = [row for row in by_limit if int(str(row["incidents"])) >= 2]
    causes = count_by(
        (row for row in incidents if str(row["root_cause"] or "").strip()), "root_cause"
    )
    closure, _days = _closure(incidents, detected)
    severity_counts = count_by(incidents, "severity")
    return period_report(
        period,
        period_end=period_end.isoformat(),
        sla_days=dict(SLA_DAYS),
        incidents=len(incidents),
        by_severity={severity: severity_counts.get(severity, 0) for severity in SEVERITIES},
        by_status=count_by(incidents, "status"),
        by_limit=by_limit,
        repeat_limits=repeats,
        repeat_share_bp=_bp(sum(int(str(row["incidents"])) for row in repeats), len(incidents)),
        closure_days=closure,
        open=_open_pressure(incidents, detected, period_end),
        root_causes={
            "repeats": [
                {"root_cause": cause, "incidents": count}
                for cause, count in sorted(causes.items(), key=lambda item: (-item[1], item[0]))
                if count >= 2
            ],
            "missing_open": sum(
                1
                for row in incidents
                if row["status"] != "closed" and not str(row["root_cause"] or "").strip()
            ),
            "missing_closed": sum(
                1
                for row in incidents
                if row["status"] == "closed" and not str(row["root_cause"] or "").strip()
            ),
        },
        corrective_linkage=_linkage(store, incidents, period_end),
        monitoring=_monitoring(store, period, limits),
    )
