"""Roster flow edges: empty, label boundaries, leap clip, name join."""

from __future__ import annotations

from conftest import ADMIN, SeedStore, dist, section
from test_operations import seed_shift
from test_workforce import seed_absence, seed_staff

from creamline.domain_roster_flow import roster_flow_report


def test_empty_store_states_zeroes_and_none_gaps(seeded: SeedStore) -> None:
    roster_flow_edges_result = roster_flow_report(seeded, "2026-06")
    absences = section(roster_flow_edges_result, "absences")
    assert absences["absence_days"] == 0
    assert absences["mean_absence_days"] is None
    assert absences["daily_absent"] == dist(30, 0, 0, 0, 0, 0)
    assert absences["peak_absent"] == 0
    assert absences["days_with_none_absent"] == 30
    assert absences["largest_holder"] is None
    shifts = section(roster_flow_edges_result, "shifts")
    assert shifts["shifts"] == 0
    assert shifts["fill_bp"] is None
    assert shifts["worked_minutes"] == 0
    swaps = section(roster_flow_edges_result, "swaps")
    assert swaps["swaps"] == 0
    assert swaps["acceptance_bp"] is None
    conflicts = section(roster_flow_edges_result, "conflicts")
    assert conflicts["worked_while_absent"] == []
    assert conflicts["unmatched_shift_names"] == []
    assert section(roster_flow_edges_result, "previous")["period"] == "2026-05"


def test_shift_label_boundaries(seeded: SeedStore) -> None:
    rows = [
        ("shift-1159", "2026-06-01", "11:59", "12:30"),
        ("shift-1200", "2026-06-02", "12:00", "13:00"),
        ("shift-1959", "2026-06-03", "19:59", "20:30"),
        ("shift-2000", "2026-06-04", "20:00", "21:00"),
    ]
    for code, shift_on, starts, ends in rows:
        seed_shift(seeded, code, shift_on=shift_on, starts_at=starts, ends_at=ends)
        seeded.move("shift", code, "worked")
    shifts = section(roster_flow_report(seeded, "2026-06"), "shifts")
    assert shifts["by_label"] == {"early": 1, "late": 2, "night": 1}
    assert shifts["worked_minutes"] == 31 + 60 + 31 + 60


def test_leap_february_absence_and_casefold_name_join(seeded: SeedStore) -> None:
    seed_staff(seeded, "mia", name="Mia Maker", role="maker")
    seed_absence(
        seeded,
        "abs-leap",
        staff="mia",
        kind="holiday",
        starts_on="2028-01-30",
        ends_on="2028-03-02",
    )
    seeded.move("absence", "abs-leap", "approved", actor=ADMIN)
    seed_shift(
        seeded,
        "shift-case",
        staff_name="mia maker",
        shift_on="2028-02-10",
        starts_at="06:00",
        ends_at="14:00",
    )
    seeded.move("shift", "shift-case", "worked")
    roster_flow_edges_result = roster_flow_report(seeded, "2028-02")
    absences = section(roster_flow_edges_result, "absences")
    assert absences["absence_days"] == 29
    assert absences["daily_absent"] == dist(29, 29, 1, 1, 1, 1)
    assert absences["peak_absent"] == 1
    conflicts = section(roster_flow_edges_result, "conflicts")
    assert [row["shift"] for row in conflicts["worked_while_absent"]] == ["shift-case"]
    assert conflicts["unmatched_shift_names"] == []


def test_same_day_shifts_do_not_extend_streak(seeded: SeedStore) -> None:
    rows = [
        ("shift-a", "2026-06-01", "06:00", "10:00"),
        ("shift-b", "2026-06-01", "14:00", "18:00"),
        ("shift-c", "2026-06-02", "06:00", "14:00"),
        ("shift-d", "2026-06-04", "06:00", "14:00"),
    ]
    for code, shift_on, starts, ends in rows:
        seed_shift(seeded, code, shift_on=shift_on, starts_at=starts, ends_at=ends)
        seeded.move("shift", code, "worked")
    streaks = section(roster_flow_report(seeded, "2026-06"), "shifts")["streaks"]
    assert isinstance(streaks, dict)
    people = streaks["people"]
    assert isinstance(people, dict)
    assert people["Mia Maker"]["worked_days"] == 3
    assert people["Mia Maker"]["worked_shifts"] == 4
    assert people["Mia Maker"]["longest_streak_days"] == 2
    assert streaks["rest_gap_days"] == dist(2, 1, 0, 0, 0, 1)
