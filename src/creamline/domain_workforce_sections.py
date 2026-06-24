"""Staff, hours, shift, overtime, and absence cells."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_labour_analytics import shift_span_minutes
from creamline.domain_workforce_depth import overtime_pay_cents, paid_minutes
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    total_of,
)
from creamline.units import date_of, int_field, minutes_of_day


def workforce_day(row: Record, field: str) -> date:
    parsed = date_of(row.get(field))
    if parsed is None:
        raise ValueError(f"{row.get('code')!r} has no {field} date")
    return parsed


def absence_days_in(row: Record, start: date, end: date) -> int:
    first = max(start, workforce_day(row, "starts_on"))
    last = min(end, workforce_day(row, "ends_on"))
    return max((last - first).days + 1, 0)


def approved_absence_days(absences: list[Record], start: date, end: date) -> set[tuple[str, str]]:
    days: set[tuple[str, str]] = set()
    for row in absences:
        if row["status"] != "approved":
            continue
        cursor = max(start, workforce_day(row, "starts_on"))
        last = min(end, workforce_day(row, "ends_on"))
        while cursor <= last:
            days.add((str(row["staff"]), cursor.isoformat()))
            cursor += timedelta(days=1)
    return days


def _paid_by_staff(entries: list[Record]) -> dict[str, int]:
    return {code: sum(paid_minutes(entry) for entry in group)
            for code, group in grouped_by(entries, "staff").items()}  # fmt: skip


def staff_cells(staff: list[Record], start: date, end: date) -> dict[str, object]:
    employed = [row for row in staff if row["status"] in ("active", "on_leave")]
    staff_rows: dict[str, object] = {}
    for row in sorted(staff, key=lambda item: str(item["code"])):
        staff_rows[str(row["code"])] = {
            "name": str(row["name"]), "role": str(row["role"]), "status": str(row["status"]),
            "started_on": str(row["started_on"]),
            "tenure_days_at_period_end": (end - workforce_day(row, "started_on")).days,
            "hourly_rate_cents": int_field(row, "hourly_rate_cents"),
            "food_hygiene_level": row.get("food_hygiene_level"),
        }  # fmt: skip
    return {
        "staff": len(staff), "staff_by_status": count_by(staff, "status"),
        "staff_by_role": count_by(staff, "role"), "employed": len(employed),
        "active": sum(1 for row in staff if row["status"] == "active"),
        "started_in_period": sorted(str(row["code"]) for row in staff
                                     if start <= workforce_day(row, "started_on") <= end),
        "hourly_rate_cents": distribution(int_field(row, "hourly_rate_cents") for row in employed),
        "tenure_days": distribution((end - workforce_day(row, "started_on")).days for row in staff),
        "by_staff": staff_rows,
    }  # fmt: skip


def timesheet_cells(entries: list[Record], staff: dict[str, Record],
                    absence_days: set[tuple[str, str]]) -> dict[str, object]:  # fmt: skip
    live = [row for row in entries if row["status"] != "void"]
    approved = [row for row in live if row["status"] == "approved"]
    paid_by_staff = _paid_by_staff(live)
    day_minutes: dict[tuple[str, str], int] = {}
    for row in live:
        key = (str(row["staff"]), str(row["work_on"]))
        day_minutes[key] = day_minutes.get(key, 0) + paid_minutes(row)
    timesheet_rows: dict[str, object] = {}
    for code in sorted(paid_by_staff):
        own = [row for row in live if str(row["staff"]) == code]
        timesheet_rows[code] = {
            "role": str(staff.get(code, {}).get("role", "unknown")),
            "status": str(staff.get(code, {}).get("status", "unknown")),
            "entries": len(own), "days_worked": len({str(row["work_on"]) for row in own}),
            "paid_minutes": paid_by_staff[code],
            "break_minutes": total_of(own, "break_minutes"),
            "approved_minutes": sum(paid_minutes(r) for r in own if r["status"] == "approved"),
        }  # fmt: skip
    return {
        "entries": len(entries), "entries_by_status": count_by(entries, "status"),
        "live_entries": len(live), "paid_minutes": sum(paid_by_staff.values()),
        "span_minutes": sum(minutes_of_day(row["ends_at"], "ends_at")
                            - minutes_of_day(row["starts_at"], "starts_at") for row in live),
        "break_minutes": total_of(live, "break_minutes"),
        "approved_entries": len(approved),
        "approved_minutes": sum(paid_minutes(row) for row in approved),
        "approved_share_bp": ratio_bp_or_none(len(approved), len(live)),
        "people": len(paid_by_staff), "staff_days": len(day_minutes),
        "paid_minutes_per_staff_day": distribution(day_minutes.values()),
        "long_staff_days": sorted(f"{code}@{day}" for (code, day), minutes in day_minutes.items()
                                  if minutes > 480),
        "entries_on_approved_absence": sorted(
            str(row["code"]) for row in live
            if (str(row["staff"]), str(row["work_on"])) in absence_days),
        "entries_by_left_staff": sorted(
            str(row["code"]) for row in live
            if staff.get(str(row["staff"]), {}).get("status") == "left"),
        "by_staff": timesheet_rows,
        "paid_minutes_by_role": {
            role: sum(paid_by_staff.get(code, 0) for code, person in staff.items()
                      if str(person["role"]) == role)
            for role in sorted({str(person["role"]) for person in staff.values()})
        },
    }  # fmt: skip


def shift_cells(shifts: list[Record], entries: list[Record], staff: dict[str, Record],
                absence_days: set[tuple[str, str]]) -> dict[str, object]:  # fmt: skip
    worked = [row for row in shifts if row["status"] == "worked"]
    code_by_name = {str(row["name"]).casefold(): code for code, row in staff.items()}
    live_entries = [row for row in entries if row["status"] != "void"]
    entry_days = {(str(row["staff"]), str(row["work_on"])) for row in live_entries}
    worked_days = {
        (code_by_name[str(row["staff_name"]).casefold()], str(row["shift_on"]))
        for row in worked
        if str(row["staff_name"]).casefold() in code_by_name
    }
    shift_by_staff: dict[str, int] = {}
    for row in worked:
        code = code_by_name.get(str(row["staff_name"]).casefold())
        if code is not None:
            shift_by_staff[code] = shift_by_staff.get(code, 0) + shift_span_minutes(row)
    paid_by_staff = _paid_by_staff(live_entries)
    shift_rows: dict[str, object] = {}
    for code in sorted(set(shift_by_staff) | set(paid_by_staff)):
        shift_rows[code] = {
            "worked_shift_minutes": shift_by_staff.get(code, 0),
            "timesheet_paid_minutes": paid_by_staff.get(code, 0),
            "variance_minutes": paid_by_staff.get(code, 0) - shift_by_staff.get(code, 0),
        }  # fmt: skip
    unmatched = [row for row in worked if str(row["staff_name"]).casefold() not in code_by_name]
    return {
        "shifts": len(shifts), "shifts_by_status": count_by(shifts, "status"),
        "shifts_by_role": count_by(shifts, "role"),
        "worked_shifts": len(worked),
        "worked_minutes": sum(shift_span_minutes(row) for row in worked),
        "matched_worked_minutes": sum(shift_by_staff.values()),
        "unmatched_worked_shifts": sorted(str(row["code"]) for row in unmatched),
        "unmatched_worked_minutes": sum(shift_span_minutes(row) for row in unmatched),
        "timesheet_variance_minutes": sum(paid_by_staff.values()) - sum(shift_by_staff.values()),
        "worked_shifts_without_timesheet": sorted(
            str(row["code"]) for row in worked
            if str(row["staff_name"]).casefold() in code_by_name
            and (code_by_name[str(row["staff_name"]).casefold()], str(row["shift_on"]))
            not in entry_days),
        "timesheets_without_worked_shift": sorted(
            str(row["code"]) for row in live_entries
            if (str(row["staff"]), str(row["work_on"])) not in worked_days),
        "worked_on_approved_absence": sorted(
            str(row["code"]) for row in worked
            if str(row["staff_name"]).casefold() in code_by_name
            and (code_by_name[str(row["staff_name"]).casefold()], str(row["shift_on"]))
            in absence_days),
        "by_staff": shift_rows,
    }  # fmt: skip


def overtime_cells(claims: list[Record], entries: list[Record], staff: dict[str, Record],
                   absence_days: set[tuple[str, str]],
                   paid_minutes_total: int) -> dict[str, object]:  # fmt: skip
    entry_days = {
        (str(row["staff"]), str(row["work_on"])) for row in entries if row["status"] != "void"
    }

    def claim_pay(row: Record) -> int:
        person = staff.get(str(row["staff"]), {})
        return overtime_pay_cents(row, int_field(person, "hourly_rate_cents"))

    by_status: dict[str, object] = {}
    for status, rows in sorted(grouped_by(claims, "status").items()):
        by_status[status] = {"claims": len(rows), "minutes": total_of(rows, "minutes"),
                             "pay_cents": sum(claim_pay(row) for row in rows)}  # fmt: skip
    approved = [row for row in claims if row["status"] == "approved"]
    rows_by_staff: dict[str, object] = {}
    for code, rows in sorted(grouped_by(approved, "staff").items()):
        rows_by_staff[code] = {"claims": len(rows), "minutes": total_of(rows, "minutes"),
                               "pay_cents": sum(claim_pay(row) for row in rows)}  # fmt: skip
    return {
        "claims": len(claims), "claims_by_status": count_by(claims, "status"),
        "by_status": by_status, "approved_claims": len(approved),
        "approved_minutes": total_of(approved, "minutes"),
        "approved_pay_cents": sum(claim_pay(row) for row in approved),
        "approved_share_of_paid_bp": ratio_bp_or_none(total_of(approved, "minutes"),
                                                      paid_minutes_total),
        "multiplier_bp": distribution(int_field(row, "multiplier_bp") for row in claims),
        "claims_without_timesheet": sorted(
            str(row["code"]) for row in claims if row["status"] == "approved"
            and (str(row["staff"]), str(row["worked_on"])) not in entry_days),
        "claims_on_approved_absence": sorted(
            str(row["code"]) for row in claims
            if (str(row["staff"]), str(row["worked_on"])) in absence_days),
        "by_staff": rows_by_staff,
    }  # fmt: skip


def absence_cells(absences: list[Record], staff: dict[str, Record],
                  start: date, end: date) -> dict[str, object]:  # fmt: skip
    touching = [(row, absence_days_in(row, start, end)) for row in absences]
    touching = [(row, days) for row, days in touching if days > 0]
    approved = [(row, days) for row, days in touching if row["status"] == "approved"]
    by_kind: dict[str, int] = {}
    by_role: dict[str, int] = {}
    by_staff: dict[str, int] = {}
    for row, days in approved:
        by_kind[str(row["kind"])] = by_kind.get(str(row["kind"]), 0) + days
        role = str(staff.get(str(row["staff"]), {}).get("role", "unknown"))
        by_role[role] = by_role.get(role, 0) + days
        by_staff[str(row["staff"])] = by_staff.get(str(row["staff"]), 0) + days
    beside = {
        status: {"absences": len(rows), "clipped_days": sum(days for _row, days in rows)}
        for status in ("requested", "declined", "cancelled")
        if (rows := [(row, days) for row, days in touching if row["status"] == status])
    }
    daily = [
        sum(
            1
            for row, _days in approved
            if workforce_day(row, "starts_on")
            <= start + timedelta(days=offset)
            <= workforce_day(row, "ends_on")
        )
        for offset in range((end - start).days + 1)
    ]
    return {
        "absences_touching": len(touching), "approved_absences": len(approved),
        "approved_days": sum(days for _row, days in approved),
        "people": len(by_staff), "days_by_kind": dict(sorted(by_kind.items())),
        "days_by_role": dict(sorted(by_role.items())),
        "days_by_staff": dict(sorted(by_staff.items())),
        "clipped_days": distribution(days for _row, days in approved),
        "daily_absent": distribution(daily), "peak_absent": max(daily, default=0),
        "beside_by_status": beside,
    }  # fmt: skip
