"""Training reports: compliance gaps, session outcomes, pass rates.

Compliance joins active staff against mandatory course skills
from batched scans: a person covers a skill with a current
unexpired competency or an unexpired training record under the
mandatory course title. Session reporting counts enrolment
outcomes for sessions in the period; assessment reporting
averages scores and pass share by skill.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import as_of_report, count_by, period_report, period_rows, records_by_code
from creamline.units import date_of, ratio_bp

EXPIRY_WINDOW_DAYS = 60


def _covers(
    competencies: dict[tuple[str, str], Record],
    records: dict[tuple[str, str], Record],
    staff: str,
    skill: str,
    title: str,
    today: date,
) -> bool:
    competency = competencies.get((staff, skill))
    if competency is not None and str(competency["expires_on"]) >= today.isoformat():
        return True
    record = records.get((staff, title))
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
    records: dict[tuple[str, str], Record] = {}
    for row in store.all_records("training_record"):
        if row["status"] != "recorded":
            continue
        key = (str(row["staff"]), str(row["course"]))
        if key not in records or str(row["completed_on"]) > str(records[key]["completed_on"]):
            records[key] = row
    gaps: list[dict[str, object]] = []
    covered = 0
    for person in sorted(staff_rows, key=lambda row: str(row["code"])):
        for course in mandatory:
            if _covers(
                competencies,
                records,
                str(person["code"]),
                str(course["skill"]),
                str(course["title"]),
                today,
            ):
                covered += 1
            else:
                gaps.append(
                    {
                        "staff": person["code"],
                        "name": person["name"],
                        "skill": course["skill"],
                        "course": course["title"],
                    }
                )
    horizon = (today + timedelta(days=EXPIRY_WINDOW_DAYS)).isoformat()
    expiring = [
        {
            "staff": row["staff"],
            "skill": row["skill"],
            "level": row["level"],
            "expires_on": row["expires_on"],
        }
        for row in competencies.values()
        if today.isoformat() <= str(row["expires_on"]) <= horizon
    ]
    expiring.sort(key=lambda row: str(row["expires_on"]))
    required = len(staff_rows) * len(mandatory)
    return as_of_report(
        today,
        mandatory_courses=len(mandatory),
        active_staff=len(staff_rows),
        required_cover=required,
        covered=covered,
        compliance_bp=ratio_bp(covered, required) if required else 10_000,
        gaps=gaps,
        gap_count=len(gaps),
        competencies_expiring_soon=expiring,
    )


def session_register(store: Store, period: str) -> dict[str, object]:
    """Sessions in a period with enrolment outcomes and fill."""
    sessions = period_rows(store, "course_session", "session_on", period)
    courses = records_by_code(store, "training_course")
    enrolments_by_session: dict[str, list[Record]] = defaultdict(list)
    for row in store.all_records("session_enrolment"):
        enrolments_by_session[str(row["session"])].append(row)
    rows: list[dict[str, object]] = []
    for session in sorted(sessions, key=lambda row: str(row["session_on"])):
        enrolments = enrolments_by_session.get(str(session["code"]), [])
        outcomes = count_by(enrolments, "status")
        capacity = int(str(session["capacity"] or 0))
        seated = outcomes.get("enrolled", 0) + outcomes.get("attended", 0)
        rows.append(
            {
                "session": session["code"],
                "course": courses.get(str(session["course"]), {}).get("title"),
                "session_on": session["session_on"],
                "trainer": session["trainer"],
                "status": session["status"],
                "capacity": capacity,
                "seated": seated,
                "fill_bp": ratio_bp(seated, capacity) if capacity else 0,
                "outcomes": outcomes,
            }
        )
    period_enrolments = [
        row for session in sessions for row in enrolments_by_session.get(str(session["code"]), [])
    ]
    outcomes_total = count_by(period_enrolments, "status")
    attended = outcomes_total.get("attended", 0)
    no_shows = outcomes_total.get("no_show", 0)
    decided = attended + no_shows
    return period_report(
        period,
        sessions=len(rows),
        sessions_by_status=count_by(sessions, "status"),
        attended=attended,
        no_shows=no_shows,
        attendance_bp=ratio_bp(attended, decided) if decided else 0,
        register=rows,
    )


def assessment_report(store: Store, period: str) -> dict[str, object]:
    """Attempts, pass share, and average score by skill."""
    attempts = period_rows(
        store, "assessment_attempt", "attempted_on", period, only_statuses=("recorded",)
    )
    by_skill: dict[str, list[Record]] = defaultdict(list)
    for row in attempts:
        by_skill[str(row["skill"])].append(row)
    skill_rows = []
    for skill, rows in sorted(by_skill.items()):
        passes = sum(1 for row in rows if row["result"] == "pass")
        skill_rows.append(
            {
                "skill": skill,
                "attempts": len(rows),
                "passes": passes,
                "pass_bp": ratio_bp(passes, len(rows)),
                "average_score_bp": sum(int(str(row["score_bp"] or 0)) for row in rows)
                // len(rows),
                "people": len({str(row["staff"]) for row in rows}),
            }
        )
    total_passes = sum(1 for row in attempts if row["result"] == "pass")
    return period_report(
        period,
        attempts=len(attempts),
        passes=total_passes,
        pass_bp=ratio_bp(total_passes, len(attempts)) if attempts else 0,
        by_skill=skill_rows,
    )


def refresher_register(store: Store, today: date) -> dict[str, object]:
    """Live refresher plans by urgency, overdue first."""
    plans = [
        row for row in store.all_records("refresher_plan") if row["status"] in ("planned", "booked")
    ]
    rows = []
    for plan in sorted(plans, key=lambda row: str(row["due_on"])):
        due = date_of(plan["due_on"]) or today
        rows.append(
            {
                "plan": plan["code"],
                "staff": plan["staff"],
                "skill": plan["skill"],
                "due_on": plan["due_on"],
                "status": plan["status"],
                "session": plan.get("session"),
                "days_left": (due - today).days,
                "overdue": due < today,
            }
        )
    return as_of_report(
        today,
        live_plans=len(rows),
        overdue_plans=sum(1 for row in rows if row["overdue"]),
        unbooked_plans=sum(1 for row in rows if row["status"] == "planned"),
        plans=rows,
    )
