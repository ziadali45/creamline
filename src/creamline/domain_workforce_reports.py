"""Workforce reports: paid hours from timesheets, swap outcomes."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_workforce_depth import paid_minutes
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    grouped_by,
    ordered_by,
    period_report,
    period_rows,
    pick,
)
from creamline.units import date_of, period_bounds, ratio_bp


def timesheet_report(store: Store, period: str) -> dict[str, object]:
    """Paid minutes per person, flagging weeks beyond forty hours."""
    entries = period_rows(
        store, "timesheet_entry", "work_on", period, only_statuses=("recorded", "approved")
    )
    start = period_bounds(period)[0]

    def monday_of(entry: Record) -> str:
        day = date_of(entry["work_on"]) or start
        return f"{entry['staff']}|{(day - timedelta(days=day.weekday())).isoformat()}"

    per_person = {
        code: {
            "entries": len(rows),
            "paid_minutes": sum(paid_minutes(r) for r in rows),
            "break_minutes": sum(int(r["break_minutes"] or 0) for r in rows),
        }
        for code, rows in grouped_by(entries, "staff").items()
    }
    weekly = {
        key: sum(paid_minutes(r) for r in rows)
        for key, rows in grouped_by(entries, monday_of).items()
    }
    long_weeks = [
        {
            "staff": key.split("|")[0],
            "week_starting": key.split("|")[1],
            "paid_minutes": minutes,
            "over_minutes": minutes - 40 * 60,
        }
        for key, minutes in sorted(weekly.items())
        if minutes > 40 * 60
    ]
    timesheet_report_figures: dict[str, object] = {
        "entries": len(entries),
        "paid_minutes": sum(p["paid_minutes"] for p in per_person.values()),
        "approved_entries": count_where(entries, "status", "approved"),
        "by_staff": [
            {"staff": code, **totals, "paid_hours_tenths": totals["paid_minutes"] * 10 // 60}
            for code, totals in sorted(per_person.items())
        ],
        "weeks_over_forty_hours": long_weeks,
    }
    return period_report(period, **timesheet_report_figures)


def swap_register(store: Store, today: date) -> dict[str, object]:
    """Open swap requests and recent outcomes, soonest shift first."""
    swaps = store.all_records("shift_swap")
    open_swaps = ordered_by((s for s in swaps if s["status"] == "requested"), "shift_on")
    by_status = count_by(swaps, "status")
    decided = by_status.get("accepted", 0) + by_status.get("declined", 0)
    swap_register_figures: dict[str, object] = {
        "open_requests": [
            pick(s, "code", "requester", "counterpart", "shift_on", "shift_label")
            for s in open_swaps
        ],
        "open_count": len(open_swaps),
        "overdue_open": sum(1 for s in open_swaps if str(s["shift_on"]) < today.isoformat()),
        "by_status": by_status,
        "acceptance_rate_bp": ratio_bp(by_status.get("accepted", 0), decided) if decided else 0,
    }
    return as_of_report(today, **swap_register_figures)
