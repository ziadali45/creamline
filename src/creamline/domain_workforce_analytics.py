"""Workforce competency analytics: role cover, fragility, training pace.

Derivations, stated because the declarations carry no requirement
table: competency names a skill and a person, never a role or area,
so a role's required skills are the distinct skills ever recorded
(current, superseded, or revoked) for employed staff of that role,
and cover joins competency -> staff_member for the role. Employed
means active or on leave; people who left hold no cover. A holder
is competent or trainer level, status current, unexpired on the
day. Training due in the last 90 days means refresher plans due in
that window (cancelled excluded); a plan has no completion date,
so completion is its completed status, and overdue age is measured
on live plans due before today. Refresher-interval compliance
compares each current competency's assessed->expires span against
the longest validity_months among active courses for its skill;
skills with no active course are named unjudged, never assumed.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_training import add_months
from creamline.specs_workforce import SKILLS
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    ordered_by,
    pick,
    ratio_bp_or_none,
    share_of,
)
from creamline.units import date_of

COMPETENT_LEVELS = ("competent", "trainer")


def employed_staff(store: Store) -> dict[str, Record]:
    """Staff who still hold cover: active or on leave, keyed by code."""
    return {
        str(row["code"]): row
        for row in store.all_records("staff_member")
        if row["status"] in ("active", "on_leave")
    }


def current_competencies(store: Store, today: date) -> list[Record]:
    """Status-current, unexpired competency rows as of the day."""
    return [
        row
        for row in store.all_records("competency", filters={"status": "current"})
        if str(row["expires_on"]) >= today.isoformat()
    ]


def competent_holders(workforce_rows: list[Record]) -> list[Record]:
    """Rows at competent or trainer level; trainees hold no cover."""
    return [row for row in workforce_rows if row["level"] in COMPETENT_LEVELS]


def _expiry_row(row: Record, staff: dict[str, Record], today: date) -> dict[str, object]:
    expires = date_of(row["expires_on"]) or today
    person = staff.get(str(row["staff"]), {})
    return {
        **pick(row, "code", "staff", "skill", "level", "expires_on"),
        "role": person.get("role"),
        "days_left": (expires - today).days,
    }


def _role_skill_rows(
    staff: dict[str, Record], required: dict[str, set[str]], holders: list[Record]
) -> list[dict[str, object]]:
    by_role = grouped_by(list(staff.values()), "role")
    workforce_held = grouped_by(
        holders, lambda row: f"{staff[str(row['staff'])]['role']}|{row['skill']}"
    )
    return [
        {
            "role": role,
            "skill": skill,
            "staff_in_role": len(by_role.get(role, [])),
            "holders": sorted(str(r["staff"]) for r in workforce_held.get(f"{role}|{skill}", [])),
            "holder_count": len(workforce_held.get(f"{role}|{skill}", [])),
            "coverage_bp": ratio_bp_or_none(
                distinct_of(workforce_held.get(f"{role}|{skill}", []), "staff"),
                len(by_role.get(role, [])),
            ),
        }
        for role in sorted(required)
        for skill in sorted(required[role])
    ]


def _skill_rows(
    holders: list[Record], current: list[Record], employed: int
) -> list[dict[str, object]]:
    workforce_held, all_current = grouped_by(holders, "skill"), grouped_by(current, "skill")
    return [
        {
            "skill": skill,
            "holders": sorted(str(r["staff"]) for r in workforce_held.get(skill, [])),
            "holder_count": len(workforce_held.get(skill, [])),
            "trainer_count": count_where(workforce_held.get(skill, []), "level", "trainer"),
            "trainee_count": count_where(all_current.get(skill, []), "level", "trainee"),
            "coverage_bp": ratio_bp_or_none(
                distinct_of(workforce_held.get(skill, []), "staff"), employed
            ),
            "single_point_of_failure": len(workforce_held.get(skill, [])) == 1,
        }
        for skill in SKILLS
    ]


def _training_pace(store: Store, today: date) -> dict[str, object]:
    window_start = today - timedelta(days=89)
    plans = [r for r in store.all_records("refresher_plan") if r["status"] != "cancelled"]
    due = [r for r in plans if window_start.isoformat() <= str(r["due_on"]) <= today.isoformat()]
    completed = [r for r in due if r["status"] == "completed"]
    overdue = [
        (today - (date_of(r["due_on"]) or today)).days
        for r in plans
        if r["status"] in ("planned", "booked") and str(r["due_on"]) < today.isoformat()
    ]
    records = [
        r
        for r in store.all_records("training_record", filters={"status": "recorded"})
        if window_start.isoformat() <= str(r["completed_on"]) <= today.isoformat()
    ]
    return {
        "window_days": 90,
        "due": len(due),
        "completed": len(completed),
        "completion_bp": share_of(completed, due),
        "due_by_skill": count_by(due, "skill"),
        "completed_by_skill": count_by(completed, "skill"),
        "overdue_live_plans": len(overdue),
        "overdue_days": distribution(overdue),
        "training_records_completed": len(records),
        "basis": "due = refresher plans due in window, cancelled excluded; "
        "plans carry no completion date, so completed is status only",
    }


def _assessment_rows(store: Store, today: date) -> dict[str, object]:
    start = (today - timedelta(days=364)).isoformat()
    attempts = [
        r
        for r in store.all_records("assessment_attempt", filters={"status": "recorded"})
        if start <= str(r["attempted_on"]) <= today.isoformat()
    ]
    by_skill = grouped_by(attempts, "skill")
    workforce_latest = {
        key: max(workforce_rows, key=lambda r: str(r["attempted_on"]))
        for key, workforce_rows in grouped_by(
            attempts, lambda r: f"{r['staff']}|{r['skill']}"
        ).items()
    }
    latest_by_skill = grouped_by(list(workforce_latest.values()), "skill")
    workforce_rows = [
        {
            "skill": skill,
            "attempts": len(by_skill.get(skill, [])),
            "people": distinct_of(by_skill.get(skill, []), "staff"),
            "pass_bp": ratio_bp_or_none(
                count_where(by_skill.get(skill, []), "result", "pass"),
                len(by_skill.get(skill, [])),
            ),
            "mean_score_bp": (
                sum(int(str(r["score_bp"] or 0)) for r in by_skill[skill]) // len(by_skill[skill])
                if by_skill.get(skill)
                else None
            ),
            "latest_attempt_pass_bp": ratio_bp_or_none(
                count_where(latest_by_skill.get(skill, []), "result", "pass"),
                len(latest_by_skill.get(skill, [])),
            ),
        }
        for skill in SKILLS
    ]
    return {"window_days": 365, "attempts": len(attempts), "by_skill": workforce_rows}


def _interval_compliance(
    store: Store, current: list[Record], expiring_soon: list[Record], today: date
) -> dict[str, object]:
    validity = {
        skill: max(int(str(c["validity_months"] or 0)) for c in courses)
        for skill, courses in grouped_by(
            store.all_records("training_course", filters={"status": "active"}), "skill"
        ).items()
    }
    judged = [r for r in current if str(r["skill"]) in validity]
    within = [
        r
        for r in judged
        if str(r["expires_on"])
        <= add_months(date_of(r["assessed_on"]) or today, validity[str(r["skill"])]).isoformat()
    ]
    live_plans = {
        (str(r["staff"]), str(r["skill"]))
        for r in store.all_records("refresher_plan")
        if r["status"] in ("planned", "booked")
    }
    planned = [r for r in expiring_soon if (str(r["staff"]), str(r["skill"])) in live_plans]
    return {
        "judged": len(judged),
        "within_course_validity": len(within),
        "compliance_bp": share_of(within, judged),
        "skills_without_active_course": sorted(set(SKILLS) - set(validity)),
        "validity_months_by_skill": validity,
        "expiring_within_90d": len(expiring_soon),
        "expiring_with_live_refresher_plan": len(planned),
        "refresher_plan_coverage_bp": share_of(planned, expiring_soon),
    }


def competency_coverage_report(store: Store, today: date) -> dict[str, object]:
    """Role/skill cover, fragility, expiry pressure, and training pace."""
    staff = employed_staff(store)
    current = [r for r in current_competencies(store, today) if str(r["staff"]) in staff]
    holders = competent_holders(current)
    required = {
        role: {str(r["skill"]) for r in workforce_rows}
        for role, workforce_rows in grouped_by(
            [r for r in store.all_records("competency") if str(r["staff"]) in staff],
            lambda r: str(staff[str(r["staff"])]["role"]),
        ).items()
    }
    skills = _skill_rows(holders, current, len(staff))
    expiring = ordered_by((_expiry_row(r, staff, today) for r in current), "expires_on")
    soon = [r for r in current if (date_of(r["expires_on"]) or today) <= today + timedelta(90)]
    lapsed = [
        {**row, "days_lapsed": -int(str(row["days_left"]))}
        for row in (
            _expiry_row(r, staff, today)
            for r in store.all_records("competency", filters={"status": "current"})
            if str(r["expires_on"]) < today.isoformat() and str(r["staff"]) in staff
        )
    ]
    competency_coverage_report_figures: dict[str, object] = {
        "employed_staff": len(staff),
        "staff_by_role": count_by(list(staff.values()), "role"),
        "required_skills_by_role": {role: sorted(s) for role, s in sorted(required.items())},
        "required_basis": "distinct skills ever recorded for employed staff of the role; "
        "competency carries no role/area field, role joins via staff_member",
        "by_skill": skills,
        "by_role_skill": _role_skill_rows(staff, required, holders),
        "single_point_of_failure": [
            {"skill": r["skill"], "holder": r["holders"][0]}  # type: ignore[index]
            for r in skills
            if r["single_point_of_failure"]
        ],
        "zero_cover_skills": [r["skill"] for r in skills if r["holder_count"] == 0],
        "expiring_within_30d": [r for r in expiring if int(str(r["days_left"])) <= 30],
        "expiring_31_to_90d": [r for r in expiring if 30 < int(str(r["days_left"])) <= 90],
        "lapsed_holders": sorted(lapsed, key=lambda r: str(r["expires_on"])),
        "training_completion_90d": _training_pace(store, today),
        "assessments_365d": _assessment_rows(store, today),
        "refresher_interval": _interval_compliance(store, current, soon, today),
        "gaps": [
            "competency has no role/area field; requirement is derived, not declared",
            "refresher_plan has no completed_on; completion timing is unknowable",
            "no appraisal entity exists; assessment attempts are the only scored record",
        ],
    }
    return as_of_report(today, **competency_coverage_report_figures)
