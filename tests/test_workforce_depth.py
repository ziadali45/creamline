"""Workforce depth: swaps vs absence, overtime pay, cover, paid hours."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seeder
from test_workforce import seed_absence, seed_staff

from creamline.domain_workforce_depth import competency_coverage, overtime_report
from creamline.domain_workforce_reports import swap_register, timesheet_report

seed_swap = seeder(
    "shift_swap",
    {
        "requester": "mia",
        "counterpart": "tom",
        "shift_on": "2026-06-20",
        "shift_label": "early",
        "reason": "dentist appointment",
    },
    code="swap-1",
)
seed_overtime = seeder(
    "overtime_claim",
    {"staff": "mia", "worked_on": "2026-06-12", "minutes": 90, "reason": "vat clean-down ran long"},
    code="ot-1",
)
seed_competency = seeder(
    "competency",
    {
        "staff": "mia",
        "skill": "vat_operation",
        "level": "trainer",
        "assessed_on": "2026-01-15",
        "expires_on": "2027-01-15",
        "assessor": "Quality lead",
    },
    code="comp-1",
)
seed_timesheet = seeder(
    "timesheet_entry",
    {
        "staff": "mia",
        "work_on": "2026-06-08",
        "starts_at": "06:00",
        "ends_at": "14:30",
        "break_minutes": 30,
    },
    code="ts-1",
)


def seed_tom(seeded: SeedStore) -> None:
    seed_staff(seeded, "tom", name="Tom Packer", role="packer", hourly_rate_cents=1600)


def test_swap_counterpart_availability_and_duplicates(seeded: SeedStore) -> None:
    seed_staff(seeded)
    seed_tom(seeded)
    seed_absence(seeded, "abs-tom", staff="tom", starts_on="2026-06-19", ends_on="2026-06-21")
    seeded.move("absence", "abs-tom", "approved", actor=ADMIN)
    with refuses("swap_counterpart_absent"):
        seed_swap(seeded)
    seed_swap(seeded, "swap-later", shift_on="2026-06-27")
    with refuses("swap_duplicate"):
        seed_swap(seeded, "swap-again", shift_on="2026-06-27")
    with refuses("swap_with_self"):
        seed_swap(seeded, "swap-self", counterpart="mia", shift_on="2026-07-04")
    seeded.move("shift_swap", "swap-later", "accepted", actor=ADMIN)
    register = swap_register(seeded, date(2026, 6, 15))
    assert register["open_count"] == 0
    assert register["acceptance_rate_bp"] == 10000
    assert register["by_status"] == {"accepted": 1}


def test_overtime_pay_exact_and_duplicate_day(seeded: SeedStore) -> None:
    seed_staff(seeded)  # 1850 cents/hour, default multiplier 15000 bp
    seed_overtime(seeded)
    with refuses("overtime_duplicate"):
        seed_overtime(seeded, "ot-2", minutes=45)
    with refuses("segregation_of_duties"):
        seeded.move("overtime_claim", "ot-1", "approved", actor=MAKER)
    seeded.move("overtime_claim", "ot-1", "approved", actor=ADMIN)
    seed_overtime(
        seeded,
        "ot-3",
        worked_on="2026-06-13",
        minutes=120,
        multiplier_bp=20000,
        reason="weekend market cover",
    )
    report = overtime_report(seeded, "2026-06")
    # 90 min at 1850/h x1.5 = 4162 (floored from 4162.5)
    assert report["approved_pay_cents"] == 4162
    assert report["approved_minutes"] == 90
    assert report["pending_claims"] == 1 and report["pending_minutes"] == 120
    by_staff = report["by_staff"][0]  # type: ignore[index]
    assert by_staff["staff"] == "mia" and by_staff["claims"] == 1


def test_competency_cover_gaps_and_expiry(seeded: SeedStore) -> None:
    seed_staff(seeded)
    seed_tom(seeded)
    seed_competency(seeded)
    seed_competency(
        seeded,
        "comp-2",
        staff="tom",
        level="competent",
        assessed_on="2026-02-01",
        expires_on="2026-07-01",
    )
    with refuses("competency_duplicate"):
        seed_competency(seeded, "comp-3", level="competent")
    with refuses("competency_window"):
        seed_competency(
            seeded, "comp-4", skill="driving", assessed_on="2026-03-01", expires_on="2026-03-01"
        )
    seed_competency(
        seeded,
        "comp-5",
        skill="forklift",
        level="trainee",
        expires_on="2026-05-01",
        assessed_on="2025-05-01",
    )
    coverage = competency_coverage(seeded, date(2026, 6, 15))
    skills = {row["skill"]: row for row in coverage["skills"]}  # type: ignore[union-attr]
    assert skills["vat_operation"]["covered"] is True
    assert skills["vat_operation"]["competent_count"] == 2
    assert skills["vat_operation"]["trainer_count"] == 1
    assert skills["vat_operation"]["expiring_within_60d"] == ["comp-2"]
    assert skills["forklift"]["covered"] is False
    assert skills["forklift"]["competent_count"] == 0  # expired trainee never counts
    assert coverage["skills_covered"] == 1
    assert coverage["coverage_bp"] == 1667  # 1 of 6, half-up
    assert [row["code"] for row in coverage["expired_still_current"]] == ["comp-5"]  # type: ignore[union-attr]


def test_timesheet_overlap_break_and_long_week(seeded: SeedStore) -> None:
    seed_staff(seeded)
    seed_timesheet(seeded)  # Monday 2026-06-08, 8 paid hours
    with refuses("timesheet_overlap"):
        seed_timesheet(seeded, "ts-overlap", starts_at="14:00", ends_at="18:00", break_minutes=0)
    with refuses("timesheet_window"):
        seed_timesheet(
            seeded, "ts-backwards", work_on="2026-06-09", starts_at="14:00", ends_at="06:00"
        )
    with refuses("timesheet_break"):
        seed_timesheet(
            seeded,
            "ts-break",
            work_on="2026-06-09",
            starts_at="06:00",
            ends_at="07:00",
            break_minutes=60,
        )
    for offset, code in enumerate(("ts-tue", "ts-wed", "ts-thu", "ts-fri", "ts-sat"), start=1):
        seed_timesheet(seeded, code, work_on=f"2026-06-{8 + offset:02d}")
    report = timesheet_report(seeded, "2026-06")
    assert report["entries"] == 6
    assert report["paid_minutes"] == 6 * 480
    weeks = report["weeks_over_forty_hours"]
    assert weeks == [
        {"staff": "mia", "week_starting": "2026-06-08", "paid_minutes": 2880, "over_minutes": 480}
    ]
    by_staff = report["by_staff"][0]  # type: ignore[index]
    assert by_staff["paid_hours_tenths"] == 480
    assert by_staff["break_minutes"] == 180


def test_workforce_depth_cli(cli_admin: Cli) -> None:
    workforce = cli_admin.group("workforce")
    workforce.ok(
        "staff-member",
        "add",
        "--code",
        "mia",
        "--name",
        "Mia Maker",
        "--role",
        "maker",
        "--started-on",
        "2025-03-01",
        "--hourly-rate-cents",
        "2000",
    )
    workforce.ok(
        "overtime-claim",
        "add",
        "--code",
        "ot-cli",
        "--staff",
        "mia",
        "--worked-on",
        "2026-06-12",
        "--minutes",
        "90",
        "--reason",
        "late vat",
        actor=MAKER,
    )
    workforce.ok("overtime-claim", "transition", "ot-cli", "approved")
    overtime = workforce.json("overtime", "2026-06")
    assert overtime["approved_pay_cents"] == 4500  # 90 min, 2000/h, x1.5
    coverage = workforce.json("competency-coverage", "--on", "2026-06-15")
    assert coverage["skills_covered"] == 0 and coverage["skills_required"] == 6
    assert workforce.json("timesheets", "2026-06")["entries"] == 0
    assert workforce.json("swap-register", "--on", "2026-06-15")["open_count"] == 0
