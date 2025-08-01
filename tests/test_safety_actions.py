"""Safety actions: corrective segregation, drills, changeovers, pest."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, make, refuses, seeder

from creamline.domain_safety_actions import corrective_register, drill_report
from creamline.domain_safety_hygiene import changeover_report, pest_report

seed_action = seeder(
    "corrective_action",
    {
        "source_type": "haccp_check",
        "source_code": "past-temp-1",
        "description": "Pasteuriser held below temperature; recheck probe",
        "owner": ADMIN,
        "severity": "critical",
        "opened_on": "2026-09-02",
        "due_on": "2026-09-09",
    },
    code="ca-1",
)
seed_drill = seeder(
    "recall_drill",
    {
        "scenario": "Listeria in aged cheddar lot",
        "started_on": "2026-09-10",
        "target_minutes": 240,
        "lots_in_scope": 12,
        "customers_total": 30,
    },
    code="drill-1",
)
seed_pest = seeder(
    "pest_control_visit",
    {
        "area": "aging",
        "visited_on": "2026-09-01",
        "provider": "PestCo",
        "bait_stations_total": 20,
        "bait_stations_checked": 18,
        "findings": 2,
        "next_due_on": "2026-10-01",
    },
    code="pest-1",
)


def complete_drill(seeded: SeedStore, code: str, **results: object) -> None:
    seeded.move("recall_drill", code, "running")
    seeded.update("recall_drill", code, results, MAKER)
    seeded.move("recall_drill", code, "completed")


def test_corrective_dates_and_segregated_verification(seeded: SeedStore) -> None:
    with refuses("corrective_due_before_opened"):
        seed_action(seeded, due_on="2026-09-01")
    seed_action(seeded)
    seeded.move("corrective_action", "ca-1", "in_progress")
    completed = seeded.move("corrective_action", "ca-1", "completed")
    assert completed["completed_on"] == date.today().isoformat()
    with refuses("corrective_self_verify"):
        seeded.move("corrective_action", "ca-1", "verified", actor=ADMIN)  # the owner
    with refuses("segregation_of_duties"):
        seeded.move("corrective_action", "ca-1", "verified", actor=MAKER)  # the creator
    verified = seeded.move("corrective_action", "ca-1", "verified", actor=QA)
    assert verified["verified_by"] == QA
    reopened = seeded.move("corrective_action", "ca-1", "reopened", actor=QA)
    assert reopened["completed_on"] is None
    assert reopened["verified_by"] is None


def test_corrective_register_overdue_first(seeded: SeedStore) -> None:
    seed_action(seeded)
    seed_action(
        seeded,
        "ca-2",
        owner=MAKER,
        severity="minor",
        opened_on="2026-09-20",
        due_on="2026-10-20",
        source_code="swab-9",
        source_type="atp_swab",
    )
    seed_action(seeded, "ca-3", severity="major", due_on="2026-09-30")
    seeded.move("corrective_action", "ca-3", "completed")
    register = corrective_register(seeded, date(2026, 9, 25))
    assert register["open_count"] == 2
    assert register["overdue_count"] == 1
    assert register["by_severity"] == {"critical": 1, "minor": 1}
    assert register["by_owner"] == {ADMIN: 1, MAKER: 1}
    assert register["critical_open"] == ["ca-1"]
    first = register["open"][0]  # type: ignore[index]
    assert first["code"] == "ca-1"
    assert first["overdue"] is True
    assert first["days_overdue"] == 16
    assert first["age_days"] == 23


def test_drill_counts_and_completion_evidence(seeded: SeedStore) -> None:
    with refuses("drill_traced_exceeds_scope"):
        seed_drill(seeded, lots_traced=13)
    with refuses("drill_contacted_exceeds_total"):
        seed_drill(seeded, customers_contacted=31)
    seed_drill(seeded)
    seeded.move("recall_drill", "drill-1", "running")
    with refuses("drill_no_duration"):
        seeded.move("recall_drill", "drill-1", "completed")
    seeded.update("recall_drill", "drill-1", actual_minutes=200)
    with refuses("drill_nothing_traced"):
        seeded.move("recall_drill", "drill-1", "completed")


def test_drill_report_pass_criteria(seeded: SeedStore) -> None:
    seed_drill(seeded)
    complete_drill(seeded, "drill-1", actual_minutes=200, lots_traced=12, customers_contacted=30)
    seed_drill(seeded, "drill-2", started_on="2026-09-17")
    complete_drill(seeded, "drill-2", actual_minutes=300, lots_traced=9, customers_contacted=30)
    seed_drill(seeded, "drill-3", started_on="2026-09-24")
    report = drill_report(seeded)
    assert report["completed_count"] == 2
    assert report["passed_count"] == 1
    assert report["pass_rate_bp"] == 5000
    assert report["planned_count"] == 1
    first, second = report["drills"]  # type: ignore[misc]
    assert first["passed"] is True
    assert first["margin_minutes"] == 40
    assert first["traced_bp"] == 10000
    assert second["passed"] is False  # over target and three lots untraced
    assert second["traced_bp"] == 7500


def test_changeover_second_actor_verification(seeded: SeedStore) -> None:
    make(seeded, "equipment", "filler-1", name="Filler 1", kind="other")
    changeover = {
        "equipment": "filler-1",
        "from_product": "nut yoghurt",
        "to_product": "plain yoghurt",
        "allergen": "nut",
        "cleaned_on": "2026-09-05",
        "method": "full_cip",
    }
    with refuses("changeover_same_product"):
        seeded.make("allergen_changeover", "co-x", **{**changeover, "to_product": "Nut Yoghurt"})
    seeded.make("allergen_changeover", "co-1", **changeover)
    with refuses("segregation_of_duties"):
        seeded.move("allergen_changeover", "co-1", "verified", actor=MAKER)
    pending = changeover_report(seeded, date(2026, 9, 10), 30)
    assert [row["code"] for row in pending] == ["co-1"]
    assert pending[0]["recorded_by"] == MAKER
    verified = seeded.move("allergen_changeover", "co-1", "verified", actor=QA)
    assert verified["verified_by"] == QA
    assert changeover_report(seeded, date(2026, 9, 10), 30) == []


def test_pest_visit_rules_and_report(seeded: SeedStore) -> None:
    with refuses("pest_checked_exceeds_total"):
        seed_pest(seeded, bait_stations_checked=21)
    with refuses("pest_next_due_not_after_visit"):
        seed_pest(seeded, next_due_on="2026-09-01")
    seed_pest(seeded)
    for code, area, visited, total, checked, findings, due in (
        ("pest-2", "packaging", "2026-08-15", 10, 10, 0, "2026-09-15"),
        ("pest-3", "aging", "2026-09-20", 20, 20, 1, "2026-10-20"),
    ):
        seed_pest(
            seeded,
            code,
            area=area,
            visited_on=visited,
            bait_stations_total=total,
            bait_stations_checked=checked,
            findings=findings,
            next_due_on=due,
        )
    report = pest_report(seeded, date(2026, 9, 25))
    assert report["area_count"] == 2
    assert report["overdue_areas"] == ["packaging"]
    assert report["total_findings"] == 1  # latest visit per area only
    aging = next(row for row in report["areas"] if row["area"] == "aging")  # type: ignore[union-attr]
    assert aging["coverage_bp"] == 10000
    assert aging["overdue"] is False


def test_safety_actions_cli_reports(cli_admin: Cli) -> None:
    safety = cli_admin.group("safety")
    register = safety.json("corrective-register", on="2026-09-25")
    assert register["open_count"] == 0
    drills = safety.json("drill-report")
    assert drills["completed_count"] == 0
    assert drills["pass_rate_bp"] is None
    pest = safety.json("pest-report", on="2026-09-25")
    assert pest["area_count"] == 0
    changeovers = safety.json("changeovers")
    assert changeovers["count"] == 0
