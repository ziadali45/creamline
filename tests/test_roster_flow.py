"""Roster flow: exact June absence, shift, swap, and conflict figures."""

from __future__ import annotations

from conftest import ADMIN, SeedStore, dist, section
from test_operations import seed_shift
from test_workforce import seed_absence, seed_staff

from creamline.domain_roster_flow import roster_flow_report


def _june_roster(seeded: SeedStore) -> None:
    staff = [
        ("mia", "Mia Maker", "maker"),
        ("tom", "Tom Packer", "packer"),
        ("quinn", "Quinn QA", "qa"),
        ("ada", "Ada Manager", "manager"),
        ("ben", "Ben Packer", "packer"),
        ("eve", "Eve Driver", "driver"),
    ]
    for code, name, role in staff:
        seed_staff(seeded, code, name=name, role=role)
    absences = [
        ("abs-mia", "mia", "holiday", "2026-05-28", "2026-06-04", "approved"),
        ("abs-tom", "tom", "sick", "2026-06-03", "2026-06-05", "approved"),
        ("abs-quinn", "quinn", "holiday", "2026-06-10", "2026-06-12", "approved"),
        ("abs-ben", "ben", "training", "2026-06-11", "2026-06-13", "approved"),
        ("abs-ada", "ada", "unpaid", "2026-06-20", "2026-06-20", "approved"),
        ("abs-eve", "eve", "holiday", "2026-06-25", "2026-07-02", "approved"),
        ("abs-requested", "ben", "holiday", "2026-06-18", "2026-06-19", "requested"),
        ("abs-declined", "mia", "sick", "2026-06-15", "2026-06-16", "declined"),
        ("abs-cancelled", "tom", "unpaid", "2026-06-22", "2026-06-24", "cancelled"),
    ]
    for code, person, kind, starts, ends, _target in absences:
        seed_absence(seeded, code, staff=person, kind=kind, starts_on=starts, ends_on=ends)
    swaps = [
        ("swap-1", "mia", "tom", "2026-06-15", "early", "holiday", "accepted"),
        ("swap-2", "tom", "ben", "2026-06-16", "late", "sick", "declined"),
        ("swap-3", "quinn", "ada", "2026-06-18", "early", "training", "accepted"),
        ("swap-4", "ben", "eve", "2026-06-26", "early", "holiday", "requested"),
        ("swap-5", "ada", "mia", "2026-06-28", "night", "other", "cancelled"),
        ("swap-6", "eve", "ben", "2026-06-12", "late", "cover", "accepted"),
        ("swap-may", "mia", "tom", "2026-05-28", "early", "holiday", "accepted"),
        ("swap-july", "mia", "quinn", "2026-07-02", "early", "holiday", "accepted"),
    ]
    for code, requester, counterpart, shift_on, label, reason, target in swaps:
        seeded.make(
            "shift_swap",
            code,
            requester=requester,
            counterpart=counterpart,
            shift_on=shift_on,
            shift_label=label,
            reason=reason,
        )
        if target != "requested":
            seeded.move("shift_swap", code, target, actor=ADMIN)
    for code, _person, _kind, _starts, _ends, target in absences:
        if target == "approved":
            seeded.move("absence", code, "approved", actor=ADMIN)
        elif target == "declined":
            seeded.move("absence", code, "declined", actor=ADMIN)
        elif target == "cancelled":
            seeded.move("absence", code, "approved", actor=ADMIN)
            seeded.move("absence", code, "cancelled", actor=ADMIN)
    shifts = [
        ("shift-mia-1", "Mia Maker", "maker", "2026-06-01", "06:00", "14:00", "worked"),
        ("shift-mia-2", "Mia Maker", "maker", "2026-06-02", "06:00", "14:00", "worked"),
        ("shift-mia-3", "Mia Maker", "maker", "2026-06-03", "06:00", "10:00", "worked"),
        ("shift-mia-5", "Mia Maker", "maker", "2026-06-05", "14:00", "22:00", "worked"),
        ("shift-mia-6", "Mia Maker", "maker", "2026-06-06", "22:00", "23:30", "worked"),
        ("shift-tom-6", "Tom Packer", "packer", "2026-06-06", "06:00", "14:00", "worked"),
        ("shift-tom-7", "Tom Packer", "packer", "2026-06-07", "06:00", "14:00", "worked"),
        ("shift-tom-8", "Tom Packer", "packer", "2026-06-08", "06:00", "14:00", "worked"),
        ("shift-tom-absent", "Tom Packer", "packer", "2026-06-04", "06:00", "14:00", "absent"),
        ("shift-tom-sched", "Tom Packer", "packer", "2026-06-20", "06:00", "14:00", "scheduled"),
        ("shift-quinn-8", "Quinn QA", "qa", "2026-06-08", "09:00", "17:00", "worked"),
        ("shift-quinn-9", "Quinn QA", "qa", "2026-06-09", "09:00", "17:00", "worked"),
        ("shift-quinn-absent", "Quinn QA", "qa", "2026-06-11", "09:00", "17:00", "absent"),
        ("shift-ben-sched", "Ben Packer", "packer", "2026-06-12", "06:00", "14:00", "scheduled"),
        ("shift-ben-15", "Ben Packer", "packer", "2026-06-15", "06:00", "14:00", "worked"),
        ("shift-ben-absent", "Ben Packer", "packer", "2026-06-16", "06:00", "14:00", "absent"),
        ("shift-ada-19", "Ada Manager", "manager", "2026-06-19", "09:00", "13:00", "worked"),
        (
            "shift-ada-cancelled",
            "Ada Manager",
            "manager",
            "2026-06-21",
            "09:00",
            "17:00",
            "cancelled",
        ),
        ("shift-eve-sched", "Eve Driver", "driver", "2026-06-26", "08:00", "16:00", "scheduled"),
        ("shift-eve-24", "Eve Driver", "driver", "2026-06-24", "08:00", "16:00", "worked"),
        ("shift-agency", "Agency Temp", "cleaner", "2026-06-10", "06:00", "14:00", "worked"),
        ("shift-may-mia", "Mia Maker", "maker", "2026-05-29", "06:00", "14:00", "worked"),
        ("shift-may-tom", "Tom Packer", "packer", "2026-05-30", "06:00", "14:00", "worked"),
    ]
    for code, name, role, shift_on, starts, ends, target in shifts:
        seed_shift(
            seeded,
            code,
            staff_name=name,
            role=role,
            shift_on=shift_on,
            starts_at=starts,
            ends_at=ends,
        )
        if target != "scheduled":
            seeded.move("shift", code, target)


