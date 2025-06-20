"""Workforce analytics: role cover, fragility, expiry, training pace."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore
from test_training import seed_attempt, seed_course, seed_plan
from test_workforce import seed_staff, seed_training
from test_workforce_depth import seed_competency

from creamline.domain_workforce_analytics import competency_coverage_report

TODAY = date(2026, 6, 30)
# code, staff, skill, level, assessed, expires
COMPETENCIES = [
    ("comp-1", "mia", "vat_operation", "trainer", "2025-07-01", "2026-07-20"),
    ("comp-quinn", "quinn", "vat_operation", "competent", "2025-08-01", "2026-08-15"),
    ("comp-tom-fork", "tom", "forklift", "competent", "2025-01-10", "2026-06-01"),
    ("comp-ada", "ada", "lab_testing", "competent", "2025-09-01", "2027-09-01"),
    ("comp-tom-vat", "tom", "vat_operation", "trainee", "2026-01-01", "2027-01-01"),
    ("comp-mia-drive", "mia", "driving", "competent", "2024-06-01", "2027-06-01"),
]
# code, staff, skill, due, moves
PLANS = [
    ("plan-1", "mia", "vat_operation", "2026-07-20", ()),
    ("plan-quinn", "quinn", "vat_operation", "2026-05-01", ("booked", "completed")),
    ("plan-tom", "tom", "forklift", "2026-06-01", ()),
    ("plan-ada", "ada", "lab_testing", "2026-04-15", ("booked",)),
]
# code, staff, skill, attempted, score, result
ATTEMPTS = [
    ("att-1", "mia", "vat_operation", "2026-06-21", 8200, "pass"),
    ("att-tom", "tom", "vat_operation", "2026-06-22", 6000, "fail"),
    ("att-mia-old", "mia", "vat_operation", "2025-08-01", 5000, "fail"),
    ("att-ada", "ada", "lab_testing", "2026-06-01", 9000, "pass"),
]


def _scenario(seeded: SeedStore) -> dict[str, object]:
    seed_staff(seeded)  # mia, maker
    seed_staff(seeded, "quinn", name="Quinn Maker", role="maker")
    seed_staff(seeded, "tom", name="Tom Packer", role="packer", hourly_rate_cents=1600)
    seed_staff(seeded, "ada", name="Ada QA", role="qa")
    for code, staff, skill, level, assessed, expires in COMPETENCIES:
        seed_competency(
            seeded,
            code,
            staff=staff,
            skill=skill,
            level=level,
            assessed_on=assessed,
            expires_on=expires,
        )
    seeded.move("competency", "comp-mia-drive", "superseded")
    seed_course(seeded)  # vat_operation, validity 12 months
    seed_course(seeded, "course-lab", title="Lab basics", skill="lab_testing", validity_months=24)
    for code, staff, skill, due, moves in PLANS:
        seed_plan(seeded, code, staff=staff, skill=skill, due_on=due)
        for target in moves:
            seeded.move("refresher_plan", code, target)
    seed_training(seeded, "tr-mia", completed_on="2026-06-10", expires_on="2027-06-10")
    seed_training(seeded, "tr-tom", staff="tom", completed_on="2026-01-10", expires_on="2027-01-10")
    for code, staff, skill, attempted, score, result in ATTEMPTS:
        seed_attempt(
            seeded,
            code,
            staff=staff,
            skill=skill,
            attempted_on=attempted,
            score_bp=score,
            result=result,
        )
    return competency_coverage_report(seeded, TODAY)


def test_role_cover_fragility_and_expiry(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    assert report["employed_staff"] == 4
    assert report["required_skills_by_role"] == {
        "maker": ["driving", "vat_operation"],
        "packer": ["forklift", "vat_operation"],
        "qa": ["lab_testing"],
    }
    by_skill = {r["skill"]: r for r in report["by_skill"]}  # type: ignore[union-attr]
    vat = by_skill["vat_operation"]
    assert vat["holders"] == ["mia", "quinn"] and vat["coverage_bp"] == 5000
    assert vat["trainer_count"] == 1 and vat["trainee_count"] == 1
    assert report["single_point_of_failure"] == [{"skill": "lab_testing", "holder": "ada"}]
    assert report["zero_cover_skills"] == ["affinage", "forklift", "driving", "cleaning_validation"]
    role_skill = {(r["role"], r["skill"]): r for r in report["by_role_skill"]}  # type: ignore[union-attr]
    assert role_skill[("maker", "vat_operation")]["coverage_bp"] == 10000
    assert role_skill[("packer", "vat_operation")]["coverage_bp"] == 0
    assert role_skill[("packer", "forklift")]["holder_count"] == 0  # lapsed, not cover
    soon = report["expiring_within_30d"]  # type: ignore[assignment]
    assert [(r["staff"], r["days_left"]) for r in soon] == [("mia", 20)]
    later = report["expiring_31_to_90d"]  # type: ignore[assignment]
    assert [(r["staff"], r["days_left"]) for r in later] == [("quinn", 46)]
    lapsed = report["lapsed_holders"]  # type: ignore[assignment]
    assert [(r["staff"], r["skill"], r["days_lapsed"]) for r in lapsed] == [("tom", "forklift", 29)]


def test_training_pace_assessments_and_intervals(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    pace = report["training_completion_90d"]  # type: ignore[assignment]
    assert pace["due"] == 3 and pace["completed"] == 1 and pace["completion_bp"] == 3333
    assert pace["overdue_live_plans"] == 2
    assert pace["overdue_days"] == {
        "count": 2,
        "total": 105,
        "mean": 52,
        "median": 52,
        "min": 29,
        "max": 76,
    }
    assert pace["training_records_completed"] == 1
    assess = {r["skill"]: r for r in report["assessments_365d"]["by_skill"]}  # type: ignore[index]
    vat = assess["vat_operation"]
    assert (vat["attempts"], vat["pass_bp"], vat["mean_score_bp"]) == (3, 3333, 6400)
    assert vat["latest_attempt_pass_bp"] == 5000
    assert assess["lab_testing"]["pass_bp"] == 10000
    assert assess["forklift"]["pass_bp"] is None
    interval = report["refresher_interval"]  # type: ignore[assignment]
    assert interval["judged"] == 4 and interval["within_course_validity"] == 2
    assert interval["compliance_bp"] == 5000
    assert interval["skills_without_active_course"] == [
        "affinage",
        "cleaning_validation",
        "driving",
        "forklift",
    ]
    assert interval["expiring_within_90d"] == 2
    assert interval["refresher_plan_coverage_bp"] == 5000


def test_competency_analytics_cli(cli_admin: Cli) -> None:
    workforce = cli_admin.group("workforce")
    workforce.add(
        "staff-member",
        "mia",
        name="Mia Maker",
        role="maker",
        started_on="2025-03-01",
        hourly_rate_cents="1850",
    )
    report = workforce.json("competency-analytics", on="2026-06-30")
    assert report["employed_staff"] == 1
    assert report["zero_cover_skills"] == [
        "vat_operation",
        "affinage",
        "forklift",
        "lab_testing",
        "driving",
        "cleaning_validation",
    ]
