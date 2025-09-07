"""Workshop reliability and spare-parts economics for one period.

Reliability cohorts each section on its own start date -- work
orders opened, maintenance due, inspections performed, breakdowns
started -- and reads status as it stands, so a cohort figure can
still move after the period closes. Cycle and lateness are whole
days; breakdown recurrence is the gap in days between successive
closed breakdown starts on one machine, a proxy stated as such.
Parts economics cohorts issues and receipts in the period and
values consumption at each part's current unit cost, because an
issue stores no price of its own. Gaps: work orders store no
labour hours or failure mode, downtime names no work order and
no scheduled-hours roster exists, part returns store no return
date, and stock is a current count with no opening history --
each is None with its basis rather than inferred.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_operations_plant import downtime_minutes
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    sum_by,
)
from creamline.units import date_of, period_bounds

_BASIS = {
    "cohort": "start-dated in period per section; status read as it stands now",
    "work_order_days": "completed_on-opened_on; on time is completed_on on/before due_on",
    "open_age": "period end minus opened_on; overdue is due_on on/before period end",
    "successor": "done interval task whose equipment+type has a task due due_on+interval",
    "breakdown_gap": "days between successive closed breakdown starts, later in period",
    "service_overdue": "last_serviced_on+service_interval_days before period end",
    "consumption_value": "net issued units at the part's current unit_cost_cents",
    "cover_days": "stock_count x period days // net issued units, net-positive parts only",
    "gaps_none": "labour hours, failure mode, scheduled-hours availability, return date",
}


def _day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))


def _gap(row: Record, start: str, end: str) -> int | None:
    first, last = _day(row, start), _day(row, end)
    return (last - first).days if first and last else None


def _ints(row: Record, *fields: str) -> tuple[int, ...]:
    return tuple(int(str(row[field] or 0)) for field in fields)


def _done_cells(rows: list[Record], field: str) -> list[dict[str, object]]:
    cells = []
    for key, group in sorted(grouped_by(rows, field).items()):
        done = [row for row in group if row["status"] == "done"]
        cycles = [
            gap for row in done if (gap := _gap(row, "opened_on", "completed_on")) is not None
        ]
        cells.append(
            {
                field: key,
                "count": len(group),
                "done": len(done),
                "completion_bp": ratio_bp_or_none(len(done), len(group)),
                "cycle_days": distribution(cycles),
            }
        )
    return cells


def _order_section(store: Store, period: str, end: date) -> dict[str, object]:
    orders = period_rows(store, "work_order", "opened_on", period)
    done = [row for row in orders if row["status"] == "done"]
    cycles = [gap for row in done if (gap := _gap(row, "opened_on", "completed_on")) is not None]
    judged = [row for row in done if _day(row, "due_on") and _day(row, "completed_on")]
    late = [gap for row in judged if (gap := _gap(row, "due_on", "completed_on")) and gap > 0]
    open_rows = [row for row in orders if row["status"] in ("open", "in_progress")]
    ages = [(end - opened).days for row in open_rows if (opened := _day(row, "opened_on"))]
    by_equipment = _done_cells(orders, "equipment")
    return {
        "count": len(orders),
        "by_status": dict(sorted(count_by(orders, "status").items())),
        "completion_bp": ratio_bp_or_none(len(done), len(orders)),
        "cancelled_bp": ratio_bp_or_none(
            sum(1 for row in orders if row["status"] == "cancelled"), len(orders)
        ),
        "cycle_days": distribution(cycles),
        "done_without_completed_on": sorted(
            str(row["code"]) for row in done if not _day(row, "completed_on")
        ),
        "due_judged": len(judged),
        "on_time_bp": ratio_bp_or_none(len(judged) - len(late), len(judged)),
        "late_days": distribution(late),
        "without_due_on": sorted(str(row["code"]) for row in orders if not _day(row, "due_on")),
        "open_age_days": distribution(ages),
        "open_age_buckets": {
            label: sum(1 for age in ages if low <= age <= high)
            for label, low, high in (
                ("0_7", 0, 7),
                ("8_30", 8, 30),
                ("31_90", 31, 90),
                ("91_plus", 91, 10**9),
            )
        },
        "overdue_open": sorted(
            str(row["code"])
            for row in open_rows
            if (due := _day(row, "due_on")) is not None and due <= end
        ),
        "by_priority": _done_cells(orders, "priority"),
        "by_equipment": by_equipment,
        "repeat_equipment": [
            str(cell["equipment"]) for cell in by_equipment if int(str(cell["count"])) >= 2
        ],
        "labour_hours": None,
        "failure_mode": None,
    }


def _task_section(store: Store, period: str) -> dict[str, object]:
    tasks = period_rows(store, "maintenance_task", "due_on", period)
    done = [row for row in tasks if row["status"] == "done"]
    judged = [row for row in done if _day(row, "done_on")]
    late = [gap for row in judged if (gap := _gap(row, "due_on", "done_on")) and gap > 0]
    keys = {
        (str(row["equipment"]), str(row["task_type"]), str(row["due_on"]))
        for row in store.all_records("maintenance_task")
    }
    interval = [row for row in done if int(str(row["interval_days"] or 0)) > 0]
    successors = [
        row
        for row in interval
        if (
            str(row["equipment"]),
            str(row["task_type"]),
            str((_day(row, "due_on") or date.min) + timedelta(days=int(str(row["interval_days"])))),
        )
        in keys
    ]
    return {
        "count": len(tasks),
        "by_status": dict(sorted(count_by(tasks, "status").items())),
        "done_bp_of_concluded": ratio_bp_or_none(
            len(done), len(done) + sum(1 for row in tasks if row["status"] == "skipped")
        ),
        "on_time_bp": ratio_bp_or_none(len(judged) - len(late), len(judged)),
        "late_days": distribution(late),
        "done_without_done_on": sorted(
            str(row["code"]) for row in done if not _day(row, "done_on")
        ),
        "cost_cents_done": sum(_ints(row, "cost_cents")[0] for row in done),
        "cost_by_type": dict(sorted(sum_by(done, "task_type", "cost_cents").items())),
        "cost_by_equipment": dict(sorted(sum_by(done, "equipment", "cost_cents").items())),
        "interval_done": len(interval),
        "successor_scheduled_bp": ratio_bp_or_none(len(successors), len(interval)),
        "successor_missing": sorted(str(row["code"]) for row in interval if row not in successors),
    }


def _inspection_section(store: Store, period: str) -> dict[str, object]:
    dated = period_rows(store, "equipment_inspection", "inspected_on", period)
    verified = [row for row in dated if row["status"] == "verified"]
    defects = [_ints(row, "defect_count")[0] for row in verified]
    faulty = [row for row in verified if row["result"] != "pass"]
    per_equipment = count_by(faulty, "equipment")
    return {
        "verified": len(verified),
        "unverified": sum(1 for row in dated if row["status"] == "recorded"),
        "void": sum(1 for row in dated if row["status"] == "void"),
        "by_result": dict(sorted(count_by(verified, "result").items())),
        "pass_bp": ratio_bp_or_none(
            sum(1 for row in verified if row["result"] == "pass"), len(verified)
        ),
        "defects": distribution(defects),
        "defects_per_100_inspections": sum(defects) * 100 // len(verified) if verified else None,
        "unsafe": sorted(str(row["code"]) for row in verified if row["result"] == "unsafe"),
        "repeat_faulty_equipment": sorted(
            name for name, count in per_equipment.items() if count >= 2
        ),
        "by_equipment": [
            {"equipment": name, "verified": len(group), "faulty": per_equipment.get(name, 0)}
            for name, group in sorted(grouped_by(verified, "equipment").items())
        ],
    }


def _breakdown_section(store: Store, period: str) -> dict[str, object]:
    closed = [
        row
        for row in store.all_records("equipment_downtime", filters={"status": "closed"})
        if row["cause"] == "breakdown"
    ]
    cohort = [row for row in closed if str(row["started_on"]).startswith(period)]
    gaps: list[int] = []
    for group in grouped_by(closed, "equipment").values():
        starts = sorted((str(row["started_on"]), str(row["started_at"])) for row in group)
        gaps += [
            (date.fromisoformat(later[0]) - date.fromisoformat(earlier[0])).days
            for earlier, later in pairwise(starts)
            if later[0].startswith(period)
        ]
    minutes = [downtime_minutes(row) or 0 for row in cohort]
    per_equipment = count_by(cohort, "equipment")
    return {
        "closed_breakdowns": len(cohort),
        "repair_minutes": distribution(minutes),
        "production_lost_ml": sum(_ints(row, "production_lost_ml")[0] for row in cohort),
        "gap_days_since_previous": distribution(gaps),
        "repeat_equipment": sorted(name for name, count in per_equipment.items() if count >= 2),
        "open_downtime": sorted(
            str(row["code"])
            for row in store.all_records("equipment_downtime", filters={"status": "open"})
        ),
        "scheduled_hours_availability_bp": None,
    }


def _service_section(store: Store, end: date) -> dict[str, object]:
    live = [row for row in store.all_records("equipment") if row["status"] != "retired"]
    serviced = [row for row in live if _day(row, "last_serviced_on")]
    overdue = [
        str(row["code"])
        for row in serviced
        if int(str(row["service_interval_days"] or 0)) > 0
        and (_day(row, "last_serviced_on") or end)
        + timedelta(days=int(str(row["service_interval_days"])))
        < end
    ]
    return {
        "live_equipment": len(live),
        "in_maintenance": sorted(str(r["code"]) for r in live if r["status"] == "maintenance"),
        "never_serviced": sorted(str(r["code"]) for r in live if not _day(r, "last_serviced_on")),
        "days_since_service": distribution(
            [(end - (_day(row, "last_serviced_on") or end)).days for row in serviced]
        ),
        "service_overdue": sorted(overdue),
    }


def maintenance_reliability_report(store: Store, period: str) -> dict[str, object]:
    """Work-order, preventive, inspection, and breakdown reliability."""
    _, end = period_bounds(period)
    return period_report(
        period,
        work_orders=_order_section(store, period, end),
        maintenance_tasks=_task_section(store, period),
        inspections=_inspection_section(store, period),
        breakdowns=_breakdown_section(store, period),
        service=_service_section(store, end),
        basis=_BASIS,
    )
