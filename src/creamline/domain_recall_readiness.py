"""Recall readiness: notification coverage against traced scope, practice.

Read side over recall cases still open (not closed), deepening the
per-case notification coverage report with the traced downstream
scope it should cover and a transparent readiness score. Scope is
the customers named by non-void ``shipped_to`` trace links from the
case's lot; recall cases declare no shipped or recovered unit
counts, so recovery is reported as lot units at risk, never as an
invented recovered share. Coverage counts distinct in-scope
customers notified (any status) and acknowledged; notified
customers outside traced scope are named as a data-quality signal.
Readiness score per case, in basis points, is
``max(0, coverage_bp - 50 * days_open)`` — half a percent of score
per day open, floored at zero; a case with no traced scope scores
from a zero base and is named under ``cases_without_scope``.
Practice is drills and exercises dated within the last 365 days
inclusive of today; durations are the declared minutes (neither
entity states a completion date), scope accuracy is traced over
declared totals. Each entity is scanned once and grouped in memory.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_haccp_monitoring import exercise_passed
from creamline.domain_safety_actions import drill_passed
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    records_by_code,
    share_of,
)
from creamline.units import date_of

AGE_PENALTY_BP_PER_DAY = 50
PRACTICE_WINDOW_DAYS = 365
_EXERCISE_FINISHED = ("completed", "failed", "reviewed")


def _scope_by_lot(store: Store) -> dict[str, set[str]]:
    """Customers each lot shipped to, from non-void trace links."""
    scope: dict[str, set[str]] = {}
    for link in store.all_records("trace_link"):
        if link["status"] == "void" or link["relation"] != "shipped_to":
            continue
        if link["to_type"] == "customer":
            scope.setdefault(str(link["from_code"]), set()).add(str(link["to_code"]))
    return scope


def _case_row(
    case: Record,
    scope: set[str],
    notices: list[Record],
    lots: dict[str, Record],
    today: date,
) -> dict[str, object]:
    notified = {str(row["customer"]) for row in notices}
    acknowledged = {str(row["customer"]) for row in notices if row["status"] == "acknowledged"}
    opened = date_of(case["opened_on"]) or today
    days_open = max(0, (today - opened).days)
    coverage = share_of(notified & scope, scope)
    lot = lots.get(str(case["lot"]))
    return {
        "code": case["code"],
        "lot": case["lot"],
        "severity": case["severity"],
        "status": case["status"],
        "opened_on": case["opened_on"],
        "days_open": days_open,
        "lot_units_at_risk": int(lot["units"] or 0) if lot else None,
        "scope_customers": sorted(scope),
        "scope_count": len(scope),
        "notifications": len(notices),
        "notified_count": len(notified & scope),
        "acknowledged_count": len(acknowledged & scope),
        "bounced_count": count_where(notices, "status", "bounced"),
        "unnotified": sorted(scope - notified),
        "unnotified_count": len(scope - notified),
        "notified_outside_scope": sorted(notified - scope),
        "coverage_bp": coverage,
        "acknowledgement_bp": share_of(acknowledged & scope, scope),
        "readiness_score_bp": max(0, (coverage or 0) - AGE_PENALTY_BP_PER_DAY * days_open),
    }


def _case_lags(case: Record, notices: dict[str, list[Record]]) -> list[int]:
    opened = date_of(case["opened_on"])
    if opened is None:
        return []
    return [
        (notified - opened).days
        for row in notices.get(str(case["code"]), [])
        if (notified := date_of(row["notified_on"])) is not None
    ]


def _lag(cases: list[Record], notices: dict[str, list[Record]]) -> dict[str, object]:
    """Notification lag in days from case opening, open cases only."""
    lags = [lag for case in cases for lag in _case_lags(case, notices)]
    return {**distribution(lags), "before_open_count": sum(1 for lag in lags if lag < 0)}


def _practice_side(
    rows: list[Record],
    passed: list[bool],
    minutes: list[int],
    traced: int,
    scope_total: int,
    reached: int,
    customer_total: int,
) -> dict[str, object]:
    return {
        "finished": len(rows),
        "passed": sum(passed),
        "pass_rate_bp": ratio_bp_or_none(sum(passed), len(rows)),
        "duration_minutes": distribution(minutes),
        "lot_scope_accuracy_bp": ratio_bp_or_none(traced, scope_total),
        "customer_scope_accuracy_bp": ratio_bp_or_none(reached, customer_total),
    }


def _practice(store: Store, today: date) -> dict[str, object]:
    """Drills and exercises in the trailing 365-day window, plus recency."""
    floor = today - timedelta(days=PRACTICE_WINDOW_DAYS - 1)
    drills = store.all_records("recall_drill")
    exercises = store.all_records("recall_exercise")

    def in_window(row: Record, field: str) -> bool:
        dated = date_of(row[field])
        return dated is not None and floor <= dated <= today

    done_drills = [r for r in drills if r["status"] == "completed" and in_window(r, "started_on")]
    done_exercises = [
        r for r in exercises if r["status"] in _EXERCISE_FINISHED and in_window(r, "exercised_on")
    ]
    practice_dates = [
        dated
        for rows, field in ((drills, "started_on"), (exercises, "exercised_on"))
        for row in rows
        if row["status"] != "cancelled"
        and (dated := date_of(row[field])) is not None
        and dated <= today
    ]
    last = max(practice_dates, default=None)
    drill_side = _practice_side(
        done_drills,
        [drill_passed(row) for row in done_drills],
        [int(row["actual_minutes"] or 0) for row in done_drills],
        sum(int(row["lots_traced"] or 0) for row in done_drills),
        sum(int(row["lots_in_scope"] or 0) for row in done_drills),
        sum(int(row["customers_contacted"] or 0) for row in done_drills),
        sum(int(row["customers_total"] or 0) for row in done_drills),
    )
    exercise_side = _practice_side(
        done_exercises,
        [exercise_passed(row) for row in done_exercises],
        [
            int(row["traced_minutes"] or 0)
            for row in done_exercises
            if int(row["traced_minutes"] or 0)
        ],
        sum(int(row["lots_traced"] or 0) for row in done_exercises),
        sum(int(row["lots_total"] or 0) for row in done_exercises),
        sum(int(row["customers_reached"] or 0) for row in done_exercises),
        sum(int(row["customers_total"] or 0) for row in done_exercises),
    )
    finished = len(done_drills) + len(done_exercises)
    passed = int(str(drill_side["passed"])) + int(str(exercise_side["passed"]))
    return {
        "window_days": PRACTICE_WINDOW_DAYS,
        "window_start": floor.isoformat(),
        "drills": drill_side,
        "exercises": exercise_side,
        "combined_finished": finished,
        "combined_passed": passed,
        "combined_pass_rate_bp": ratio_bp_or_none(passed, finished),
        "future_dated": sum(
            1
            for rows, field in ((drills, "started_on"), (exercises, "exercised_on"))
            for row in rows
            if (dated := date_of(row[field])) is not None and dated > today
        ),
        "last_practice_on": last.isoformat() if last else None,
        "days_since_last_practice": (today - last).days if last else None,
        "practice_current": last is not None and (today - last).days < PRACTICE_WINDOW_DAYS,
    }


def recall_readiness_report(store: Store, today: date) -> dict[str, object]:
    """Open recall cases ranked worst readiness first, with practice.

    Ranking is score ascending, then days open descending, then
    code, so the case needing attention first reads first.
    """
    cases = [row for row in store.all_records("recall_case") if row["status"] != "closed"]
    scope = _scope_by_lot(store)
    notices = grouped_by(store.all_records("customer_notification"), "recall")
    lots = records_by_code(store, "finished_lot")
    rows = [
        _case_row(
            case,
            scope.get(str(case["lot"]), set()),
            notices.get(str(case["code"]), []),
            lots,
            today,
        )
        for case in cases
    ]
    rows.sort(
        key=lambda row: (
            int(str(row["readiness_score_bp"])),
            -int(str(row["days_open"])),
            str(row["code"]),
        )
    )
    scores = [int(str(row["readiness_score_bp"])) for row in rows]
    recall_readiness_report_figures: dict[str, object] = {
        "score_formula": "max(0, coverage_bp - 50 * days_open)",
        "open_cases": len(rows),
        "by_status": {
            status: sum(1 for r in rows if r["status"] == status)
            for status in ("open", "contained")
        },
        "cases": rows,
        "scope_customers_total": sum(int(str(row["scope_count"])) for row in rows),
        "unnotified_total": sum(int(str(row["unnotified_count"])) for row in rows),
        "cases_fully_notified": sum(
            1 for row in rows if row["scope_count"] and not row["unnotified"]
        ),
        "cases_without_scope": [row["code"] for row in rows if not row["scope_count"]],
        "worst_case": rows[0]["code"] if rows else None,
        "mean_readiness_score_bp": sum(scores) // len(scores) if scores else None,
        "notification_lag_days": _lag(cases, notices),
        "practice": _practice(store, today),
    }
    return as_of_report(today, **recall_readiness_report_figures)
