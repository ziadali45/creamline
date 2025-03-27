"""Training rules: catalogue, seats, attendance writes the record.

A course title is active once per skill. Sessions deliver only
active courses and enrolments never exceed seats. Marking an
enrolment attended writes the training record in the same
transaction, expiry computed by calendar months from the
session date. Assessment verdicts must match scores. Refresher
plans are struck from lapsing competencies before cover ends.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import require_status, require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import records_by_code
from creamline.units import date_of

REFRESHER_WINDOW_DAYS = 60


def add_months(day: date, months: int) -> date:
    """Calendar-month addition with the day clamped to month end."""
    total = day.year * 12 + (day.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def _course_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("status") not in (None, "active"):
        return
    require_unique(
        store,
        "training_course",
        {"skill": values.get("skill"), "title": values.get("title"), "status": "active"},
        existing,
        "training_course_already_active",
        f"an active {values.get('title')!r} course for {values.get('skill')}",
    )


def _session_validate(store: Store, values: Record, existing: Record | None) -> None:
    course = store.find("training_course", str(values.get("course")))
    if course is not None:
        require_status(
            course, "active", "training_course_not_active", "sessions deliver active courses"
        )


def _session_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "held":
        return
    attended = [
        row
        for row in store.all_records("session_enrolment", filters={"session": record["code"]})
        if row["status"] == "attended"
    ]
    if not attended:
        raise conflict(
            "course_session_no_attendance",
            f"session {record['code']!r} has no attended enrolments; "
            "mark attendance first or cancel the session honestly",
        )


def _enrolment_validate(store: Store, values: Record, existing: Record | None) -> None:
    session = store.find("course_session", str(values.get("session")))
    if session is not None:
        require_status(
            session, "scheduled", "course_session_not_scheduled", "enrol while scheduled"
        )
    require_unique(
        store,
        "session_enrolment",
        {"session": values.get("session"), "staff": values.get("staff")},
        existing,
        "session_enrolment_duplicate",
        f"an enrolment for {values.get('staff')!r} on session {values.get('session')!r}",
        where=lambda row: row["status"] in ("enrolled", "attended"),
    )
    if session is not None and existing is None:
        seated = sum(
            1
            for row in store.all_records(
                "session_enrolment", filters={"session": values.get("session")}
            )
            if row["status"] in ("enrolled", "attended")
        )
        if seated >= int(str(session["capacity"] or 0)):
            raise conflict(
                "course_session_full",
                f"session {session['code']!r} seats {session['capacity']}; "
                f"{seated} already enrolled, book another session",
            )
    staff = store.find("staff_member", str(values.get("staff")))
    if staff is not None and staff["status"] == "left":
        raise conflict(
            "session_enrolment_staff_left",
            f"staff member {staff['code']!r} has left; training seats are for current staff",
        )


def _enrolment_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "attended":
        return
    session = store.get("course_session", str(record["session"]))
    course = store.get("training_course", str(session["course"]))
    session_on = date_of(session["session_on"]) or date.today()
    expires = add_months(session_on, int(str(course["validity_months"] or 0)))
    base = f"train-{record['code']}"
    code, suffix = base, 2
    while store.find("training_record", code) is not None:
        code = f"{base}-{suffix}"
        suffix += 1
    store.create(
        "training_record",
        code,
        {
            "staff": record["staff"],
            "course": course["title"],
            "completed_on": session_on.isoformat(),
            "expires_on": expires.isoformat(),
            "provider": session["trainer"],
        },
        actor,
    )


def _attempt_validate(store: Store, values: Record, existing: Record | None) -> None:
    score = int(str(values.get("score_bp") or 0))
    mark = int(str(values.get("pass_mark_bp") or 7000))
    expected = "pass" if score >= mark else "fail"
    if values.get("result") != expected:
        raise ValidationError(
            "assessment_result_mismatch",
            f"score {score}bp against pass mark {mark}bp is a {expected}, "
            f"not {values.get('result')}",
        )
    require_unique(
        store,
        "assessment_attempt",
        {
            "staff": values.get("staff"),
            "skill": values.get("skill"),
            "attempted_on": values.get("attempted_on"),
            "status": "recorded",
        },
        existing,
        "assessment_attempt_duplicate",
        f"a {values.get('skill')} attempt for {values.get('staff')!r} "
        f"on {values.get('attempted_on')}",
    )


def _plan_validate(store: Store, values: Record, existing: Record | None) -> None:
    require_unique(
        store,
        "refresher_plan",
        {"staff": values.get("staff"), "skill": values.get("skill")},
        existing,
        "refresher_plan_already_live",
        f"a live {values.get('skill')} refresher plan for {values.get('staff')!r}",
        where=lambda row: row["status"] in ("planned", "booked"),
    )
    session_code = values.get("session")
    if session_code:
        session = store.find("course_session", str(session_code))
        if session is not None and str(session["session_on"]) > str(values.get("due_on")):
            raise ValidationError(
                "refresher_session_after_due",
                f"session {session_code!r} runs {session['session_on']}, "
                f"after the refresher due date {values.get('due_on')}",
            )


def build_refresher_plans(store: Store, today: date, actor: str) -> dict[str, object]:
    """Strike refresher plans for competencies lapsing in the window."""
    horizon = today + timedelta(days=REFRESHER_WINDOW_DAYS)
    live = {
        (str(row["staff"]), str(row["skill"]))
        for row in store.all_records("refresher_plan")
        if row["status"] in ("planned", "booked")
    }
    staff_by_code = records_by_code(store, "staff_member")
    created: list[dict[str, object]] = []
    for competency in store.all_records("competency", filters={"status": "current"}):
        expires = date_of(competency["expires_on"])
        if expires is None or expires > horizon:
            continue
        key = (str(competency["staff"]), str(competency["skill"]))
        if key in live:
            continue
        staff = staff_by_code.get(key[0])
        if staff is None or staff["status"] == "left":
            continue
        base = f"refresh-{key[0]}-{key[1]}"
        code, suffix = base, 2
        while store.find("refresher_plan", code) is not None:
            code = f"{base}-{suffix}"
            suffix += 1
        store.create(
            "refresher_plan",
            code,
            {"staff": key[0], "skill": key[1], "due_on": expires.isoformat()},
            actor,
        )
        live.add(key)
        created.append(
            {
                "plan": code,
                "staff": key[0],
                "skill": key[1],
                "due_on": expires.isoformat(),
                "days_left": (expires - today).days,
            }
        )
    created.sort(key=lambda row: str(row["due_on"]))
    return {
        "as_of": today.isoformat(),
        "window_days": REFRESHER_WINDOW_DAYS,
        "plans_created": len(created),
        "plans": created,
    }


register("training_course", validate=_course_validate)
register("course_session", validate=_session_validate, before_transition=_session_before_transition)
register(
    "session_enrolment", validate=_enrolment_validate, after_transition=_enrolment_after_transition
)
register("assessment_attempt", validate=_attempt_validate)
register("refresher_plan", validate=_plan_validate)
