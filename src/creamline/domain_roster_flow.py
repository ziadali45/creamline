"""Roster flow: absence load, shift fill, swaps, and conflicts.

Labour analytics prices worked shifts and states approved
absence days by kind; the swap register is an as-of list. None
states how roster pressure moved in a period. Absences are
windows, so load is clipped window days with daily concurrency:
two people away on the same day is a different roster problem
from the same days spread apart. Requested, declined, and
cancelled absences ride beside approved days, never inside
them. Shifts are judged by outcome and derived label, with
worked-day streaks by stated name. Swaps are dated by the
shift being swapped, because no decision date is recorded.

Conflicts join shift staff names to staff members case-folded:
a worked or scheduled shift inside an approved absence, an
absent shift with no approved absence covering it, and an
accepted swap whose counterpart is absent that day are named,
not silently netted. No absence request date, swap decision
date, paid-absence flag, or shift staff code is recorded:
those figures are ``None`` with basis.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_labour_analytics import shift_span_minutes
from creamline.domain_roster_sections import (
    absence_kind_cells,
    absence_role_cells,
    conflict_cells,
    streak_cells,
    swap_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import WEEKDAYS, date_of, minutes_of_day, period_bounds, previous_period

_ROSTER_FLOW_BASIS = {
    "absences": "approved absence windows clipped to the period; "
    "requested, declined, and cancelled clipped days beside",
    "concurrency": "approved absences covering each period day; "
    "peak and multi-absence days state simultaneous load",
    "shifts": "shifts dated in the period by status, role, weekday, "
    "and label derived from starts_at (early before 12:00, late "
    "before 20:00, night otherwise)",
    "streaks": "worked shifts joined by stated staff_name; "
    "consecutive calendar days, rest gaps between worked days",
    "swaps": "swaps dated by shift_on; acceptance over accepted "
    "plus declined, requested swaps undecided",
    "conflicts": "shift staff_name case-folded to staff_member name, "
    "then approved absence windows covering the shift date",
    "previous": "the same absence, worked-shift, and swap "
    "derivations over the previous period; deltas current less previous",
}

_ROSTER_FLOW_GAPS = {
    "absence_requested_on": None,
    "absence_paid": None,
    "swap_decided_on": None,
    "shift_staff_code": None,
    "swap_shift_link": None,
}


def _clip_days(absence: Record, roster_flow_start: date, roster_flow_end: date) -> int:
    """Absence window days inside the period, zero when disjoint."""
    opens = date_of(absence.get("starts_on")) or roster_flow_end
    closes = date_of(absence.get("ends_on")) or roster_flow_start
    first, last = max(opens, roster_flow_start), min(closes, roster_flow_end)
    return max((last - first).days + 1, 0)


def _touching(
    absences: list[Record], status: str, roster_flow_start: date, roster_flow_end: date
) -> list[tuple[Record, int]]:
    clipped = [
        (absence, _clip_days(absence, roster_flow_start, roster_flow_end))
        for absence in absences
        if absence["status"] == status
    ]
    return [(absence, days) for absence, days in clipped if days > 0]


def _absence_section(
    absences: list[Record], staff: dict[str, Record], roster_flow_start: date, roster_flow_end: date
) -> dict[str, object]:
    touching = _touching(absences, "approved", roster_flow_start, roster_flow_end)
    daily_counts: list[int] = []
    day = roster_flow_start
    while day <= roster_flow_end:
        daily_counts.append(
            sum(
                1
                for absence, _days in touching
                if (opens := date_of(absence.get("starts_on"))) is not None
                and (closes := date_of(absence.get("ends_on"))) is not None
                and opens <= day <= closes
            )
        )
        day += timedelta(days=1)
    staff_days: dict[str, int] = {}
    for absence, days in touching:
        holder = str(absence["staff"])
        staff_days[holder] = staff_days.get(holder, 0) + days
    largest_holder = max(staff_days.items(), key=lambda item: (item[1], item[0]), default=None)
    total_days = sum(days for _absence, days in touching)
    beside = {
        status: {
            "absences": len(rows),
            "clipped_days": sum(days for _absence, days in rows),
        }
        for status in ("requested", "declined", "cancelled")
        if (rows := _touching(absences, status, roster_flow_start, roster_flow_end))
    }
    return {
        "approved_touching": len(touching),
        "absence_days": total_days,
        "people": len(staff_days),
        "mean_absence_days": total_days // len(touching) if touching else None,
        "clipped_days": distribution(days for _absence, days in touching),
        "starting_in_period": sum(
            1
            for absence, _days in touching
            if roster_flow_start
            <= (date_of(absence.get("starts_on")) or roster_flow_end)
            <= roster_flow_end
        ),
        "ending_in_period": sum(
            1
            for absence, _days in touching
            if roster_flow_start
            <= (date_of(absence.get("ends_on")) or roster_flow_start)
            <= roster_flow_end
        ),
        "daily_absent": distribution(daily_counts),
        "peak_absent": max(daily_counts, default=0),
        "days_with_multiple_absent": sum(1 for count in daily_counts if count >= 2),
        "days_with_none_absent": sum(1 for count in daily_counts if count == 0),
        "staff_days": distribution(staff_days.values()),
        "largest_holder": (
            {
                "staff": largest_holder[0],
                "absence_days": largest_holder[1],
                "share_bp": ratio_bp_or_none(largest_holder[1], total_days),
            }
            if largest_holder is not None
            else None
        ),
        "by_kind": absence_kind_cells(touching),
        "by_role": absence_role_cells(touching, staff),
        "beside_by_status": beside,
    }


def _shift_label(shift: Mapping[str, object]) -> str:
    starts = minutes_of_day(shift["starts_at"], "starts_at")
    return "early" if starts < 720 else "late" if starts < 1200 else "night"


def _shift_section(shifts: list[Record], roster_flow_start: date) -> dict[str, object]:
    worked = [shift for shift in shifts if shift["status"] == "worked"]
    live = [shift for shift in shifts if shift["status"] != "cancelled"]
    worked_minutes = sum(shift_span_minutes(shift) for shift in worked)
    return {
        "shifts": len(shifts),
        "by_status": count_by(shifts, "status"),
        "by_role": count_by(shifts, "role"),
        "worked_by_role": count_by(worked, "role"),
        "by_label": count_by(shifts, _shift_label),
        "worked_by_label": count_by(worked, _shift_label),
        "by_weekday": count_by(
            shifts,
            lambda shift: WEEKDAYS[(date_of(shift.get("shift_on")) or roster_flow_start).weekday()],
        ),
        "fill_bp": ratio_bp_or_none(len(worked), len(live)),
        "worked_minutes": worked_minutes,
        "worked_span_minutes": distribution(shift_span_minutes(shift) for shift in worked),
        "people_rostered": len({str(shift["staff_name"]) for shift in shifts}),
        "people_worked": len({str(shift["staff_name"]) for shift in worked}),
        "repeat_names": sorted(
            name for name, rows in grouped_by(shifts, "staff_name").items() if len(rows) >= 3
        ),
        "streaks": streak_cells(worked),
    }


def _swap_section(swaps: list[Record], roster_flow_end: date) -> dict[str, object]:
    accepted = sum(1 for swap in swaps if swap["status"] == "accepted")
    declined = sum(1 for swap in swaps if swap["status"] == "declined")
    open_swaps = [swap for swap in swaps if swap["status"] == "requested"]
    return {
        "swaps": len(swaps),
        "by_status": count_by(swaps, "status"),
        "acceptance_bp": ratio_bp_or_none(accepted, accepted + declined),
        "open_codes": sorted(str(swap["code"]) for swap in open_swaps),
        "open_overdue_codes": sorted(
            str(swap["code"])
            for swap in open_swaps
            if (shift_day := date_of(swap.get("shift_on"))) is not None
            and shift_day <= roster_flow_end
        ),
        **swap_cells(swaps),
    }


def _headline(
    absences: list[Record], shifts: list[Record], swaps: list[Record], period: str
) -> dict[str, int]:
    """Absence days, worked shifts, and accepted swaps for one period."""
    roster_flow_start, roster_flow_end = period_bounds(period)
    touching = _touching(absences, "approved", roster_flow_start, roster_flow_end)
    period_shifts = in_period(shifts, "shift_on", period)
    worked = [shift for shift in period_shifts if shift["status"] == "worked"]
    period_swaps = in_period(swaps, "shift_on", period)
    return {
        "absence_days": sum(days for _absence, days in touching),
        "approved_touching": len(touching),
        "worked_shifts": len(worked),
        "worked_minutes": sum(shift_span_minutes(shift) for shift in worked),
        "swaps": len(period_swaps),
        "accepted_swaps": sum(1 for swap in period_swaps if swap["status"] == "accepted"),
    }


def roster_flow_report(store: Store, period: str) -> dict[str, object]:
    """Absence, shift, swap, and conflict flow for one period."""
    roster_flow_start, roster_flow_end = period_bounds(period)
    staff = {str(row["code"]): row for row in store.all_records("staff_member")}
    absences = store.all_records("absence")
    shifts = store.all_records("shift")
    swaps = store.all_records("shift_swap")
    period_shifts = in_period(shifts, "shift_on", period)
    period_swaps = in_period(swaps, "shift_on", period)
    headline = _headline(absences, shifts, swaps, period)
    previous = _headline(absences, shifts, swaps, previous_period(period))
    roster_previous = previous_section(period, previous,
        absence_days_delta=headline["absence_days"] - previous["absence_days"],
        worked_minutes_delta=headline["worked_minutes"] - previous["worked_minutes"],
        accepted_swaps_delta=headline["accepted_swaps"] - previous["accepted_swaps"])  # fmt: skip
    roster_sections: dict[str, object] = {
        "absences": _absence_section(absences, staff, roster_flow_start, roster_flow_end),
        "shifts": _shift_section(period_shifts, roster_flow_start),
        "swaps": _swap_section(period_swaps, roster_flow_end),
        "conflicts": conflict_cells(period_shifts, period_swaps, absences, staff),
        "previous": roster_previous,
    }
    return analytics_report(
        period, _ROSTER_FLOW_BASIS, roster_sections, gaps=dict(_ROSTER_FLOW_GAPS)
    )
