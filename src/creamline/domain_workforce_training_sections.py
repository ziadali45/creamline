"""Training, assessment, refresher, and competency cells."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_workforce_sections import workforce_day
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import int_field


def _mandatory_courses(courses: list[Record]) -> list[Record]:
    return [course for course in courses
            if course["status"] == "active" and int_field(course, "mandatory")]  # fmt: skip


def training_cells(courses: list[Record], sessions: list[Record], enrolments: list[Record],
                   records: list[Record], staff: dict[str, Record],
                   start: date, end: date) -> dict[str, object]:  # fmt: skip
    period_sessions = [row for row in sessions if start <= workforce_day(row, "session_on") <= end]
    session_codes = {str(row["code"]) for row in period_sessions}
    period_enrolments = [row for row in enrolments if str(row["session"]) in session_codes]
    enrolments_by_session = grouped_by(period_enrolments, "session")
    courses_by_code = {str(row["code"]): row for row in courses}
    session_rows: dict[str, object] = {}
    for row in sorted(period_sessions, key=lambda item: str(item["code"])):
        own = enrolments_by_session.get(str(row["code"]), [])
        outcomes = count_by(own, "status")
        seated = outcomes.get("enrolled", 0) + outcomes.get("attended", 0)
        course = courses_by_code.get(str(row["course"]), {})
        session_rows[str(row["code"])] = {
            "course": str(row["course"]), "title": course.get("title"),
            "skill": course.get("skill"), "session_on": str(row["session_on"]),
            "trainer": str(row["trainer"]), "status": str(row["status"]),
            "capacity": int_field(row, "capacity"), "seated": seated,
            "fill_bp": ratio_bp_or_none(seated, int_field(row, "capacity")),
            "outcomes": outcomes,
            "duration_minutes": int_field(course, "duration_minutes"),
        }  # fmt: skip
    attended = [row for row in period_enrolments if row["status"] == "attended"]
    no_shows = [row for row in period_enrolments if row["status"] == "no_show"]
    completed = [
        row
        for row in records
        if row["status"] == "recorded" and start <= workforce_day(row, "completed_on") <= end
    ]
    expiring = [
        row
        for row in records
        if row["status"] == "recorded"
        and row.get("expires_on")
        and start <= workforce_day(row, "expires_on") <= end
    ]
    expired = [
        row
        for row in records
        if row["status"] == "recorded"
        and row.get("expires_on")
        and workforce_day(row, "expires_on") < end
    ]
    mandatory = _mandatory_courses(courses)
    employed = [row for row in staff.values() if row["status"] in ("active", "on_leave")]
    return {
        "courses": len(courses), "courses_by_status": count_by(courses, "status"),
        "mandatory_courses": sorted(str(row["code"]) for row in mandatory),
        "mandatory_skills": sorted({str(row["skill"]) for row in mandatory}),
        "sessions": len(period_sessions), "sessions_by_status": count_by(period_sessions, "status"),
        "capacity": total_of(period_sessions, "capacity"),
        "enrolments": len(period_enrolments),
        "enrolments_by_status": count_by(period_enrolments, "status"),
        "attended": len(attended), "no_shows": len(no_shows),
        "attendance_bp": ratio_bp_or_none(len(attended), len(attended) + len(no_shows)),
        "attended_minutes": sum(
            int_field(courses_by_code.get(
                str(next((s["course"] for s in period_sessions
                          if str(s["code"]) == str(row["session"])), "")), {}),
                "duration_minutes") for row in attended),
        "records_completed": len(completed),
        "records_completed_by_course": count_by(completed, "course"),
        "records_expiring_in_period": sorted(str(row["code"]) for row in expiring),
        "records_expired_at_period_end": sorted(str(row["code"]) for row in expired),
        "mandatory_required_cover": len(employed) * len(mandatory),
        "by_session": session_rows,
    }  # fmt: skip


def assessment_cells(attempts: list[Record], start: date, end: date) -> dict[str, object]:
    period_attempts = [
        row
        for row in attempts
        if row["status"] == "recorded" and start <= workforce_day(row, "attempted_on") <= end
    ]
    passes = [row for row in period_attempts if row["result"] == "pass"]
    by_skill: dict[str, object] = {}
    for skill, rows in sorted(grouped_by(period_attempts, "skill").items()):
        skill_passes = sum(1 for row in rows if row["result"] == "pass")
        by_skill[skill] = {
            "attempts": len(rows), "passes": skill_passes,
            "pass_bp": ratio_bp_or_none(skill_passes, len(rows)),
            "score_bp": distribution(int_field(row, "score_bp") for row in rows),
            "people": len({str(row["staff"]) for row in rows}),
            "margin_bp": distribution(int_field(row, "score_bp") - int_field(row, "pass_mark_bp")
                                       for row in rows),
        }  # fmt: skip
    latest: dict[tuple[str, str], Record] = {}
    for row in sorted(
        period_attempts, key=lambda item: (str(item["attempted_on"]), str(item["code"]))
    ):
        latest[(str(row["staff"]), str(row["skill"]))] = row
    return {
        "attempts": len(period_attempts), "passes": len(passes),
        "fails": len(period_attempts) - len(passes),
        "pass_bp": ratio_bp_or_none(len(passes), len(period_attempts)),
        "score_bp": distribution(int_field(row, "score_bp") for row in period_attempts),
        "people": len({str(row["staff"]) for row in period_attempts}),
        "latest_attempts": len(latest),
        "latest_pass_bp": ratio_bp_or_none(
            sum(1 for row in latest.values() if row["result"] == "pass"), len(latest)),
        "by_skill": by_skill,
    }  # fmt: skip


def refresher_cells(plans: list[Record], start: date, end: date) -> dict[str, object]:
    due = [row for row in plans if start <= workforce_day(row, "due_on") <= end]
    live_due = [row for row in due if row["status"] in ("planned", "booked")]
    plan_rows: dict[str, object] = {}
    for row in sorted(due, key=lambda item: str(item["code"])):
        plan_rows[str(row["code"])] = {
            "staff": str(row["staff"]), "skill": str(row["skill"]),
            "due_on": str(row["due_on"]), "status": str(row["status"]),
            "session": row.get("session"),
            "days_left_at_period_end": (workforce_day(row, "due_on") - end).days,
        }  # fmt: skip
    return {
        "plans_due": len(due), "plans_by_status": count_by(due, "status"),
        "plans_by_skill": count_by(due, "skill"),
        "completed": sum(1 for row in due if row["status"] == "completed"),
        "completion_bp": ratio_bp_or_none(
            sum(1 for row in due if row["status"] == "completed"), len(due)),
        "live_overdue_at_period_end": sorted(str(row["code"]) for row in live_due),
        "booked_with_session": sorted(str(row["code"]) for row in due
                                      if row["status"] == "booked" and row.get("session")),
        "by_plan": plan_rows,
    }  # fmt: skip


def competency_cells(competencies: list[Record], courses: list[Record], records: list[Record],
                     staff: dict[str, Record], start: date,
                     end: date) -> dict[str, object]:  # fmt: skip
    current = [row for row in competencies if row["status"] == "current"]
    unexpired = [row for row in current if workforce_day(row, "expires_on") >= end]
    holders = [row for row in unexpired if row["level"] in ("competent", "trainer")]
    mandatory = _mandatory_courses(courses)
    employed = [row for row in staff.values() if row["status"] in ("active", "on_leave")]
    held = {(str(row["staff"]), str(row["skill"])) for row in holders}
    recorded = {
        (str(row["staff"]), str(row["course"]))
        for row in records
        if row["status"] == "recorded"
        and (not row.get("expires_on") or workforce_day(row, "expires_on") >= end)
    }
    gaps: list[str] = []
    covered = 0
    for person in employed:
        for course in mandatory:
            if (str(person["code"]), str(course["skill"])) in held or (
                str(person["code"]),
                str(course["title"]),
            ) in recorded:
                covered += 1
            else:
                gaps.append(f"{person['code']}|{course['skill']}")
    required = len(employed) * len(mandatory)
    by_skill: dict[str, object] = {}
    for skill, rows in sorted(grouped_by(current, "skill").items()):
        skill_holders = [row for row in holders if str(row["skill"]) == skill]
        by_skill[skill] = {
            "current": len(rows), "holders": sorted(str(row["staff"]) for row in skill_holders),
            "holder_count": len(skill_holders),
            "trainers": sum(1 for row in skill_holders if row["level"] == "trainer"),
            "trainees": sum(1 for row in rows if row["level"] == "trainee"),
            "expired_at_period_end": sorted(
                str(row["code"]) for row in rows if workforce_day(row, "expires_on") < end),
        }  # fmt: skip
    return {
        "competencies": len(competencies),
        "competencies_by_status": count_by(competencies, "status"),
        "current": len(current), "unexpired_at_period_end": len(unexpired),
        "holders": len(holders),
        "assessed_in_period": sorted(str(row["code"]) for row in competencies
                                     if start <= workforce_day(row, "assessed_on") <= end),
        "expiring_in_period": sorted(str(row["code"]) for row in current
                                     if start <= workforce_day(row, "expires_on") <= end),
        "expired_at_period_end": sorted(str(row["code"]) for row in current
                                        if workforce_day(row, "expires_on") < end),
        "mandatory_required_cover": required, "mandatory_covered": covered,
        "mandatory_compliance_bp": ratio_bp_or_none(covered, required),
        "mandatory_gaps": sorted(gaps), "by_skill": by_skill,
    }  # fmt: skip
