"""Cave climate analytics: exact deviation, coverage and severity figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, make, refuses_period
from test_affinage import seed_reading
from test_affinage_panels import seed_excursion
from test_aging import seed_wheel

from creamline.domain_cave_analytics import cave_climate_report

_ROOMS = (  # code, capacity, temperature_mdeg, humidity_bp
    ("cave-1", 50, 12_000, 9_000),
    ("cave-2", 40, 11_000, 8_800),
    ("cave-bare", 10, None, None),
    ("cave-3", 20, 10_000, 8_500),
)  # fmt: skip
_READINGS = (  # code, room, on, temperature, humidity, source
    ("read-p1", "cave-1", "2026-05-20", 16_000, 9_000, "logger"),
    ("read-p2", "cave-1", "2026-05-27", 12_100, 9_000, "logger"),
    ("read-1", "cave-1", "2026-06-01", 12_500, 9_100, "logger"),
    ("read-2", "cave-2", "2026-06-02", 11_500, 8_700, "logger"),
    ("read-3", "cave-1", "2026-06-03", 15_500, 7_000, "logger"),
    ("read-4", "cave-1", "2026-06-05", 15_000, 9_200, "manual"),
    ("read-5", "cave-2", "2026-06-09", 13_500, 7_600, "manual"),
    ("read-6", "cave-bare", "2026-06-10", 20_000, 5_000, "manual"),
    ("read-7", "cave-2", "2026-06-12", 8_000, 10_000, "alarm"),
    ("read-8", "cave-2", "2026-06-16", 10_800, 8_900, "logger"),
    ("read-9", "cave-1", "2026-06-20", 12_200, 8_900, "logger"),
    ("read-10", "cave-1", "2026-06-20", 12_300, 8_950, "logger"),
    ("read-void", "cave-1", "2026-06-21", 20_000, 9_000, "logger"),
)  # fmt: skip
_EXCURSIONS = (  # code, room, started, ended, peak, cause, wheels
    ("exc-0", "cave-2", "2026-05-30", "2026-06-01", 13_000, "defrost", 3),
    ("exc-1", "cave-1", "2026-06-03", "2026-06-05", 17_000, "cooler_failure", 6),
    ("exc-2", "cave-1", "2026-06-04", "2026-06-06", 16_000, "cooler_failure", 4),
    ("exc-3", "cave-2", "2026-06-09", "2026-06-09", 14_000, "power_cut", 2),
    ("exc-4", "cave-bare", "2026-06-28", "2026-07-02", 20_000, "defrost", 1),
)  # fmt: skip


def _cave_scenario(seeded: SeedStore) -> dict:
    for code, capacity, temperature, humidity in _ROOMS:
        make(seeded, "aging_room", code, name=code, capacity_wheels=capacity,
             temperature_mdeg=temperature, humidity_bp=humidity)  # fmt: skip
    for index in range(1, 9):
        seed_wheel(seeded, f"wheel-{index}", room="cave-1" if index <= 6 else "cave-2",
                   made_on=f"2026-04-{index:02d}", weight_grams=8_000 + 250 * index,
                   style="cheddar" if index % 2 else "brie")  # fmt: skip
    for code, room, on, temperature, humidity, source in _READINGS:
        seed_reading(seeded, code, room=room, recorded_on=on,
                     temperature_mdeg=temperature, humidity_bp=humidity, source=source)  # fmt: skip
    seeded.move("cave_reading", "read-void", "void")
    for code, room, started, ended, peak, cause, wheels in _EXCURSIONS:
        seed_excursion(seeded, code, room=room, started_on=started, ended_on=ended,
                       peak_temp_mdeg=peak, cause=cause, wheels_affected=wheels)  # fmt: skip
    return cave_climate_report(seeded, "2026-06")


def test_climate_deviation_and_direction(seeded: SeedStore) -> None:
    climate = _cave_scenario(seeded)["climate"]
    assert (climate["recorded_readings"], climate["void_readings"],
            climate["judged_readings"], climate["unjudged_readings"]) == (10, 1, 9, 1)  # fmt: skip
    assert climate["rooms_without_targets"] == ["cave-bare"]
    assert (climate["in_band_bp"], climate["out_of_band_bp"]) == (5556, 4444)
    temp, humidity = climate["temp_deviation_mdeg"], climate["humidity_deviation_bp"]
    assert (temp["mean"], temp["median"], temp["min"], temp["max"]) == (811, 500, -3000, 3500)
    assert (humidity["mean"], humidity["median"], humidity["min"]) == (-206, -50, -2000)
    assert climate["direction"] == {
        "too_warm": 3, "too_cold": 1, "too_dry": 2, "too_wet": 1,
        "both_out": 3, "temperature_only": 1, "humidity_only": 0}  # fmt: skip
    bands = climate["severity_bands"]
    assert bands["temperature"] == {"within_tolerance": 5, "tolerance_to_double": 4,
                                    "over_double_tolerance": 0}  # fmt: skip
    assert bands["humidity"] == {"within_tolerance": 6, "tolerance_to_double": 3,
                                 "over_double_tolerance": 0}  # fmt: skip
    per_day = climate["readings_per_room_day"]
    assert (per_day["count"], per_day["mean"], per_day["max"]) == (9, 1, 2)
    gaps = climate["reading_gap_days"]
    assert (gaps["count"], gaps["mean"], gaps["median"], gaps["max"]) == (7, 4, 3, 15)
    assert climate["rooms_without_period_readings"] == ["cave-3"]


def test_climate_by_source_and_room(seeded: SeedStore) -> None:
    climate = _cave_scenario(seeded)["climate"]
    assert climate["by_source"]["logger"] == {
        "readings": 6,
        "judged": 6,
        "out_of_band": 1,
        "out_of_band_bp": 1667,
    }
    assert climate["by_source"]["manual"] == {
        "readings": 3,
        "judged": 2,
        "out_of_band": 2,
        "out_of_band_bp": 10000,
    }
    assert climate["by_source"]["alarm"]["out_of_band_bp"] == 10000
    cave1 = climate["by_room"]["cave-1"]
    assert (cave1["readings"], cave1["distinct_days"], cave1["coverage_bp"],
            cave1["out_of_band"], cave1["out_of_band_bp"]) == (5, 4, 1333, 2, 4000)  # fmt: skip
    assert (cave1["mean_temp_dev_mdeg"], cave1["max_abs_temp_dev_mdeg"]) == (1500, 3500)
    assert (cave1["max_gap_days"], cave1["days_since_last_reading"]) == (15, 10)
    assert (cave1["longest_out_of_band_streak"], cave1["longest_daily_reading_run"],
            cave1["ending_out_of_band"]) == (2, 1, False)  # fmt: skip
    cave2 = climate["by_room"]["cave-2"]
    assert (cave2["readings"], cave2["coverage_bp"], cave2["out_of_band_bp"]) == (4, 1333, 5000)
    assert (cave2["mean_temp_dev_mdeg"], cave2["max_abs_temp_dev_mdeg"],
            cave2["longest_out_of_band_streak"]) == (-50, 3000, 2)  # fmt: skip
    assert (cave2["max_gap_days"], cave2["days_since_last_reading"]) == (7, 14)
    bare = climate["by_room"]["cave-bare"]
    assert (bare["judged"], bare["out_of_band_bp"], bare["mean_temp_dev_mdeg"]) == (0, None, None)
    assert (bare["max_gap_days"], bare["days_since_last_reading"]) == (None, 20)


def test_excursion_severity_and_corroboration(seeded: SeedStore) -> None:
    report = _cave_scenario(seeded)
    excursions = report["excursions"]
    assert excursions["started_in_period"] == 4
    duration = excursions["duration_days"]
    assert (duration["mean"], duration["median"], duration["max"]) == (3, 3, 5)
    degree = excursions["degree_days_mdeg"]
    assert (degree["count"], degree["total"], degree["mean"], degree["median"]) == (
        3, 30_000, 10_000, 12_000)  # fmt: skip
    assert excursions["unjudged_without_room_target"] == ["exc-4"]
    assert excursions["by_cause"]["cooler_failure"] == {
        "excursions": 2,
        "duration_days": 6,
        "wheels_affected": 10,
        "degree_days_mdeg": 27_000,
    }
    assert excursions["by_cause"]["defrost"]["degree_days_mdeg"] == 0
    assert (excursions["wheels_affected_sum"],
            excursions["wheels_affected_per_held_bp"]) == (13, 16250)  # fmt: skip
    assert (excursions["union_room_days_in_period"],
            excursions["union_room_days_bp_of_room_period"]) == (9, 750)  # fmt: skip
    assert excursions["rooms_with_overlapping"] == ["cave-1"]
    assert excursions["repeat_room_causes"] == ["cave-1/cooler_failure"]
    assert excursions["top_cause_degree_days_share_bp"] == 9000
    affected = excursions["wheels_affected_per_excursion"]
    assert (affected["mean"], affected["median"], affected["max"]) == (3, 3, 6)
    assert excursions["carried_into_period"] == ["exc-0"]
    assert excursions["open_at_period_end"] == ["exc-4"]
    assert excursions["corroborated"] == ["exc-1", "exc-2", "exc-3"]
    assert excursions["without_corroborating"] == ["exc-4"]
    previous = report["previous_period"]
    assert (previous["recorded_readings"], previous["readings_delta"]) == (2, 8)
    assert (previous["out_of_band_bp"], previous["out_of_band_bp_delta"]) == (5000, -556)
    assert (previous["excursions_started"], previous["excursions_delta"]) == (1, 3)
    assert (report["sensor_calibration_drift"],
            report["hourly_temperature_profile"]) == (None, None)  # fmt: skip


def test_cave_empty_period(seeded: SeedStore) -> None:
    empty = cave_climate_report(seeded, "2026-06")
    assert (empty["climate"]["recorded_readings"], empty["climate"]["in_band_bp"],
            empty["excursions"]["degree_days_mdeg"]["mean"]) == (0, None, None)  # fmt: skip
    refuses_period(lambda: cave_climate_report(seeded, "2026-13"))


def test_cave_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("aging").json("cave-climate", "2026-06")
    assert (result["climate"]["recorded_readings"],
            result["sensor_calibration_drift"]) == (0, None)  # fmt: skip
