"""Rind care analytics: exact defect, treatment and movement figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, make, refuses_period, seeder
from test_affinage import seed_defect
from test_aging import seed_movement, seed_wheel

from creamline.domain_rind_analytics import rind_care_report

seed_treatment = seeder(
    "rind_treatment",
    {"wheel": "wheel-1", "treatment": "wash", "treated_on": "2026-06-01"},
    code="treat-1",
)
_TREATMENTS = (  # code, wheel, treatment, on
    ("treat-0", "wheel-5", "wash", "2026-05-10"),
    ("treat-7", "wheel-2", "wash", "2026-05-20"),
    ("treat-1", "wheel-1", "wash", "2026-06-01"),
    ("treat-3", "wheel-2", "oil", "2026-06-05"),
    ("treat-2", "wheel-1", "brine_wipe", "2026-06-08"),
    ("treat-4", "wheel-3", "cloth", "2026-06-14"),
    ("treat-5", "wheel-7", "wax", "2026-06-18"),
    ("treat-6", "wheel-4", "wash", "2026-06-19"),
)  # fmt: skip
_DEFECTS = (  # code, wheel, type, severity, detected, resolved_on, end status
    ("defect-5", "wheel-5", "cracks", "major", "2026-05-25", "2026-06-04", "resolved"),
    ("defect-1", "wheel-1", "cracks", "minor", "2026-06-02", "2026-06-09", "resolved"),
    ("defect-2", "wheel-1", "slime", "critical", "2026-06-10", None, "open"),
    ("defect-3", "wheel-3", "mites", "major", "2026-06-15", None, "condemned"),
    ("defect-4", "wheel-8", "mould_bloom", "minor", "2026-06-20", None, "treated"),
)  # fmt: skip
_MOVES = (  # code, wheel, from, to, on
    ("move-1", "wheel-7", "cave-2", "cave-1", "2026-06-11"),
    ("move-2", "wheel-7", "cave-1", "cave-2", "2026-06-18"),
    ("move-3", "wheel-8", "cave-2", "cave-bare", "2026-06-22"),
    ("move-4", "wheel-6", "cave-1", "cave-2", "2026-06-25"),
)  # fmt: skip


def _rind_scenario(seeded: SeedStore) -> dict:
    for code, capacity in (("cave-1", 50), ("cave-2", 40), ("cave-bare", 10)):
        make(seeded, "aging_room", code, name=code, capacity_wheels=capacity,
             temperature_mdeg=12_000, humidity_bp=9_000)  # fmt: skip
    for index in range(1, 9):
        seed_wheel(seeded, f"wheel-{index}", room="cave-1" if index <= 6 else "cave-2",
                   made_on=f"2026-04-{index:02d}", weight_grams=7_500 + 300 * index,
                   style="brie" if index % 2 else "cheddar")  # fmt: skip
    for code, wheel, treatment, on in _TREATMENTS:
        seed_treatment(seeded, code, wheel=wheel, treatment=treatment, treated_on=on)
    seeded.move("rind_treatment", "treat-6", "void")
    for code, wheel, kind, severity, detected, resolved, end_status in _DEFECTS:
        seed_defect(seeded, code, wheel=wheel, defect_type=kind, severity=severity,
                    detected_on=detected, resolved_on=resolved)  # fmt: skip
        if end_status != "open":
            seeded.move("rind_defect", code, "treated" if end_status == "resolved" else end_status)
        if end_status == "resolved":
            seeded.move("rind_defect", code, "resolved")
    for code, wheel, from_room, to_room, on in _MOVES:
        seed_movement(seeded, code, wheel=wheel, from_room=from_room,
                      to_room=to_room, moved_on=on)  # fmt: skip
    seeded.move("wheel_movement", "move-4", "void")
    seeded.move("aging_room", "cave-bare", "maintenance")
    seeded.update("cheese_wheel", "wheel-8", room="cave-2")
    return rind_care_report(seeded, "2026-06")


def test_defect_cohort_and_resolution(seeded: SeedStore) -> None:
    rind = _rind_scenario(seeded)["rind"]
    assert rind["defects_detected"] == 4
    assert rind["by_severity"] == {"critical": 1, "major": 1, "minor": 2}
    assert rind["by_type"] == {"cracks": 1, "mites": 1, "mould_bloom": 1, "slime": 1}
    assert rind["by_status"] == {"condemned": 1, "open": 1, "resolved": 1, "treated": 1}
    assert (rind["critical_bp"], rind["condemned_bp"]) == (2500, 2500)
    assert (rind["distinct_wheels"], rind["repeat_wheels"]) == (3, ["wheel-1"])
    assert rind["defects_per_100_held_wheels_x100"] == 5000
    cohort_lag = rind["cohort_resolution_lag_days"]
    assert (cohort_lag["count"], cohort_lag["mean"]) == (1, 7)
    assert rind["resolved_in_period"] == 2
    period_lag = rind["resolved_in_period_lag_days"]
    assert (period_lag["mean"], period_lag["median"], period_lag["max"]) == (8, 8, 10)
    assert rind["unresolved_at_period_end"] == 2
    age = rind["unresolved_age_days"]
    assert (age["mean"], age["median"], age["max"]) == (15, 15, 20)
    assert rind["critical_unresolved"] == ["defect-2"]
    assert rind["defects_by_current_room"] == {"cave-1": 3, "cave-2": 1}
    wheel_age = rind["wheel_age_at_detection_days"]
    assert (wheel_age["mean"], wheel_age["median"], wheel_age["min"], wheel_age["max"]) == (
        69, 71, 62, 73)  # fmt: skip


def test_treatment_cover_intervals_and_joins(seeded: SeedStore) -> None:
    rind = _rind_scenario(seeded)["rind"]
    assert rind["treatments_in_period"] == 5
    assert rind["treatments_by_type"] == {
        "brine_wipe": 1,
        "cloth": 1,
        "oil": 1,
        "wash": 1,
        "wax": 1,
    }
    assert rind["distinct_wheels_treated"] == 4
    per_wheel = rind["treatments_per_treated_wheel"]
    assert (per_wheel["mean"], per_wheel["median"], per_wheel["max"]) == (1, 1, 2)
    assert rind["treatments_by_current_room"] == {"cave-1": 4, "cave-2": 1}
    assert rind["held_wheels_never_treated"] == ["wheel-4", "wheel-6", "wheel-8"]
    since = rind["days_since_last_treatment_held"]
    assert (since["count"], since["mean"], since["median"], since["max"]) == (5, 25, 22, 51)
    assert rind["held_untreated_over_30d"] == ["wheel-5"]
    intervals = rind["treatment_interval_days_ending_in_period"]
    assert (intervals["count"], intervals["mean"], intervals["median"]) == (2, 11, 11)
    assert rind["defects_within_14d_after_treatment"] == 3
    assert rind["defects_over_14d_after_prior_treatment"] == 0
    assert rind["defects_without_prior_treatment"] == ["defect-4"]


def test_movement_flow_dwell_and_drift(seeded: SeedStore) -> None:
    report = _rind_scenario(seeded)
    moves = report["movements"]
    assert (moves["recorded_moves"], moves["void_moves"]) == (3, 1)
    assert moves["flow"] == {"cave-1->cave-2": 1, "cave-2->cave-1": 1, "cave-2->cave-bare": 1}
    assert moves["net_by_room"] == {"cave-1": 0, "cave-2": -1, "cave-bare": 1}
    assert (moves["distinct_wheels_moved"], moves["repeat_movers"]) == (2, ["wheel-7"])
    assert moves["into_non_active_rooms"] == ["move-3"]
    assert moves["top_flow_share_bp"] == 3333
    dwell = moves["days_since_last_move_held"]
    assert (dwell["count"], dwell["mean"], dwell["median"]) == (2, 10, 10)
    assert moves["held_never_moved"] == [f"wheel-{index}" for index in range(1, 7)]
    assert moves["room_drift_wheels"] == ["wheel-8"]
    previous = report["previous_period"]
    assert (previous["period"], previous["defects_delta"], previous["treatments_delta"],
            previous["moves_delta"]) == ("2026-05", 3, 3, 3)  # fmt: skip
    assert (report["treatment_material_cost_cents"], report["movement_reason_code"],
            report["defect_root_cause"]) == (None, None, None)  # fmt: skip


def test_rind_empty_period(seeded: SeedStore) -> None:
    empty = rind_care_report(seeded, "2026-06")
    assert (empty["rind"]["defects_detected"], empty["rind"]["critical_bp"],
            empty["movements"]["top_flow_share_bp"]) == (0, None, None)  # fmt: skip
    refuses_period(lambda: rind_care_report(seeded, "2026-13"))


def test_rind_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("aging").json("rind-care", "2026-06")
    assert (result["rind"]["defects_detected"], result["defect_root_cause"]) == (0, None)
