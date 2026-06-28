"""Affinage task period analytics: completion, lateness, recurrence.

The summary names tasks due today and the forecast ages overdue
tasks by room; this is the period cohort behind them. Tasks are
judged by due date in the period, status as it stands: done tasks
carry lateness ``done_on - due_on`` (a done task without ``done_on``
is named, never dated by guesswork), skipped tasks are apart from
completion, and recurrence cover asks whether a done interval task
actually left the successor its interval promises. Successive due
gaps for one wheel and type are read against the stated interval,
so drift is named rather than averaged away. Each entity is scanned
once and grouped in memory; no per-row store calls.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    code_list,
    codes_where,
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    ordered_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    repeat_names,
    share_of,
    sorted_codes,
    sorted_counts,
    top_of,
)
from creamline.units import WEEKDAYS, date_of, mean_of, period_bounds, previous_period

_TASK_TYPES = ("turn", "wash", "brush", "oil", "inspect")
_TERMINAL_WHEELS = ("sold", "cut", "discarded")
_TASK_BASIS = {
    "cohort": "affinage_task due_on in period, status as it stands",
    "lateness": "done_on minus due_on for done tasks stating done_on",
    "recurrence": "successor is same wheel and type due one interval after",
    "drift": "successive due gap minus the earlier task's interval_days",
    "open_at_end": "pending tasks due on or before period end, all history",
    "gaps": "performer, duration, outcome and notes are not recorded",
}
_TASK_GAPS = dict.fromkeys(("performer", "duration_minutes", "outcome", "notes"))


def _done(rows: list[Record]) -> list[Record]:
    return [row for row in rows if row["status"] == "done"]


def _interval(row: Record) -> int:
    return int(str(row["interval_days"] or 0))


def _lateness(row: Record) -> int | None:
    due, done = date_of(row.get("due_on")), date_of(row.get("done_on"))
    return (done - due).days if due and done else None


def _completion(rows: list[Record]) -> dict[str, object]:
    done = _done(rows)
    judged = [row for row in done if _lateness(row) is not None]
    late_days = [days for row in judged if (days := _lateness(row)) is not None and days > 0]
    ranked_late = sorted(
        (row for row in judged if (_lateness(row) or 0) > 0),
        key=lambda row: (-(_lateness(row) or 0), str(row["code"])),
    )
    late_tasks = [
        {"code": str(r["code"]), "wheel": str(r["wheel"]),
         "task_type": str(r["task_type"]), "days_late": _lateness(r)}
        for r in ranked_late
    ]  # fmt: skip
    return {
        "due": len(rows),
        "by_status": sorted_counts(rows, "status"),
        "completion_bp": share_of(done, rows),
        "skipped_bp": ratio_bp_or_none(count_where(rows, "status", "skipped"), len(rows)),
        "lateness_days": distribution(
            days for row in judged if (days := _lateness(row)) is not None
        ),
        "on_time_bp": ratio_bp_or_none(len(judged) - len(late_days), len(judged)),
        "early": sum(1 for row in judged if (_lateness(row) or 0) < 0),
        "late_tasks": late_tasks,
        "done_without_done_on": codes_where(done, lambda row: not row.get("done_on")),
        "pending_with_done_on": codes_where(
            rows, lambda row: row["status"] == "pending" and bool(row.get("done_on"))
        ),
        "skipped_with_done_on": codes_where(
            rows, lambda row: row["status"] == "skipped" and bool(row.get("done_on"))
        ),
    }


def _type_cells(rows: list[Record]) -> dict[str, object]:
    by_type = grouped_by(rows, "task_type")

    def cell(group: list[Record]) -> dict[str, object]:
        done = _done(group)
        return {
            "due": len(group),
            "done": len(done),
            "skipped": count_where(group, "status", "skipped"),
            "pending": count_where(group, "status", "pending"),
            "completion_bp": share_of(done, group),
            "mean_lateness_days": mean_of(
                days for row in done if (days := _lateness(row)) is not None
            ),
            "mean_interval_days": mean_of(_interval(row) for row in group),
            "wheels": distinct_of(group, "wheel"),
        }

    affinage_counts = {name: len(group) for name, group in by_type.items()}
    return {
        "cells": cells_of(by_type, cell),
        "types_not_seen": [name for name in _TASK_TYPES if name not in by_type],
        "busiest_type": top_of(affinage_counts, len(rows), "due"),
    }


def _wheel_figures(rows: list[Record], wheels: dict[str, Record]) -> dict[str, object]:
    by_wheel = grouped_by(rows, "wheel")

    def wheel_cell(group: list[Record]) -> dict[str, object]:
        done = _done(group)
        wheel = wheels.get(str(group[0]["wheel"]), {})
        return {
            "due": len(group),
            "done": len(done),
            "completion_bp": share_of(done, group),
            "types": distinct_of(group, "task_type"),
            "style": str(wheel.get("style") or "unstated"),
            "room": str(wheel.get("room") or "unknown"),
            "wheel_status": str(wheel.get("status") or "missing"),
        }

    def joined(field: str) -> dict[str, list[Record]]:
        return grouped_by(
            rows, lambda row: str(wheels.get(str(row["wheel"]), {}).get(field) or "unknown")
        )

    def group_cell(group: list[Record]) -> dict[str, object]:
        done = _done(group)
        return {"due": len(group), "done": len(done),
                "completion_bp": share_of(done, group),
                "wheels": distinct_of(group, "wheel")}  # fmt: skip

    affinage_counts = {name: len(group) for name, group in by_wheel.items()}
    live = [code for code, wheel in wheels.items() if wheel["status"] in ("aging", "ready")]
    return {
        "wheels_with_tasks": len(by_wheel),
        "cells": cells_of(by_wheel, wheel_cell),
        "repeat_wheels": repeat_names(affinage_counts),
        "busiest_wheel": top_of(affinage_counts, len(rows), "due"),
        "by_style": cells_of(joined("style"), group_cell),
        "by_room": cells_of(joined("room"), group_cell),
        "terminal_wheel_tasks": sorted_codes(
            rows,
            lambda row: str(wheels.get(str(row["wheel"]), {}).get("status")) in _TERMINAL_WHEELS,
        ),
        "live_wheels_without_due_task": sorted(code for code in live if code not in by_wheel),
        "unknown_wheel_tasks": sorted_codes(rows, lambda row: str(row["wheel"]) not in wheels),
    }


def _recurrence(rows: list[Record], history: list[Record]) -> dict[str, object]:
    keys = {(str(row["wheel"]), str(row["task_type"]), str(row["due_on"])) for row in history}

    def successor_due(row: Record) -> str:
        due = date_of(row.get("due_on")) or date.min
        return (due + timedelta(days=_interval(row))).isoformat()

    recurring = [row for row in rows if row["status"] == "done" and _interval(row) > 0]
    covered = [
        row
        for row in recurring
        if (str(row["wheel"]), str(row["task_type"]), successor_due(row)) in keys
    ]
    by_pair = grouped_by(history, lambda row: f"{row['wheel']}|{row['task_type']}")
    drifts: list[tuple[int, str]] = []
    for pair, group in by_pair.items():
        ordered = ordered_by(group, "due_on")
        for earlier, later in pairwise(ordered):
            if _interval(earlier) <= 0:
                continue
            gap = (
                (date_of(later["due_on"]) or date.min) - (date_of(earlier["due_on"]) or date.min)
            ).days
            drifts.append((gap - _interval(earlier), pair))
    drift_values = [drift for drift, _ in drifts]
    worst = max(drifts, default=None)
    return {
        "interval_days": distribution(_interval(row) for row in rows),
        "one_off_tasks": sum(1 for row in rows if _interval(row) == 0),
        "recurring_done": len(recurring),
        "successor_cover_bp": share_of(covered, recurring),
        "missing_successors": sorted(set(code_list(recurring)) - set(code_list(covered))),
        "drift_days": distribution(drift_values),
        "drift_exact": sum(1 for drift in drift_values if drift == 0),
        "drift_over": sum(1 for drift in drift_values if drift > 0),
        "drift_under": sum(1 for drift in drift_values if drift < 0),
        "worst_drift": (
            {"pair": worst[1], "drift_days": worst[0]} if worst and worst[0] != 0 else None
        ),
    }


def _open_at_end(history: list[Record], end: date) -> dict[str, object]:
    open_rows = [
        row
        for row in history
        if row["status"] == "pending" and str(row["due_on"]) <= end.isoformat()
    ]
    aged = sorted(
        open_rows,
        key=lambda row: (-(end - (date_of(row["due_on"]) or end)).days, str(row["code"])),
    )
    ages = [(end - (date_of(row["due_on"]) or end)).days for row in open_rows]
    stale = [
        {"code": str(r["code"]), "wheel": str(r["wheel"]),
         "task_type": str(r["task_type"]),
         "age_days": (end - (date_of(r["due_on"]) or end)).days}
        for r in aged if (end - (date_of(r["due_on"]) or end)).days > 14
    ]  # fmt: skip
    return {
        "open": len(open_rows),
        "age_days": distribution(ages),
        "stale_over_14_days": stale,
        "open_by_type": sorted_counts(open_rows, "task_type"),
        "wheels_affected": distinct_of(open_rows, "wheel"),
    }


def _cadence(rows: list[Record]) -> dict[str, object]:
    due_days = sorted({str(row["due_on"]) for row in rows})
    gaps = [
        (date.fromisoformat(later) - date.fromisoformat(earlier)).days - 1
        for earlier, later in pairwise(due_days)
    ]
    per_day = {day: count_where(rows, "due_on", day) for day in due_days}
    busiest = top_of(per_day, len(rows), "due")
    weekday_counts = {
        WEEKDAYS[day]: sum(
            1
            for row in rows
            if (due := date_of(row.get("due_on"))) is not None and due.weekday() == day
        )
        for day in range(7)
    }
    return {
        "due_weekdays": {name: n for name, n in weekday_counts.items() if n},
        "distinct_due_days": len(due_days),
        "due_day_gap_days": distribution(gaps),
        "busiest_due_day": ({"day": busiest["name"], "due": busiest["due"]} if busiest else None),
    }


def affinage_task_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Task completion, lateness, recurrence and drift for a period."""
    end = period_bounds(period)[1]
    rows = period_rows(store, "affinage_task", "due_on", period)
    history = store.all_records("affinage_task")
    wheels = records_by_code(store, "cheese_wheel")
    previous = period_rows(store, "affinage_task", "due_on", previous_period(period))
    current_bp = share_of([r for r in rows if r["status"] == "done"], rows)
    previous_bp = share_of([r for r in previous if r["status"] == "done"], previous)
    affinage_task_sections: dict[str, object] = {
        "task_types": _type_cells(rows),
        "wheels": _wheel_figures(rows, wheels),
        "recurrence": _recurrence(rows, history),
        "open_at_end": _open_at_end(history, end),
        "cadence": _cadence(rows),
        "previous": {
            "due": len(previous),
            "done": count_where(previous, "status", "done"),
            "completion_bp": previous_bp,
            "completion_delta_bp": (
                current_bp - previous_bp
                if current_bp is not None and previous_bp is not None
                else None
            ),
        },
    }
    task_sections = {**_completion(rows), **affinage_task_sections}
    return analytics_report(period, _TASK_BASIS, task_sections, gaps=_TASK_GAPS)
