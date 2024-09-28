"""Workforce area: training windows, absence overlap and approval."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import ADMIN, Cli, SeedStore, refuses, seeder

from creamline.domain_workforce import absence_days, training_expiring, workforce_summary

seed_staff = seeder(
    "staff_member",
    {"name": "Mia Maker", "role": "maker", "started_on": "2025-03-01", "hourly_rate_cents": 1850},
    code="mia",
)

seed_absence = seeder(
    "absence",
    {"staff": "mia", "kind": "holiday", "starts_on": "2026-08-03", "ends_on": "2026-08-07"},
)


def test_absence_overlap_and_window(seeded: SeedStore) -> None:
    seed_staff(seeded)
    seed_absence(seeded, "abs-1")
    assert absence_days(seeded.get("absence", "abs-1")) == 5
    with refuses("absence_overlap"):
        seed_absence(seeded, "abs-2", starts_on="2026-08-07", ends_on="2026-08-10")
    seed_absence(seeded, "abs-2", starts_on="2026-08-08", ends_on="2026-08-10")
    with refuses("absence_window"):
        seed_absence(seeded, "abs-3", starts_on="2026-09-10", ends_on="2026-09-01")
    seeded.move("absence", "abs-1", "declined", actor=ADMIN)
    seed_absence(seeded, "abs-3", starts_on="2026-08-04", ends_on="2026-08-05")


def test_absence_approval_segregation_and_away_today(seeded: SeedStore) -> None:
    seed_staff(seeded)
    today = date.today()
    seed_absence(
        seeded,
        "abs-1",
        starts_on=(today - timedelta(days=1)).isoformat(),
        ends_on=(today + timedelta(days=2)).isoformat(),
    )
    with refuses("segregation_of_duties"):
        seeded.move("absence", "abs-1", "approved")
    seeded.move("absence", "abs-1", "approved", actor=ADMIN)
    summary = workforce_summary(seeded, today)
    assert summary["away_count"] == 1
    assert summary["away_today"][0]["days"] == 4  # type: ignore[index]


def test_training_window_and_expiry_report(seeded: SeedStore) -> None:
    seed_staff(seeded)
    with refuses("training_window"):
        seeded.make(
            "training_record",
            "tr-bad",
            staff="mia",
            course="Food hygiene L2",
            completed_on="2026-01-10",
            expires_on="2026-01-10",
        )
    seeded.make(
        "training_record",
        "tr-1",
        staff="mia",
        course="Food hygiene L2",
        completed_on="2025-07-01",
        expires_on="2026-07-01",
    )
    seeded.make(
        "training_record",
        "tr-2",
        staff="mia",
        course="Forklift",
        completed_on="2026-01-01",
        expires_on="2029-01-01",
    )
    expiring = training_expiring(seeded, date(2026, 6, 1), 60)
    assert [row["code"] for row in expiring] == ["tr-1"]


def test_workforce_cli(cli_admin: Cli) -> None:
    workforce_cli = cli_admin.group("workforce")
    workforce_cli.add(
        "staff-member",
        "mia",
        name="Mia Maker",
        role="maker",
        started_on="2025-03-01",
        hourly_rate_cents=1850,
    )
    expires = (date.today() + timedelta(days=20)).isoformat()
    workforce_cli.add(
        "training-record",
        "tr-1",
        staff="mia",
        course="Food hygiene L2",
        completed_on="2025-07-01",
        expires_on=expires,
    )
    report = workforce_cli.json("training-expiring", "--within-days", "60")
    assert report["count"] == 1
    summary = workforce_cli.json("summary")
    assert summary["staff_by_status"]["active"] == 1
    assert summary["training_expiring_count"] == 1


def test_training_matrix_gaps(seeded: SeedStore) -> None:
    seed_staff(seeded)  # mia
    seeded.make(
        "staff_member",
        "ben",
        name="Ben Packer",
        role="packer",
        started_on="2025-06-01",
        hourly_rate_cents=1500,
    )
    for index, course in enumerate(("Food hygiene", "HACCP awareness", "Manual handling")):
        seeded.make(
            "training_record",
            f"mia-{index}",
            staff="mia",
            course=course,
            completed_on="2026-01-10",
            expires_on="2027-01-10",
        )
    seeded.make(
        "training_record",
        "ben-0",
        staff="ben",
        course="Food hygiene",
        completed_on="2024-01-10",
        expires_on="2025-01-10",
    )
    seeded.make(
        "training_record",
        "ben-1",
        staff="ben",
        course="HACCP awareness",
        completed_on="2026-02-01",
        expires_on="2027-02-01",
    )
    from creamline.domain_workforce import training_matrix

    matrix = training_matrix(seeded, date(2026, 6, 20))
    assert matrix["staff_count"] == 2
    assert matrix["compliant_count"] == 1
    assert matrix["compliance_bp"] == 5000
    people = {row["staff"]: row for row in matrix["people"]}  # type: ignore[union-attr]
    assert people["mia"]["compliant"] is True
    assert people["ben"]["expired"] == ["Food hygiene"]
    assert people["ben"]["missing"] == ["Manual handling"]
    assert people["ben"]["held"] == ["HACCP awareness"]
    # A refresher supersedes the expired record.
    seeded.make(
        "training_record",
        "ben-2",
        staff="ben",
        course="Food hygiene",
        completed_on="2026-06-01",
        expires_on="2027-06-01",
    )
    matrix = training_matrix(seeded, date(2026, 6, 20))
    people = {row["staff"]: row for row in matrix["people"]}  # type: ignore[union-attr]
    assert people["ben"]["expired"] == []
    assert people["ben"]["missing"] == ["Manual handling"]
