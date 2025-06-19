"""Labour analytics: shift cost by role, premium, absence, unit cost.

Derivations, stated because the declarations are thin: shift names
a person as text and carries a role but no area, rate, or agency
flag, and its validator refuses spans ending before they start, so
overnight work is split at midnight and no cross-midnight span
exists to price. A worked shift is priced at the hourly rate of the
non-left staff member with that exact name; unmatched names are the
agency/temp proxy, reported unpriced with their minute share, never
costed at a guessed rate. Overtime premium is approved claim pay
(overtime_pay_cents) minus the same minutes at straight rate.
Absence days are approved windows clipped to the period; the
absence share denominator is period shift-days (scheduled, worked,
and absent shifts; cancelled excluded). Production cost divides
priced shift cost plus approved overtime pay by vat batches whose
started_on falls in the period and status is completed; batches
carry no completed_on, so start date is the stated proxy, and
timesheet cost is reported beside, never added, to avoid counting
the same hours twice. Night minutes overlap 22:00-06:00.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_workforce_depth import overtime_pay_cents, paid_minutes
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
)
from creamline.units import date_of, minutes_of_day, period_bounds

NIGHT_WINDOWS = ((0, 360), (1320, 1440))


def shift_span_minutes(row: Record) -> int:
    """Declared span in minutes; overnight shifts split at midnight."""
    return minutes_of_day(row["ends_at"], "ends_at") - minutes_of_day(row["starts_at"], "starts_at")


def staff_rates_by_name(store: Store) -> dict[str, int]:
    """Hourly rate by exact staff name for people who have not left."""
    return {
        str(row["name"]): int(row["hourly_rate_cents"] or 0)
        for row in store.all_records("staff_member")
        if row["status"] != "left"
    }


def _night_minutes(row: Record) -> int:
    start = minutes_of_day(row["starts_at"], "starts_at")
    end = minutes_of_day(row["ends_at"], "ends_at")
    return sum(max(0, min(end, hi) - max(start, lo)) for lo, hi in NIGHT_WINDOWS)


def _priced_minutes(rows: list[Record], rates: dict[str, int]) -> dict[str, int]:
    """Minutes and floored cost per matched name, one floor per person."""
    grouped = grouped_by([r for r in rows if str(r["staff_name"]) in rates], "staff_name")
    return {
        name: sum(shift_span_minutes(r) for r in group) * rates[name] // 60
        for name, group in grouped.items()
    }


def _role_rows(
    shifts: list[Record], rates: dict[str, int], overtime_by_role: dict[str, int]
) -> list[dict[str, object]]:
    worked = [r for r in shifts if r["status"] == "worked"]
    total_worked = sum(shift_span_minutes(r) for r in worked)
    by_role = grouped_by(shifts, "role")
    rows = []
    for role in sorted(by_role):
        role_worked = [r for r in by_role[role] if r["status"] == "worked"]
        minutes = sum(shift_span_minutes(r) for r in role_worked)
        cost = sum(_priced_minutes(role_worked, rates).values())
        rows.append(
            {
                "role": role,
                "worked_shifts": len(role_worked),
                "worked_minutes": minutes,
                "share_bp": ratio_bp_or_none(minutes, total_worked),
                "priced_cost_cents": cost,
                "unpriced_minutes": sum(
                    shift_span_minutes(r) for r in role_worked if str(r["staff_name"]) not in rates
                ),
                "overtime_pay_cents": overtime_by_role.get(role, 0),
                "total_cost_cents": cost + overtime_by_role.get(role, 0),
                "absent_shifts": sum(1 for r in by_role[role] if r["status"] == "absent"),
                "scheduled_shifts": sum(1 for r in by_role[role] if r["status"] == "scheduled"),
            }
        )
    return rows


def _overtime(store: Store, period: str, staff: dict[str, Record]) -> dict[str, object]:
    claims = period_rows(store, "overtime_claim", "worked_on", period, only_statuses=("approved",))
    pending = period_rows(
        store, "overtime_claim", "worked_on", period, only_statuses=("submitted",)
    )

    def rate_of(claim: Record) -> int:
        person = staff.get(str(claim["staff"]))
        return int(person["hourly_rate_cents"] or 0) if person else 0

    pay = sum(overtime_pay_cents(c, rate_of(c)) for c in claims)
    straight = sum(int(c["minutes"] or 0) * rate_of(c) // 60 for c in claims)
    by_role = {
        role: sum(overtime_pay_cents(c, rate_of(c)) for c in rows)
        for role, rows in grouped_by(
            claims, lambda c: str(staff.get(str(c["staff"]), {}).get("role", "unknown"))
        ).items()
    }
    return {
        "approved_claims": len(claims),
        "approved_minutes": sum(int(c["minutes"] or 0) for c in claims),
        "pay_cents": pay,
        "straight_time_cents": straight,
        "premium_cents": pay - straight,
        "premium_bp_of_pay": ratio_bp_or_none(pay - straight, pay),
        "pending_claims": len(pending),
        "pending_minutes": sum(int(c["minutes"] or 0) for c in pending),
        "pay_by_role": by_role,
    }


def _absence(store: Store, start: date, end: date, shift_days: int) -> dict[str, object]:
    clipped: list[tuple[Record, int]] = []
    for row in store.all_records("absence", filters={"status": "approved"}):
        lo = max(date_of(row["starts_on"]) or end, start)
        hi = min(date_of(row["ends_on"]) or start, end)
        if lo <= hi:
            clipped.append((row, (hi - lo).days + 1))
    by_kind: dict[str, int] = {}
    for row, days in clipped:
        by_kind[str(row["kind"])] = by_kind.get(str(row["kind"]), 0) + days
    total = sum(days for _, days in clipped)
    return {
        "approved_absences": len(clipped),
        "absence_days": total,
        "days_by_kind": by_kind,
        "people": len({str(r["staff"]) for r, _ in clipped}),
        "absence_bp_of_shift_days": ratio_bp_or_none(total, shift_days),
        "basis": "approved windows clipped to period; denominator is period "
        "shift-days (scheduled+worked+absent, cancelled excluded)",
    }


def _understaffed(shifts: list[Record]) -> list[dict[str, object]]:
    live = [r for r in shifts if r["status"] in ("scheduled", "worked", "absent")]
    rows = []
    for day, day_shifts in sorted(grouped_by(live, "shift_on").items()):
        counts = count_by(day_shifts, "status")
        worked, absent = counts.get("worked", 0), counts.get("absent", 0)
        if absent or counts.get("scheduled", 0):
            rows.append(
                {
                    "shift_on": day,
                    "rostered": len(day_shifts),
                    "worked": worked,
                    "absent": absent,
                    "still_scheduled": counts.get("scheduled", 0),
                    "fill_bp": ratio_bp_or_none(worked, len(day_shifts)),
                    "roles_absent_without_cover": sorted(
                        {
                            str(r["role"])
                            for r in day_shifts
                            if r["status"] == "absent"
                            and not any(
                                w["status"] == "worked" and w["role"] == r["role"]
                                for w in day_shifts
                            )
                        }
                    ),
                }
            )
    return rows


def labour_cost_report(store: Store, period: str) -> dict[str, object]:
    """Shift, overtime, absence, and unit labour cost for a period."""
    start, end = period_bounds(period)
    rates = staff_rates_by_name(store)
    staff = {str(r["code"]): r for r in store.all_records("staff_member")}
    shifts = period_rows(store, "shift", "shift_on", period)
    worked = [r for r in shifts if r["status"] == "worked"]
    worked_minutes = sum(shift_span_minutes(r) for r in worked)
    priced = _priced_minutes(worked, rates)
    shift_cost = sum(priced.values())
    unpriced = [r for r in worked if str(r["staff_name"]) not in rates]
    unpriced_minutes = sum(shift_span_minutes(r) for r in unpriced)
    overtime = _overtime(store, period, staff)
    total_cost = shift_cost + int(str(overtime["pay_cents"]))
    entries = period_rows(
        store, "timesheet_entry", "work_on", period, only_statuses=("recorded", "approved")
    )
    sheet_minutes = {
        code: sum(paid_minutes(r) for r in group)
        for code, group in grouped_by(entries, "staff").items()
    }
    sheet_cost = sum(
        mins * int(staff[code]["hourly_rate_cents"] or 0) // 60
        for code, mins in sheet_minutes.items()
        if code in staff
    )
    batches = period_rows(store, "vat_batch", "started_on", period, only_statuses=("completed",))
    milk_ml = sum(int(r["milk_volume_ml"] or 0) for r in batches)
    cheese_g = sum(int(r["actual_cheese_grams"] or 0) for r in batches)
    weekend = sum(
        shift_span_minutes(r) for r in worked if (date_of(r["shift_on"]) or start).weekday() >= 5
    )
    night = sum(_night_minutes(r) for r in worked)
    shift_days = sum(1 for r in shifts if r["status"] in ("scheduled", "worked", "absent"))
    return period_report(
        period,
        shifts_by_status=count_by(shifts, "status"),
        worked_minutes=worked_minutes,
        priced_shift_cost_cents=shift_cost,
        by_role=_role_rows(shifts, rates, overtime["pay_by_role"]),  # type: ignore[arg-type]
        agency_proxy={
            "unpriced_names": sorted({str(r["staff_name"]) for r in unpriced}),
            "unpriced_minutes": unpriced_minutes,
            "share_bp": ratio_bp_or_none(unpriced_minutes, worked_minutes),
            "basis": "no agency flag exists; worked names matching no non-left "
            "staff member are the proxy and stay unpriced",
        },
        overtime=overtime,
        absence=_absence(store, start, end, shift_days),
        timesheets={
            "entries": len(entries),
            "paid_minutes": sum(sheet_minutes.values()),
            "cost_cents": sheet_cost,
            "variance_vs_shift_minutes": sum(sheet_minutes.values()) - worked_minutes,
            "basis": "reported beside shift cost, never added to it",
        },
        weekend_minutes=weekend,
        weekend_share_bp=ratio_bp_or_none(weekend, worked_minutes),
        night_minutes=night,
        night_share_bp=ratio_bp_or_none(night, worked_minutes),
        understaffed_dates=_understaffed(shifts),
        production={
            "completed_batches": len(batches),
            "batch_codes": sorted(str(r["code"]) for r in batches),
            "milk_ml": milk_ml,
            "cheese_grams": cheese_g,
            "labour_cost_cents": total_cost,
            "cents_per_batch": total_cost // len(batches) if batches else None,
            "cents_per_1000l_milk": total_cost * 1_000_000 // milk_ml if milk_ml else None,
            "cents_per_kg_cheese": total_cost * 1000 // cheese_g if cheese_g else None,
            "basis": "priced shift cost + approved overtime; batches by "
            "started_on in period (no completed_on field exists)",
        },
        total_labour_cost_cents=total_cost,
        gaps=[
            "shift has no area, rate, or agency flag; role is the only grouping",
            "shift spans may not cross midnight (validator splits overnight work)",
            "vat_batch has no completed_on; period membership uses started_on",
            "absence names staff by code while shift names people as text; "
            "the two cannot be joined person-by-person with certainty",
        ],
    )
