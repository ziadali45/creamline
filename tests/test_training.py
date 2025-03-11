"""Training depth: catalogue, seats, attendance records, compliance."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder
from test_workforce import seed_staff
from test_workforce_depth import seed_competency

from creamline.domain_training import add_months, build_refresher_plans
from creamline.domain_training_reports import (
    assessment_report,
    refresher_register,
    session_register,
    training_compliance,
)

seed_course = seeder(
    "training_course",
    {
        "title": "Vat operation refresher",
        "skill": "vat_operation",
        "duration_minutes": 240,
        "validity_months": 12,
        "mandatory": 1,
    },
    code="course-vat",
)
seed_session = seeder(
    "course_session",
    {
        "course": "course-vat",
        "session_on": "2026-06-20",
        "trainer": "Quality lead",
        "capacity": 2,
    },
    code="sess-1",
)
seed_enrolment = seeder("session_enrolment", {"session": "sess-1", "staff": "mia"}, code="enr-1")
seed_attempt = seeder(
    "assessment_attempt",
    {
        "staff": "mia",
        "skill": "vat_operation",
        "attempted_on": "2026-06-21",
        "score_bp": 8200,
        "result": "pass",
    },
    code="att-1",
)
seed_plan = seeder(
    "refresher_plan",
    {"staff": "mia", "skill": "vat_operation", "due_on": "2026-08-01"},
    code="plan-1",
)


def test_add_months_clamps_to_month_end() -> None:
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 6, 20), 12) == date(2027, 6, 20)
    assert add_months(date(2026, 12, 15), 2) == date(2027, 2, 15)


def test_course_title_active_once_per_skill(seeded: SeedStore) -> None:
    seed_course(seeded)
    with refuses("training_course_already_active"):
        seed_course(seeded, "course-vat-2")
    seed_course(seeded, "course-vat-2", title="Vat operation advanced")
    seeded.move("training_course", "course-vat", "retired")
    seed_course(seeded, "course-vat-3")
    with refuses("training_course_not_active"):
        seed_session(seeded, course="course-vat")


def test_enrolment_seats_and_duplicate(seeded: SeedStore) -> None:
    seed_course(seeded)
    seed_session(seeded)
    seed_staff(seeded)
    seed_staff(seeded, "tom", name="Tom Packer", role="packer")
    seed_staff(seeded, "ada", name="Ada Admin", role="manager")
    seed_enrolment(seeded)
    with refuses("session_enrolment_duplicate"):
        seed_enrolment(seeded, "enr-2")
    seed_enrolment(seeded, "enr-2", staff="tom")
    with refuses("course_session_full"):
        seed_enrolment(seeded, "enr-3", staff="ada")
    seeded.move("session_enrolment", "enr-2", "cancelled")
    seed_enrolment(seeded, "enr-3", staff="ada")
    register = session_register(seeded, "2026-06")
    assert register["register"][0]["fill_bp"] == 10_000  # type: ignore[index]


def test_attendance_writes_training_record(seeded: SeedStore) -> None:
    seed_course(seeded)
    seed_session(seeded, session_on="2026-01-31")
    seed_staff(seeded)
    seed_enrolment(seeded)
    with refuses("course_session_no_attendance"):
        seeded.move("course_session", "sess-1", "held")
    seeded.move("session_enrolment", "enr-1", "attended")
    record = seeded.get("training_record", "train-enr-1")
    assert record["course"] == "Vat operation refresher"
    assert record["completed_on"] == "2026-01-31"
    assert record["expires_on"] == "2027-01-31"
    seeded.move("course_session", "sess-1", "held")
    register = session_register(seeded, "2026-01")
    assert register["attended"] == 1
    assert register["attendance_bp"] == 10_000


def test_assessment_verdict_matches_score(seeded: SeedStore) -> None:
    seed_staff(seeded)
    with refuses("assessment_result_mismatch"):
        seed_attempt(seeded, score_bp=6500)
    with refuses("assessment_result_mismatch"):
        seed_attempt(seeded, result="fail")
    seed_attempt(seeded)
    with refuses("assessment_attempt_duplicate"):
        seed_attempt(seeded, "att-2")
    seed_attempt(seeded, "att-2", attempted_on="2026-06-22", score_bp=5000, result="fail")
    report = assessment_report(seeded, "2026-06")
    assert report["attempts"] == 2
    assert report["pass_bp"] == 5000
    assert report["by_skill"][0]["average_score_bp"] == 6600  # type: ignore[index]


def test_compliance_gaps_and_cover(seeded: SeedStore) -> None:
    seed_course(seeded)
    seed_course(
        seeded,
        "course-lab",
        title="Lab testing basics",
        skill="lab_testing",
        validity_months=24,
    )
    seed_staff(seeded)
    seed_staff(seeded, "tom", name="Tom Packer", role="packer")
    seed_competency(seeded)  # mia vat_operation current to 2027
    report = training_compliance(seeded, date(2026, 6, 30))
    assert report["required_cover"] == 4
    assert report["covered"] == 1
    assert report["gap_count"] == 3
    assert report["compliance_bp"] == 2500
    seeded.make(
        "training_record",
        "train-tom-vat",
        staff="tom",
        course="Vat operation refresher",
        completed_on="2026-06-01",
        expires_on="2027-06-01",
    )
    report = training_compliance(seeded, date(2026, 6, 30))
    assert report["covered"] == 2
    assert {gap["skill"] for gap in report["gaps"]} == {"lab_testing"}  # type: ignore[union-attr]


def test_refresher_builder_strikes_lapsing_competencies(seeded: SeedStore) -> None:
    seed_staff(seeded)
    seed_staff(seeded, "tom", name="Tom Packer", role="packer")
    seed_competency(seeded, expires_on="2026-07-20")  # mia, inside window
    seed_competency(
        seeded,
        "comp-2",
        staff="tom",
        skill="forklift",
        level="competent",
        expires_on="2027-06-01",
    )
    built = build_refresher_plans(seeded, date(2026, 6, 30), "mia")
    assert built["plans_created"] == 1
    assert built["plans"][0]["due_on"] == "2026-07-20"  # type: ignore[index]
    assert built["plans"][0]["days_left"] == 20  # type: ignore[index]
    again = build_refresher_plans(seeded, date(2026, 6, 30), "mia")
    assert again["plans_created"] == 0
    register = refresher_register(seeded, date(2026, 7, 25))
    assert register["overdue_plans"] == 1
    assert register["unbooked_plans"] == 1


def test_refresher_plan_live_once_and_session_before_due(seeded: SeedStore) -> None:
    seed_course(seeded)
    seed_session(seeded, session_on="2026-08-10")
    seed_staff(seeded)
    seed_plan(seeded)
    with refuses("refresher_plan_already_live"):
        seed_plan(seeded, "plan-2")
    with refuses("refresher_session_after_due"):
        seeded.update("refresher_plan", "plan-1", session="sess-1", actor="mia")
    seeded.move("refresher_plan", "plan-1", "cancelled")
    seed_plan(seeded, "plan-2", due_on="2026-09-01", session="sess-1")
    seeded.move("refresher_plan", "plan-2", "booked")
    seeded.move("refresher_plan", "plan-2", "completed")


def test_training_cli(cli_admin: Cli) -> None:
    workforce = cli_admin.group("workforce")
    workforce.add("staff-member", "mia", name="Mia Maker", role="maker", started_on="2025-03-01")
    workforce.add(
        "training-course",
        "course-vat",
        title="Vat operation refresher",
        skill="vat_operation",
        duration_minutes=240,
        validity_months=12,
        mandatory=1,
    )
    compliance = workforce.json("training-compliance")
    assert compliance["gap_count"] == 1
    workforce.add(
        "competency",
        "comp-1",
        staff="mia",
        skill="vat_operation",
        level="competent",
        assessed_on="2026-01-15",
        expires_on="2026-07-20",
        assessor="Quality lead",
    )
    built = workforce.json("build-refresher-plans", on="2026-06-30")
    assert built["plans_created"] == 1
    register = workforce.json("refresher-register")
    assert register["live_plans"] == 1
    assessments = workforce.json("assessments", "2026-06")
    assert assessments["attempts"] == 0
