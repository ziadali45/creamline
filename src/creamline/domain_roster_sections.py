"""Absence, swap, and streak cells for roster flow.

Absence kinds and roles are judged on clipped days, not window
count: a fortnight of holiday and a single sick day are different
roster load even where each is one absence. Swap cells state
outcomes by label and reason with acceptance over decided swaps
only; a requested swap is undecided, never a refusal. Worked-day
streaks join shifts by the stated staff name, because the shift
register carries no staff code; the basis names that join.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of


def absence_kind_cells(touching: list[tuple[Record, int]]) -> dict[str, object]:
    """Clipped approved absence days and share by kind."""
    total_days = sum(days for _absence, days in touching)
    kind_cells: dict[str, object] = {}
    grouped = grouped_by([absence for absence, _days in touching], "kind")
    for kind, rows in grouped.items():
        codes = {str(row["code"]) for row in rows}
        kind_days = sum(days for row, days in touching if str(row["code"]) in codes)
        kind_cells[kind] = {
            "absences": len(rows),
            "absence_days": kind_days,
            "share_bp": ratio_bp_or_none(kind_days, total_days),
            "people": len({str(row["staff"]) for row in rows}),
        }
    return kind_cells


def absence_role_cells(
    touching: list[tuple[Record, int]], staff: dict[str, Record]
) -> dict[str, object]:
    """Clipped approved absence days by the absent person's role."""
    total_days = sum(days for _absence, days in touching)
    role_days: dict[str, int] = {}
    role_people: dict[str, set[str]] = {}
    for absence, days in touching:
        person = staff.get(str(absence["staff"]))
        role = str(person["role"]) if person else "unknown"
        role_days[role] = role_days.get(role, 0) + days
        role_people.setdefault(role, set()).add(str(absence["staff"]))
    return {
        role: {
            "absence_days": days,
            "share_bp": ratio_bp_or_none(days, total_days),
            "people": len(role_people[role]),
        }
        for role, days in sorted(role_days.items())
    }


def _swap_outcome(rows: list[Record]) -> dict[str, object]:
    accepted = sum(1 for row in rows if row["status"] == "accepted")
    declined = sum(1 for row in rows if row["status"] == "declined")
    return {
        "swaps": len(rows),
        "by_status": count_by(rows, "status"),
        "acceptance_bp": ratio_bp_or_none(accepted, accepted + declined),
    }


def swap_cells(swaps: list[Record]) -> dict[str, object]:
    """Swap outcomes by label and reason, acceptance over decided."""
    return {
        "by_label": {
            label: _swap_outcome(rows)
            for label, rows in sorted(grouped_by(swaps, "shift_label").items())
        },
        "by_reason": {
            reason: _swap_outcome(rows)
            for reason, rows in sorted(grouped_by(swaps, "reason").items())
        },
        "requesters": count_by(swaps, "requester"),
        "counterparts": count_by(swaps, "counterpart"),
        "pairs": count_by(swaps, lambda row: f"{row['requester']}->{row['counterpart']}"),
    }


def streak_cells(worked: list[Record]) -> dict[str, object]:
    """Consecutive worked-day streaks and rest gaps by stated name."""
    days_by_name: dict[str, list[date]] = {}
    for shift in worked:
        day = date_of(shift.get("shift_on"))
        if day is not None:
            days_by_name.setdefault(str(shift["staff_name"]), []).append(day)
    people: dict[str, object] = {}
    longest_overall = 0
    rest_gaps: list[int] = []
    for name, days in sorted(days_by_name.items()):
        unique_days = sorted(set(days))
        longest = current = 1 if unique_days else 0
        for previous_day, day in pairwise(unique_days):
            gap = (day - previous_day).days
            rest_gaps.append(gap - 1)
            current = current + 1 if gap == 1 else 1
            longest = max(longest, current)
        longest_overall = max(longest_overall, longest)
        people[name] = {
            "worked_days": len(unique_days),
            "worked_shifts": len(days),
            "longest_streak_days": longest,
            "first_worked_on": unique_days[0].isoformat() if unique_days else None,
            "last_worked_on": unique_days[-1].isoformat() if unique_days else None,
        }
    return {
        "people": people,
        "longest_streak_days": longest_overall,
        "streak_distribution": distribution(
            int(str(cell["longest_streak_days"]))  # type: ignore[index]
            for cell in people.values()
        ),
        "rest_gap_days": distribution(rest_gaps),
    }


def approved_cover(absences: list[Record], staff_code: str, day: date | None) -> Record | None:
    if day is None:
        return None
    return next(
        (
            absence
            for absence in absences
            if absence["status"] == "approved"
            and str(absence["staff"]) == staff_code
            and (opens := date_of(absence.get("starts_on"))) is not None
            and (closes := date_of(absence.get("ends_on"))) is not None
            and opens <= day <= closes
        ),
        None,
    )


def conflict_cells(
    shifts: list[Record],
    swaps: list[Record],
    absences: list[Record],
    staff: dict[str, Record],
) -> dict[str, object]:
    by_name = {str(person["name"]).casefold(): code for code, person in staff.items()}
    worked_while_absent: list[dict[str, object]] = []
    scheduled_while_absent: list[dict[str, object]] = []
    absent_without_absence: list[str] = []
    unmatched_names: set[str] = set()
    for shift in shifts:
        code = by_name.get(str(shift["staff_name"]).casefold())
        if code is None:
            unmatched_names.add(str(shift["staff_name"]))
            continue
        cover = approved_cover(absences, code, date_of(shift.get("shift_on")))
        row: dict[str, object] = {
            "shift": shift["code"],
            "staff": code,
            "shift_on": shift["shift_on"],
            "absence": cover["code"] if cover else None,
        }
        if cover and shift["status"] == "worked":
            worked_while_absent.append(row)
        elif cover and shift["status"] == "scheduled":
            scheduled_while_absent.append(row)
        elif not cover and shift["status"] == "absent":
            absent_without_absence.append(str(shift["code"]))
    swap_conflicts = [
        {
            "swap": swap["code"],
            "counterpart": swap["counterpart"],
            "shift_on": swap["shift_on"],
            "absence": cover["code"],
        }
        for swap in swaps
        if swap["status"] in ("accepted", "requested")
        and (
            cover := approved_cover(
                absences, str(swap["counterpart"]), date_of(swap.get("shift_on"))
            )
        )
        is not None
    ]
    return {
        "worked_while_absent": worked_while_absent,
        "scheduled_while_absent": scheduled_while_absent,
        "absent_without_approved_absence": sorted(absent_without_absence),
        "swap_counterpart_absent": swap_conflicts,
        "unmatched_shift_names": sorted(unmatched_names),
    }
