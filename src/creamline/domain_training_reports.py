"""Training reports: compliance gaps, session outcomes, pass rates.

Compliance joins active staff against mandatory course skills
from batched scans: a person covers a skill with a current
unexpired competency or an unexpired training record under the
mandatory course title. Session reporting counts enrolment
outcomes for sessions in the period; assessment reporting
averages scores and pass share by skill.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    distinct_of,
    due_within,
    grouped_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
)
from creamline.units import date_of, ratio_bp

EXPIRY_WINDOW_DAYS = 60


def _covers(
    competencies: dict[tuple[str, str], Record],
    records: dict[str, Record],
    staff: str,
    skill: str,
    title: str,
    today: date,
) -> bool:
    competency = competencies.get((staff, skill))
    if competency is not None and str(competency["expires_on"]) >= today.isoformat():
        return True
    record = records.get(f"{staff}|{title}")
    return record is not None and str(record.get("expires_on") or "9999-12-31") >= today.isoformat()


def training_compliance(store: Store, today: date) -> dict[str, object]:
    """Mandatory-skill gaps and near-expiry cover for active staff."""
    mandatory = [
        row
        for row in store.all_records("training_course")
        if row["status"] == "active" and int(str(row["mandatory"] or 0))
    ]
    staff_rows = [row for row in store.all_records("staff_member") if row["status"] == "active"]
    competencies = {
        (str(row["staff"]), str(row["skill"])): row
        for row in store.all_records("competency", filters={"status": "current"})
    }
    records = {
        key: max(rows, key=lambda r: str(r["completed_on"]))
        for key, rows in grouped_by(
            [r for r in store.all_records("training_record") if r["status"] == "recorded"],
            lambda r: f"{r['staff']}|{r['course']}",
        ).items()
    }
    pairs = [
        (person, course)
        for person in sorted(staff_rows, key=lambda row: str(row["code"]))
        for course in mandatory
    ]
    gaps = [
        {
            "staff": person["code"],
            "name": person["name"],
            "skill": course["skill"],
            "course": course["title"],
        }
        for person, course in pairs
        if not _covers(
            competencies,
            records,
            str(person["code"]),
            str(course["skill"]),
            str(course["title"]),
            today,
        )
    ]
    covered = len(pairs) - len(gaps)
    expiring = [
        pick(row, "staff", "skill", "level", "expires_on")
        for row in due_within(competencies.values(), "expires_on", today, EXPIRY_WINDOW_DAYS)
    ]
    expiring.sort(key=lambda row: str(row["expires_on"]))
    required = len(staff_rows) * len(mandatory)
    training_compliance_figures: dict[str, object] = {
        "mandatory_courses": len(mandatory),
        "active_staff": len(staff_rows),
        "required_cover": required,
        "covered": covered,
        "compliance_bp": ratio_bp(covered, required) if required else 10_000,
        "gaps": gaps,
        "gap_count": len(gaps),
        "competencies_expiring_soon": expiring,
    }
    return as_of_report(today, **training_compliance_figures)


def _session_row(row: Record, course_title: object, enrolments: list[Record]) -> dict[str, object]:
    outcomes = count_by(enrolments, "status")
    capacity = int(str(row["capacity"] or 0))
    seated = outcomes.get("enrolled", 0) + outcomes.get("attended", 0)
    return {
        "session": row["code"],
        "course": course_title,
        **pick(row, "session_on", "trainer", "status"),
        "capacity": capacity,
        "seated": seated,
        "fill_bp": ratio_bp(seated, capacity) if capacity else 0,
        "outcomes": outcomes,
    }


def session_register(store: Store, period: str) -> dict[str, object]:
    """Sessions in a period with enrolment outcomes and fill."""
    sessions = period_rows(store, "course_session", "session_on", period)
    courses = records_by_code(store, "training_course")
    enrolments_by_session = grouped_by(store.all_records("session_enrolment"), "session")
    rows = [
        _session_row(
            session,
            courses.get(str(session["course"]), {}).get("title"),
            enrolments_by_session.get(str(session["code"]), []),
        )
        for session in sorted(sessions, key=lambda row: str(row["session_on"]))
    ]
    period_enrolments = [
        row for session in sessions for row in enrolments_by_session.get(str(session["code"]), [])
    ]
    outcomes_total = count_by(period_enrolments, "status")
    attended = outcomes_total.get("attended", 0)
    no_shows = outcomes_total.get("no_show", 0)
    decided = attended + no_shows
    session_register_figures: dict[str, object] = {
        "sessions": len(rows),
        "sessions_by_status": count_by(sessions, "status"),
        "attended": attended,
        "no_shows": no_shows,
        "attendance_bp": ratio_bp(attended, decided) if decided else 0,
        "register": rows,
    }
    return period_report(period, **session_register_figures)


def _skill_row(skill: str, attempts: list[Record]) -> dict[str, object]:
    passes = count_where(attempts, "result", "pass")
    return {
        "skill": skill,
        "attempts": len(attempts),
        "passes": passes,
        "pass_bp": ratio_bp(passes, len(attempts)),
        "average_score_bp": sum(int(str(row["score_bp"] or 0)) for row in attempts)
        // len(attempts),
        "people": distinct_of(attempts, "staff"),
    }


def assessment_report(store: Store, period: str) -> dict[str, object]:
    """Attempts, pass share, and average score by skill."""
    attempts = period_rows(
        store, "assessment_attempt", "attempted_on", period, only_statuses=("recorded",)
    )
    by_skill = grouped_by(attempts, "skill")
    skill_rows = [_skill_row(skill, rows) for skill, rows in sorted(by_skill.items())]
    total_passes = count_where(attempts, "result", "pass")
    assessment_report_figures: dict[str, object] = {
        "attempts": len(attempts),
        "passes": total_passes,
        "pass_bp": ratio_bp(total_passes, len(attempts)) if attempts else 0,
        "by_skill": skill_rows,
    }
    return period_report(period, **assessment_report_figures)


def _refresher_row(plan: Record, today: date) -> dict[str, object]:
    due = date_of(plan["due_on"]) or today
    return {
        "plan": plan["code"],
        **pick(plan, "staff", "skill", "due_on", "status"),
        "session": plan.get("session"),
        "days_left": (due - today).days,
        "overdue": due < today,
    }


def refresher_register(store: Store, today: date) -> dict[str, object]:
    """Live refresher plans by urgency, overdue first."""
    plans = [
        row for row in store.all_records("refresher_plan") if row["status"] in ("planned", "booked")
    ]
    rows = [
        _refresher_row(plan, today) for plan in sorted(plans, key=lambda row: str(row["due_on"]))
    ]
    refresher_register_figures: dict[str, object] = {
        "live_plans": len(rows),
        "overdue_plans": sum(1 for row in rows if row["overdue"]),
        "unbooked_plans": count_where(rows, "status", "planned"),
        "plans": rows,
    }
    return as_of_report(today, **refresher_register_figures)
