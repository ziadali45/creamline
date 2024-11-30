"""Workforce reports: paid hours from timesheets, swap outcomes."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.domain_workforce_depth import paid_minutes
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp


def timesheet_report(store: Store, period: str) -> dict[str, object]:
    """Paid minutes per person, flagging weeks beyond forty hours."""
    start, end = period_bounds(period)
    entries = [
        entry
        for entry in store.all_records("timesheet_entry")
        if entry["status"] in ("recorded", "approved")
        and start.isoformat() <= str(entry["work_on"]) <= end.isoformat()
    ]
    per_person: dict[str, dict[str, int]] = {}
    weekly: dict[tuple[str, str], int] = {}
    for entry in entries:
        person = per_person.setdefault(
            str(entry["staff"]), {"entries": 0, "paid_minutes": 0, "break_minutes": 0}
        )
        person["entries"] += 1
        person["paid_minutes"] += paid_minutes(entry)
        person["break_minutes"] += int(entry["break_minutes"] or 0)
        day = date_of(entry["work_on"]) or start
        monday = (day - timedelta(days=day.weekday())).isoformat()
        key = (str(entry["staff"]), monday)
        weekly[key] = weekly.get(key, 0) + paid_minutes(entry)
    long_weeks = [
        {
            "staff": staff,
            "week_starting": monday,
            "paid_minutes": minutes,
            "over_minutes": minutes - 40 * 60,
        }
        for (staff, monday), minutes in sorted(weekly.items())
        if minutes > 40 * 60
    ]
    return {
        "period": period,
        "entries": len(entries),
        "paid_minutes": sum(p["paid_minutes"] for p in per_person.values()),
        "approved_entries": sum(1 for e in entries if e["status"] == "approved"),
        "by_staff": [
            {"staff": code, **totals, "paid_hours_tenths": totals["paid_minutes"] * 10 // 60}
            for code, totals in sorted(per_person.items())
        ],
        "weeks_over_forty_hours": long_weeks,
    }


def swap_register(store: Store, today: date) -> dict[str, object]:
    """Open swap requests and recent outcomes, soonest shift first."""
    swaps = store.all_records("shift_swap")
    open_swaps = sorted(
        (s for s in swaps if s["status"] == "requested"),
        key=lambda s: (str(s["shift_on"]), str(s["code"])),
    )
    by_status: dict[str, int] = {}
    for swap in swaps:
        by_status[str(swap["status"])] = by_status.get(str(swap["status"]), 0) + 1
    decided = by_status.get("accepted", 0) + by_status.get("declined", 0)
    return {
        "as_of": today.isoformat(),
        "open_requests": [
            pick(s, "code", "requester", "counterpart", "shift_on", "shift_label")
            for s in open_swaps
        ],
        "open_count": len(open_swaps),
        "overdue_open": sum(1 for s in open_swaps if str(s["shift_on"]) < today.isoformat()),
        "by_status": by_status,
        "acceptance_rate_bp": ratio_bp(by_status.get("accepted", 0), decided) if decided else 0,
    }
