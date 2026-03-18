"""Moulding yield analytics: capture, trim, press, brine, rejects."""

from __future__ import annotations

from conftest import Cli, make
from test_aging import seed_wheel
from test_moulding import seed_brine, seed_brine_test, seed_immersion, seed_run
from test_vats import seed_vat_batch

from creamline.domain_moulding_analytics import moulding_yield_report
from creamline.store import Store


def _moulding_scenario(seeded: Store) -> dict[str, object]:
    runs = (
        (
            "run-1",
            {"total_grams": 419_000, "mould_type": "round"},
            ("moulding", "pressing", "completed"),
        ),
        (
            "run-2",
            {
                "moulded_on": "2026-06-10",
                "mould_count": 4,
                "wheel_weight_grams": 500,
                "total_grams": 2_100,
                "mould_type": "mini",
            },
            ("moulding", "pressing"),
        ),
        (
            "run-3",
            {
                "batch": "batch-2",
                "moulded_on": "2026-06-12",
                "mould_count": 10,
                "wheel_weight_grams": 8_000,
                "total_grams": 79_600,
                "mould_type": "round",
            },
            (),
        ),
        (
            "run-4",
            {
                "batch": "batch-3",
                "moulded_on": "2026-05-20",
                "mould_count": 5,
                "wheel_weight_grams": 1_000,
                "total_grams": 5_000,
            },
            (),
        ),
        (
            "run-5",
            {
                "batch": "batch-3",
                "moulded_on": "2026-06-15",
                "mould_count": 5,
                "wheel_weight_grams": 1_000,
                "total_grams": 5_000,
            },
            ("abandoned",),
        ),
    )
    seed_vat_batch(seeded, "batch-2", cheese_style="gouda", started_on="2026-06-11")
    seed_vat_batch(seeded, "batch-3", started_on="2026-05-18")
    seeded.update("vat_batch", "batch-3", actual_cheese_grams=100_000)
    for code, overrides, moves in runs:
        seed_run(seeded, code, **overrides)
        for target in moves:
            seeded.move("moulding_run", code, target)
    cycles = (
        ("press-1", "run-1", 1, 20, 60, 75, "done"),
        ("press-2", "run-1", 2, 60, 90, 90, "done"),
        ("press-3", "run-1", 3, 120, 30, 0, "skipped"),
        ("press-4", "run-2", 1, 40, 45, 0, "done"),
    )
    for code, run, sequence, pressure, minutes, actual, target in cycles:
        values = {
            "run": run,
            "sequence": sequence,
            "pressure_kpa": pressure,
            "minutes": minutes,
            "actual_minutes": actual,
        }
        seeded.make("press_cycle", code, **values)
        seeded.move("press_cycle", code, target)
    seed_brine(seeded, max_reuses=10)
    seed_brine(seeded, "brine-b", name="Brine B", concentration_bp=1900, max_reuses=10)
    immersions = (
        ("imm-1", {"wheel_count": 40, "planned_hours": 48, "removed_on": "2026-06-07"}, "removed"),
        ("imm-2", {"wheel_count": 5, "immersed_on": "2026-06-20", "planned_hours": 24}, None),
        (
            "imm-3",
            {
                "brine": "brine-b",
                "run": "run-2",
                "wheel_count": 4,
                "immersed_on": "2026-07-02",
                "planned_hours": 12,
                "removed_on": "2026-07-02",
            },
            "removed",
        ),
        (
            "imm-4",
            {"run": "run-4", "wheel_count": 3, "immersed_on": "2026-06-05", "planned_hours": 36},
            None,
        ),
        (
            "imm-5",
            {"run": "run-3", "wheel_count": 10, "immersed_on": "2026-06-13", "planned_hours": 24},
            "void",
        ),
    )
    for code, overrides, target in immersions:
        seed_immersion(seeded, code, **overrides)
        if target:
            seeded.move("brine_immersion", code, target)
    brine_tests = (
        (
            "test-1",
            {
                "tested_on": "2026-06-05",
                "concentration_bp": 1800,
                "action": "salt_added",
                "salt_added_grams": 40_000,
            },
            None,
        ),
        ("test-2", {"tested_on": "2026-06-25"}, None),
        (
            "test-3",
            {
                "brine": "brine-b",
                "tested_on": "2026-06-10",
                "concentration_bp": 1500,
                "action": "water_added",
            },
            None,
        ),
        ("test-4", {"tested_on": "2026-06-11", "concentration_bp": 900}, "void"),
    )
    for code, overrides, target in brine_tests:
        seed_brine_test(seeded, code, **overrides)
        if target:
            seeded.move("brine_test", code, target)
    room = {
        "name": "Big Cave",
        "capacity_wheels": 100,
        "temperature_mdeg": 12000,
        "humidity_bp": 9000,
    }
    make(seeded, "aging_room", "cave-big", **room)
    wheels = (
        ("wheel-1", "run-1", 10_200),
        ("wheel-2", "run-1", 9_800),
        ("wheel-3", "run-1", 10_000),
        ("wheel-4", "run-2", 600),
        ("wheel-5", "run-2", 400),
        ("wheel-6", "run-2", 500),
        ("wheel-7", "run-2", 500),
        ("wheel-8", "run-2", 500),
    )
    for code, run, weight in wheels:
        seed_wheel(seeded, code, run=run, room="cave-big", weight_grams=weight)
    seeded.move("cheese_wheel", "wheel-3", "discarded")
    return moulding_yield_report(seeded, "2026-06")