def test_absence_load_and_concurrency_are_clipped(seeded: SeedStore) -> None:
    _june_roster(seeded)
    absences = section(roster_flow_report(seeded, "2026-06"), "absences")
    assert absences["approved_touching"] == 6
    assert absences["absence_days"] == 20
    assert absences["people"] == 6
    assert absences["mean_absence_days"] == 3
    assert absences["clipped_days"] == dist(6, 20, 3, 3, 1, 6)
    assert absences["starting_in_period"] == 5
    assert absences["ending_in_period"] == 5
    assert absences["daily_absent"] == dist(30, 20, 0, 1, 0, 2)
    assert absences["peak_absent"] == 2
    assert absences["days_with_multiple_absent"] == 4
    assert absences["days_with_none_absent"] == 14
    assert absences["largest_holder"] == {
        "staff": "eve",
        "absence_days": 6,
        "share_bp": 3000,
    }
    by_kind = absences["by_kind"]
    assert isinstance(by_kind, dict)
    assert by_kind["holiday"] == {
        "absences": 3,
        "absence_days": 13,
        "share_bp": 6500,
        "people": 3,
    }
    assert by_kind["sick"]["absence_days"] == 3
    assert by_kind["training"]["share_bp"] == 1500
    assert by_kind["unpaid"]["share_bp"] == 500
    by_role = absences["by_role"]
    assert isinstance(by_role, dict)
    assert by_role["packer"] == {"absence_days": 6, "share_bp": 3000, "people": 2}
    assert by_role["driver"]["absence_days"] == 6
    assert by_role["maker"]["share_bp"] == 2000
    assert absences["beside_by_status"] == {
        "requested": {"absences": 1, "clipped_days": 2},
        "declined": {"absences": 1, "clipped_days": 2},
        "cancelled": {"absences": 1, "clipped_days": 3},
    }


