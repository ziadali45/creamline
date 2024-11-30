"""Rota depth: swaps that respect absence, overtime pay, skills, hours.

A swap is only real if the counterpart is actually available that
day. Overtime pay is exact integer arithmetic from the hourly rate.
Competency coverage answers whether every critical skill has enough
competent people before someone goes on leave. Timesheets turn
clock spans into paid minutes with overlap refused at entry.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, minutes_of_day, period_bounds, ratio_bp

REQUIRED_SKILLS = (
    "vat_operation",
    "affinage",
    "forklift",
    "lab_testing",
    "driving",
    "cleaning_validation",
)
MINIMUM_COVER = 2


def _absent_on(store: Store, staff: str, day: str) -> Record | None:
    for absence in store.all_records("absence", filters={"staff": staff, "status": "approved"}):
        if str(absence["starts_on"]) <= day <= str(absence["ends_on"]):
            return absence
    return None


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
    own = str(existing["code"]) if existing else ""
    open_swaps = [
        swap
        for swap in store.all_records(
            "shift_swap", filters={"requester": requester, "status": "requested"}
        )
        if str(swap["shift_on"]) == day
        and str(swap["shift_label"]) == str(values.get("shift_label"))
        and str(swap["code"]) != own
    ]
    if open_swaps and values.get("status") in (None, "requested"):
        raise conflict(
            "swap_duplicate",
            f"{requester!r} already has open swap {open_swaps[0]['code']!r} for {day}",
        )


def _overtime_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    own = str(existing["code"]) if existing else ""
    same_day = [
        claim
        for claim in store.all_records("overtime_claim", filters={"staff": values.get("staff")})
        if str(claim["worked_on"]) == str(values.get("worked_on"))
        and claim["status"] in ("submitted", "approved")
        and str(claim["code"]) != own
    ]
    if same_day:
        raise conflict(
            "overtime_duplicate",
            f"claim {same_day[0]['code']!r} already covers {values.get('worked_on')}",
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
    current = [
        row
        for row in store.all_records(
            "competency", filters={"staff": values.get("staff"), "status": "current"}
        )
        if str(row["skill"]) == str(values.get("skill"))
    ]
    if current:
        raise conflict(
            "competency_duplicate",
            f"{values.get('staff')!r} already holds current {values.get('skill')} "
            f"record {current[0]['code']!r}; supersede it first",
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
    own = str(existing["code"]) if existing else ""
    siblings = store.all_records(
        "timesheet_entry",
        filters={"staff": values.get("staff"), "work_on": values.get("work_on")},
    )
    for other in siblings:
        if str(other["code"]) == own or other["status"] == "void":
            continue
        other_start = minutes_of_day(other["starts_at"], "starts_at")
        other_end = minutes_of_day(other["ends_at"], "ends_at")
        if starts < other_end and other_start < ends:
            raise conflict(
                "timesheet_overlap",
                f"entry {other['code']!r} already covers "
                f"{other['starts_at']}-{other['ends_at']} that day",
            )


register("shift_swap", validate=_swap_validate)
register("overtime_claim", validate=_overtime_validate)
register("competency", validate=_competency_validate)
register("timesheet_entry", validate=_timesheet_validate)


def overtime_report(store: Store, period: str) -> dict[str, object]:
    """Approved overtime minutes and pay per person for a period."""
    start, end = period_bounds(period)
    staff = {str(row["code"]): row for row in store.all_records("staff_member")}
    claims = [
        claim
        for claim in store.all_records("overtime_claim", filters={"status": "approved"})
        if start.isoformat() <= str(claim["worked_on"]) <= end.isoformat()
    ]
    per_person: dict[str, dict[str, int]] = {}
    for claim in claims:
        person = per_person.setdefault(
            str(claim["staff"]), {"claims": 0, "minutes": 0, "pay_cents": 0}
        )
        rate = (
            int(staff[str(claim["staff"])]["hourly_rate_cents"] or 0)
            if str(claim["staff"]) in staff
            else 0
        )
        person["claims"] += 1
        person["minutes"] += int(claim["minutes"] or 0)
        person["pay_cents"] += overtime_pay_cents(claim, rate)
    pending = [
        claim
        for claim in store.all_records("overtime_claim", filters={"status": "submitted"})
        if start.isoformat() <= str(claim["worked_on"]) <= end.isoformat()
    ]
    return {
        "period": period,
        "approved_claims": len(claims),
        "approved_minutes": sum(int(c["minutes"] or 0) for c in claims),
        "approved_pay_cents": sum(p["pay_cents"] for p in per_person.values()),
        "pending_claims": len(pending),
        "pending_minutes": sum(int(c["minutes"] or 0) for c in pending),
        "by_staff": [{"staff": code, **totals} for code, totals in sorted(per_person.items())],
    }


def competency_coverage(store: Store, today: date) -> dict[str, object]:
    """Competent cover per required skill, with expiry pressure."""
    current = [
        row
        for row in store.all_records("competency", filters={"status": "current"})
        if str(row["expires_on"]) >= today.isoformat()
    ]
    horizon = (today + timedelta(days=60)).isoformat()
    skills: list[dict[str, object]] = []
    for skill in REQUIRED_SKILLS:
        holders = [row for row in current if str(row["skill"]) == skill]
        competent = [r for r in holders if r["level"] in ("competent", "trainer")]
        skills.append(
            {
                "skill": skill,
                "competent_count": len(competent),
                "trainer_count": sum(1 for r in holders if r["level"] == "trainer"),
                "trainee_count": sum(1 for r in holders if r["level"] == "trainee"),
                "minimum_cover": MINIMUM_COVER,
                "covered": len(competent) >= MINIMUM_COVER,
                "holders": sorted(str(r["staff"]) for r in competent),
                "expiring_within_60d": sorted(
                    str(r["code"]) for r in holders if str(r["expires_on"]) <= horizon
                ),
            }
        )
    expired = [
        row
        for row in store.all_records("competency", filters={"status": "current"})
        if str(row["expires_on"]) < today.isoformat()
    ]
    return {
        "as_of": today.isoformat(),
        "skills": skills,
        "skills_covered": sum(1 for row in skills if row["covered"]),
        "skills_required": len(REQUIRED_SKILLS),
        "coverage_bp": ratio_bp(sum(1 for row in skills if row["covered"]), len(REQUIRED_SKILLS)),
        "expired_still_current": [pick(r, "code", "staff", "skill", "expires_on") for r in expired],
    }