def test_moulding_yield_exact_figures(seeded: Store) -> None:
    report = _moulding_scenario(seeded)
    runs = report["runs"]  # type: ignore[assignment]
    assert runs["count"] == 3 and runs["abandoned"] == 1
    assert runs["by_status"] == {"completed": 1, "planned": 1, "pressing": 1}
    assert runs["moulded_wheels"] == 56 and runs["total_grams"] == 500_700
    assert runs["nominal_grams"] == 502_000
    assert runs["trim_delta_grams"] == -1_300 and runs["trim_delta_bp"] == -26
    assert runs["mean_abs_trim_grams_per_wheel"] == 26
    assert runs["by_mould_type"]["round"] == {
        "runs": 2,
        "wheels": 52,
        "total_grams": 498_600,
        "mean_wheel_grams": 9_588,
        "trim_delta_bp": -28,
    }
    assert runs["by_mould_type"]["mini"]["trim_delta_bp"] == 500
    assert runs["by_style"]["cheddar"]["mean_wheel_grams"] == 9_154
    assert runs["by_style"]["cheddar"]["trim_delta_bp"] == -21
    assert runs["by_style"]["gouda"]["trim_delta_bp"] == -50
    capture = report["capture"]  # type: ignore[assignment]
    assert capture["batches"] == 2 and capture["batches_with_actual"] == 1
    assert capture["runs_on_unrecorded_batch"] == ["run-3"]
    assert capture["moulded_grams_known"] == 421_100
    assert capture["batch_actual_grams"] == 420_000
    assert capture["capture_bp"] == 10_026 and capture["unmoulded_grams"] == -1_100
    assert capture["over_captured_batches"] == ["batch-1"]


def test_press_brine_and_wheel_figures(seeded: Store) -> None:
    report = _moulding_scenario(seeded)
    press = report["press"]  # type: ignore[assignment]
    assert press["cycles"] == 4 and press["by_status"] == {"done": 3, "skipped": 1}
    assert press["planned_minutes"] == 225 and press["actual_minutes_recorded"] == 165
    assert press["actual_coverage_bp"] == 6667
    assert press["overrun_minutes"] == 15 and press["overrun_bp"] == 1000
    assert press["skipped_bp"] == 2500 and press["peak_pressure_kpa"] == 120
    assert press["pressure_kpa_minutes_planned"] == 12_000
    assert press["planned_minutes_per_wheel_x100"] == 401
    assert press["planned_minutes_per_kg_x100"] == 44
    assert press["cycles_per_run"] == {
        "count": 3,
        "total": 4,
        "mean": 1,
        "median": 1,
        "min": 0,
        "max": 3,
    }
    assert press["runs_without_cycles"] == ["run-3"] and press["labour_minutes"] is None
    brine = report["brine"]  # type: ignore[assignment]
    assert brine["immersions_in_period"] == 3 and brine["wheels_immersed_in_period"] == 48
    assert brine["cohort_immersions"] == 3 and brine["cohort_wheels_immersed"] == 49
    assert brine["cohort_coverage_bp"] == 8750
    assert brine["runs_never_immersed"] == ["run-3"]
    assert brine["over_immersed_runs"] == ["run-1"]
    assert brine["planned_hours"]["mean"] == 28 and brine["planned_hours"]["median"] == 24
    assert brine["removed_days"] == {
        "count": 2,
        "total": 3,
        "mean": 1,
        "median": 1,
        "min": 0,
        "max": 3,
    }
    assert brine["removed_late"] == 1
    assert brine["late_excess_hours_proxy"]["total"] == 24
    assert brine["still_immersed"] == 1
    assert brine["overdue_at_period_end"] == [
        {"code": "imm-2", "run": "run-1", "due_on": "2026-06-21", "days_overdue": 9}
    ]
    assert brine["by_brine"] == {
        "brine-a": {"immersions": 3, "wheels": 48, "planned_wheel_hours": 2_148}
    }
    assert brine["tests_in_period"] == 3 and brine["tests_in_band_bp"] == 6667
    assert brine["concentration_bp"]["mean"] == 1783
    assert brine["concentration_bp"]["median"] == 1800
    assert brine["salt_added_grams"] == 40_000
    assert brine["test_actions"] == {"none": 1, "salt_added": 1, "water_added": 1}
    assert brine["concentration_drift_bp_by_brine"] == {"brine-a": 250, "brine-b": 0}
    wheels = report["wheels"]  # type: ignore[assignment]
    assert wheels["recorded"] == 8 and wheels["coverage_bp"] == 1429
    assert wheels["weight_grams"] == 32_500 and wheels["weight_capture_bp"] == 649
    assert wheels["by_status"] == {"aging": 7, "discarded": 1}
    assert wheels["discarded"] == 1 and wheels["discarded_bp"] == 1250
    assert wheels["deviation_from_target_grams"]["min"] == -200
    assert wheels["deviation_from_target_grams"]["max"] == 200
    assert wheels["mean_abs_deviation_grams"] == 75
    assert wheels["runs_without_wheels"] == ["run-3"]
    assert wheels["over_recorded_runs"] == ["run-2"] and wheels["value_cents"] is None


def test_moulding_yield_empty_period(seeded: Store) -> None:
    empty = moulding_yield_report(seeded, "2026-06")
    assert empty["runs"]["count"] == 0  # type: ignore[index]
    assert empty["capture"]["capture_bp"] is None  # type: ignore[index]
    assert empty["press"]["peak_pressure_kpa"] is None  # type: ignore[index]


def test_moulding_yield_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("moulding").json("yield-analytics", "2026-06")
    assert result["period"] == "2026-06" and result["runs"]["count"] == 0
