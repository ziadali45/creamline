"""Rota depth: swaps that respect absence, overtime pay, skills, hours.

A swap is only real if the counterpart is actually available that
day. Overtime pay is exact integer arithmetic from the hourly rate.
Competency coverage answers whether every critical skill has enough
competent people before someone goes on leave. Timesheets turn
clock spans into paid minutes with overlap refused at entry.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.domain_workforce_analytics import competent_holders, current_competencies
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.specs_workforce import SKILLS
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    due_within,
    grouped_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
    sum_by,
)
from creamline.units import date_of, minutes_of_day, ratio_bp

REQUIRED_SKILLS = SKILLS
MINIMUM_COVER = 2


def _absent_on(store: Store, staff: str, day: str) -> Record | None:
    return next(
        (
            absence
            for absence in store.all_records(
                "absence", filters={"staff": staff, "status": "approved"}
            )
            if str(absence["starts_on"]) <= day <= str(absence["ends_on"])
        ),
        None,
    )


def _swap_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    requester, counterpart = str(values.get("requester")), str(values.get("counterpart"))
    if requester == counterpart:
        raise ValidationError("swap_with_self", "a shift swap needs two different people")
    day = str(values.get("shift_on"))
    absence = _absent_on(store, counterpart, day)
    if absence is not None:
        raise conflict(
            "swap_counterpart_absent",
            f"{counterpart!r} is on approved absence {absence['code']!r} on {day}",
        )
    rival = store.first_rival(
        "shift_swap",
        {"requester": requester, "status": "requested"},
        existing=existing,
        where=lambda swap: (
            str(swap["shift_on"]) == day
            and str(swap["shift_label"]) == str(values.get("shift_label"))
        ),
    )
    if rival is not None and values.get("status") in (None, "requested"):
        raise conflict(
            "swap_duplicate", f"{requester!r} already has open swap {rival['code']!r} for {day}"
        )


def _overtime_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    rival = store.first_rival(
        "overtime_claim",
        {"staff": values.get("staff")},
        existing=existing,
        where=lambda claim: (
            str(claim["worked_on"]) == str(values.get("worked_on"))
            and claim["status"] in ("submitted", "approved")
        ),
    )
    if rival is not None:
        raise conflict(
            "overtime_duplicate",
            f"claim {rival['code']!r} already covers {values.get('worked_on')}",
        )
    staff = store.get("staff_member", str(values.get("staff")))
    if staff["status"] == "left":
        raise conflict("overtime_left_staff", f"{staff['code']!r} has left; settle via payroll")


def overtime_pay_cents(claim: Record, hourly_rate_cents: int) -> int:
    """Minutes at the hourly rate scaled by the multiplier, floored.

    ``minutes * rate * multiplier_bp / (60 * 10000)`` in integers,
    so a 90-minute claim at 2000 cents/hour and time-and-a-half is
    exactly 4500 cents with no float anywhere near payroll.
    """
    minutes = int(claim["minutes"] or 0)
    multiplier = int(claim["multiplier_bp"] or 10000)
    return minutes * hourly_rate_cents * multiplier // 600_000


def _competency_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    assessed, expires = date_of(values.get("assessed_on")), date_of(values.get("expires_on"))
    if assessed and expires and expires <= assessed:
        raise ValidationError(
            "competency_window", f"competency expires {expires} no later than assessed {assessed}"
        )
    if existing is not None:
        return
    rival = store.first_rival(
        "competency",
        {"staff": values.get("staff"), "status": "current"},
        where=lambda row: str(row["skill"]) == str(values.get("skill")),
    )
    if rival is not None:
        raise conflict(
            "competency_duplicate",
            f"{values.get('staff')!r} already holds current {values.get('skill')} "
            f"record {rival['code']!r}; supersede it first",
        )


def paid_minutes(entry: Record) -> int:
    span = minutes_of_day(entry["ends_at"], "ends_at") - minutes_of_day(
        entry["starts_at"], "starts_at"
    )
    return span - int(entry["break_minutes"] or 0)


def _timesheet_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    starts = minutes_of_day(values.get("starts_at"), "starts_at")
    ends = minutes_of_day(values.get("ends_at"), "ends_at")
    if ends <= starts:
        raise ValidationError(
            "timesheet_window",
            f"clock-out {values.get('ends_at')} is not after clock-in {values.get('starts_at')}",
        )
    if ends - starts > 16 * 60:
        raise ValidationError(
            "timesheet_too_long", f"span of {ends - starts} minutes exceeds a 16-hour day"
        )
    if int(values.get("break_minutes") or 0) >= ends - starts:
        raise ValidationError("timesheet_break", "the unpaid break must fit inside the worked span")
    rival = store.first_rival(
        "timesheet_entry",
        {"staff": values.get("staff"), "work_on": values.get("work_on")},
        existing=existing,
        where=lambda other: (
            other["status"] != "void"
            and starts < minutes_of_day(other["ends_at"], "ends_at")
            and minutes_of_day(other["starts_at"], "starts_at") < ends
        ),
    )
    if rival is not None:
        raise conflict(
            "timesheet_overlap",
            f"entry {rival['code']!r} already covers "
            f"{rival['starts_at']}-{rival['ends_at']} that day",
        )


register("shift_swap", validate=_swap_validate)
register("overtime_claim", validate=_overtime_validate)
register("competency", validate=_competency_validate)
register("timesheet_entry", validate=_timesheet_validate)


def overtime_report(store: Store, period: str) -> dict[str, object]:
    """Approved overtime minutes and pay per person for a period."""
    staff = records_by_code(store, "staff_member")
    claims = period_rows(store, "overtime_claim", "worked_on", period, only_statuses=("approved",))

    def rate_of(claim: Record) -> int:
        person = staff.get(str(claim["staff"]))
        return int(person["hourly_rate_cents"] or 0) if person else 0

    counts, minutes = count_by(claims, "staff"), sum_by(claims, "staff", "minutes")
    pay = {
        code: sum(overtime_pay_cents(c, rate_of(c)) for c in rows)
        for code, rows in grouped_by(claims, "staff").items()
    }
    per_person = {
        code: {"claims": counts[code], "minutes": minutes[code], "pay_cents": pay[code]}
        for code in counts
    }
    pending = period_rows(
        store, "overtime_claim", "worked_on", period, only_statuses=("submitted",)
    )
    overtime_report_figures: dict[str, object] = {
        "approved_claims": len(claims),
        "approved_minutes": sum(int(c["minutes"] or 0) for c in claims),
        "approved_pay_cents": sum(p["pay_cents"] for p in per_person.values()),
        "pending_claims": len(pending),
        "pending_minutes": sum(int(c["minutes"] or 0) for c in pending),
        "by_staff": [{"staff": code, **totals} for code, totals in sorted(per_person.items())],
    }
    return period_report(period, **overtime_report_figures)


def _skill_cover(skill: str, holders: list[Record], today: date) -> dict[str, object]:
    competent = competent_holders(holders)
    return {
        "skill": skill,
        "competent_count": len(competent),
        "trainer_count": count_where(holders, "level", "trainer"),
        "trainee_count": count_where(holders, "level", "trainee"),
        "minimum_cover": MINIMUM_COVER,
        "covered": len(competent) >= MINIMUM_COVER,
        "holders": sorted(str(r["staff"]) for r in competent),
        "expiring_within_60d": sorted(
            str(r["code"])
            for r in due_within(holders, "expires_on", today, 60, include_overdue=True)
        ),
    }


def competency_coverage(store: Store, today: date) -> dict[str, object]:
    """Competent cover per required skill, with expiry pressure."""
    by_skill = grouped_by(current_competencies(store, today), "skill")
    skills = [_skill_cover(skill, by_skill.get(skill, []), today) for skill in REQUIRED_SKILLS]
    expired = [
        row
        for row in store.all_records("competency", filters={"status": "current"})
        if str(row["expires_on"]) < today.isoformat()
    ]
    covered = sum(1 for row in skills if row["covered"])
    competency_coverage_figures: dict[str, object] = {
        "skills": skills,
        "skills_covered": covered,
        "skills_required": len(REQUIRED_SKILLS),
        "coverage_bp": ratio_bp(covered, len(REQUIRED_SKILLS)),
        "expired_still_current": [pick(r, "code", "staff", "skill", "expires_on") for r in expired],
    }
    return as_of_report(today, **competency_coverage_figures)
