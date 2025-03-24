"""Visitor operations: guides, incidents, season passes."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_visitor_ops import (
    guide_roster_report,
    incident_register,
    season_pass_report,
)

seed_guide = seeder(
    "tour_guide",
    {
        "name": "Mia",
        "languages": "english, arabic",
        "max_group_size": 12,
        "hourly_rate_cents": 3000,
    },
    code="guide-mia",
)
seed_assignment = seeder(
    "guide_assignment",
    {
        "guide": "guide-mia",
        "tour_on": "2026-06-10",
        "starts_at": "10:00",
        "party_size": 8,
        "language": "english",
    },
    code="assign-1",
)
seed_incident = seeder(
    "visitor_incident",
    {
        "occurred_on": "2026-06-10",
        "location": "shop steps",
        "kind": "slip",
        "severity": "major",
        "description": "Visitor slipped on wet steps, first aid given",
    },
    code="incident-1",
)
seed_pass = seeder(
    "season_pass",
    {
        "holder_name": "Deli Co",
        "valid_from": "2026-01-01",
        "valid_to": "2026-12-31",
        "visits_allowed": 3,
        "price_cents": 9000,
    },
    code="pass-1",
)
seed_visit = seeder(
    "pass_visit",
    {"season_pass": "pass-1", "visited_on": "2026-06-10", "party_size": 2},
    code="visit-1",
)


def test_guide_assignment_ceiling_language_overlap(seeded: SeedStore) -> None:
    seed_guide(seeded)
    with refuses("tour_guide_already_active"):
        seed_guide(seeded, "guide-mia-2")
    with refuses("guide_assignment_party_too_large"):
        seed_assignment(seeded, party_size=13)
    with refuses("guide_assignment_language"):
        seed_assignment(seeded, language="french")
    seed_assignment(seeded)
    with refuses("guide_assignment_overlap"):
        seed_assignment(seeded, "assign-2", starts_at="11:00")
    seed_assignment(seeded, "assign-2", starts_at="11:30", language="arabic", party_size=4)
    seeded.move("guide_assignment", "assign-1", "completed")
    report = guide_roster_report(seeded, "2026-06")
    assert report["visitors"] == 12
    assert report["guide_cost_cents"] == 9000  # two 90-minute tours at 3000c/hour
    row = report["guides"][0]
    assert row["tours"] == 2
    assert row["languages"] == ["arabic", "english"]


def test_major_incident_investigated_before_resolving(seeded: SeedStore) -> None:
    seed_incident(seeded)
    with refuses("visitor_incident_needs_investigation"):
        seeded.move("visitor_incident", "incident-1", "resolved")
    seeded.move("visitor_incident", "incident-1", "investigating")
    seed_incident(
        seeded,
        "incident-2",
        kind="lost_property",
        severity="minor",
        description="Umbrella left at till",
    )
    seeded.move("visitor_incident", "incident-2", "resolved")
    report = incident_register(seeded, "2026-06")
    assert report["incidents"] == 2
    assert report["by_severity"] == {"major": 1, "minor": 1}
    assert report["resolved"] == 1
    assert [row["incident"] for row in report["open_incidents"]] == ["incident-1"]
    seeded.move("visitor_incident", "incident-1", "resolved")
    assert incident_register(seeded, "2026-06")["open_incidents"] == []


def test_season_pass_allowance_consumed_and_restored(seeded: SeedStore) -> None:
    seed_pass(seeded)
    with refuses("season_pass_already_active"):
        seed_pass(seeded, "pass-2")
    with refuses("pass_visit_outside_validity"):
        seed_visit(seeded, visited_on="2027-01-05")
    seed_visit(seeded)
    assert seeded.get("season_pass", "pass-1")["visits_used"] == 1
    seed_visit(seeded, "visit-2", visited_on="2026-06-12")
    seed_visit(seeded, "visit-3", visited_on="2026-06-15")
    with refuses("pass_visit_allowance_exhausted"):
        seed_visit(seeded, "visit-4", visited_on="2026-06-20")
    report = season_pass_report(seeded, date(2026, 6, 20))
    assert report["exhausted"] == 1
    assert report["revenue_cents"] == 9000
    assert report["register"][0]["used_bp"] == 10000
    seeded.move("pass_visit", "visit-3", "void")
    assert seeded.get("season_pass", "pass-1")["visits_used"] == 2
    seed_visit(seeded, "visit-4", visited_on="2026-06-20")
    assert seeded.get("season_pass", "pass-1")["visits_used"] == 3


def test_visitor_ops_cli(cli_admin: Cli) -> None:
    visitors = cli_admin.group("visitors")
    visitors.add(
        "tour-guide",
        "guide-mia",
        name="Mia",
        languages="english, arabic",
        max_group_size=12,
        hourly_rate_cents=3000,
    )
    visitors.add(
        "guide-assignment",
        "assign-1",
        guide="guide-mia",
        tour_on="2026-06-10",
        starts_at="10:00",
        party_size=8,
        language="english",
    )
    roster = visitors.json("guide-roster", "2026-06")
    assert roster["visitors"] == 8
    incidents = visitors.json("incidents", "2026-06")
    assert incidents["incidents"] == 0
    passes = visitors.json("season-passes", on="2026-06-20")
    assert passes["active_passes"] == 0