def test_shift_fill_labels_and_streaks(seeded: SeedStore) -> None:
    _june_roster(seeded)
    shifts = section(roster_flow_report(seeded, "2026-06"), "shifts")
    assert shifts["shifts"] == 21
    assert shifts["by_status"] == {
        "worked": 14,
        "absent": 3,
        "scheduled": 3,
        "cancelled": 1,
    }
    assert shifts["by_role"] == {
        "maker": 5,
        "packer": 8,
        "qa": 3,
        "manager": 2,
        "driver": 2,
        "cleaner": 1,
    }
    assert shifts["worked_by_role"] == {
        "maker": 5,
        "packer": 4,
        "qa": 2,
        "manager": 1,
        "driver": 1,
        "cleaner": 1,
    }
    assert shifts["by_label"] == {"early": 19, "late": 1, "night": 1}
    assert shifts["worked_by_label"] == {"early": 12, "late": 1, "night": 1}
    assert shifts["by_weekday"] == {
        "monday": 4,
        "tuesday": 3,
        "wednesday": 3,
        "thursday": 2,
        "friday": 4,
        "saturday": 3,
        "sunday": 2,
    }
    assert shifts["fill_bp"] == 7000
    assert shifts["worked_minutes"] == 5850
    assert shifts["worked_span_minutes"] == dist(14, 5850, 417, 480, 90, 480)
    assert shifts["people_rostered"] == 7
    assert shifts["people_worked"] == 7
    assert shifts["repeat_names"] == ["Ben Packer", "Mia Maker", "Quinn QA", "Tom Packer"]
    streaks = shifts["streaks"]
    assert isinstance(streaks, dict)
    assert streaks["longest_streak_days"] == 3
    assert streaks["streak_distribution"] == dist(7, 12, 1, 1, 1, 3)
    assert streaks["rest_gap_days"] == dist(7, 1, 0, 0, 0, 1)
    people = streaks["people"]
    assert isinstance(people, dict)
    assert people["Mia Maker"]["longest_streak_days"] == 3
    assert people["Tom Packer"]["worked_days"] == 3
    assert people["Quinn QA"]["last_worked_on"] == "2026-06-09"


def test_swap_outcomes_and_conflicts_are_named(seeded: SeedStore) -> None:
    _june_roster(seeded)
    roster_flow_result = roster_flow_report(seeded, "2026-06")
    swaps = section(roster_flow_result, "swaps")
    assert swaps["swaps"] == 6
    assert swaps["by_status"] == {
        "accepted": 3,
        "declined": 1,
        "requested": 1,
        "cancelled": 1,
    }
    assert swaps["acceptance_bp"] == 7500
    assert swaps["open_codes"] == ["swap-4"]
    assert swaps["open_overdue_codes"] == ["swap-4"]
    by_label = swaps["by_label"]
    assert isinstance(by_label, dict)
    assert by_label["early"]["acceptance_bp"] == 10000
    assert by_label["late"]["acceptance_bp"] == 5000
    assert by_label["night"]["acceptance_bp"] is None
    assert swaps["counterparts"]["ben"] == 2
    assert swaps["pairs"]["eve->ben"] == 1
    conflicts = section(roster_flow_result, "conflicts")
    assert [row["shift"] for row in conflicts["worked_while_absent"]] == [
        "shift-mia-1",
        "shift-mia-2",
        "shift-mia-3",
    ]
    assert conflicts["worked_while_absent"][0]["absence"] == "abs-mia"
    assert [row["shift"] for row in conflicts["scheduled_while_absent"]] == [
        "shift-ben-sched",
        "shift-eve-sched",
    ]
    assert conflicts["absent_without_approved_absence"] == ["shift-ben-absent"]
    assert [row["swap"] for row in conflicts["swap_counterpart_absent"]] == [
        "swap-4",
        "swap-6",
    ]
    assert conflicts["unmatched_shift_names"] == ["Agency Temp"]


def test_previous_period_and_gaps_are_stated(seeded: SeedStore) -> None:
    _june_roster(seeded)
    roster_flow_result = roster_flow_report(seeded, "2026-06")
    assert section(roster_flow_result, "previous") == {
        "period": "2026-05",
        "absence_days": 4,
        "approved_touching": 1,
        "worked_shifts": 2,
        "worked_minutes": 960,
        "swaps": 1,
        "accepted_swaps": 1,
        "absence_days_delta": 16,
        "worked_minutes_delta": 4890,
        "accepted_swaps_delta": 2,
    }
    assert roster_flow_result["gaps"] == {
        "absence_requested_on": None,
        "absence_paid": None,
        "swap_decided_on": None,
        "shift_staff_code": None,
        "swap_shift_link": None,
    }
    basis = roster_flow_result["basis"]
    assert isinstance(basis, dict)
    assert "concurrency" in str(basis["concurrency"]) or "covering" in str(basis["concurrency"])
