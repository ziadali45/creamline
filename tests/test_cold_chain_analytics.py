"""Cold-chain analytics: excursion severity and store stability."""

from __future__ import annotations

from conftest import Cli, SeedStore, seeder
from test_cold_chain import seed_assessment, seed_excursion, seed_logger, seed_reading
from test_distribution import seed_store_room

from creamline.domain_cold_chain_analytics import (
    excursion_severity_report,
    severity_band,
    store_stability_report,
)

seed_log = seeder(
    "temperature_log",
    {"cold_store": "cold-1", "logged_on": "2026-06-02", "temperature_mdeg": 4000},
    code="log-1",
)


def test_excursion_severity_ranking_bands_and_assessment_lag(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_store_room(seeded, "cold-2", name="Cold Store 2")
    seed_excursion(seeded)  # 360 min, peak 11200, 120 units
    seed_excursion(
        seeded,
        "exc-2",
        cold_store="cold-2",
        started_on="2026-06-10",
        started_at="23:00",
        ended_on="2026-06-11",
        ended_at="01:30",
        peak_mdeg=9500,
        units_affected=10,
    )
    seed_excursion(
        seeded,
        "exc-3",
        started_on="2026-06-20",
        started_at="10:00",
        ended_on=None,
        ended_at=None,
        peak_mdeg=9000,
        units_affected=5,
    )
    seed_excursion(
        seeded,
        "exc-4",
        cold_store="cold-2",
        started_on="2026-06-12",
        started_at="10:00",
        ended_on="2026-06-12",
        ended_at="10:30",
        peak_mdeg=9000,
        units_affected=100,
    )
    seed_assessment(seeded)  # exc-1 assessed 2026-06-03, lag 1
    seed_assessment(
        seeded,
        "assess-2",
        excursion="exc-2",
        assessed_on="2026-06-14",
        mean_kinetic_mdeg=8000,
        minutes_above_limit=120,
        product_disposition="quarantine",
    )
    seed_assessment(
        seeded,
        "assess-4",
        excursion="exc-4",
        assessed_on="2026-06-21",
        mean_kinetic_mdeg=7000,
        minutes_above_limit=30,
        product_disposition="release",
    )
    report = excursion_severity_report(seeded, "2026-06")
    assert report["threshold_mdeg"] == 8000
    assert "no time series" in str(report["basis"])
    rows = {row["code"]: row for row in report["excursions"]}  # type: ignore[attr-defined]
    assert rows["exc-1"]["duration_minutes"] == 360
    assert rows["exc-1"]["degree_minutes"] == 1152  # 3200 mdeg excess x 360 / 1000
    assert rows["exc-1"]["exposure_units"] == 138240
    assert rows["exc-1"]["severity_band"] == "severe"
    assert rows["exc-2"]["duration_minutes"] == 150  # cross-midnight 23:00 -> 01:30
    assert rows["exc-2"]["degree_minutes"] == 225
    assert rows["exc-2"]["severity_band"] == "moderate"
    assert rows["exc-4"]["degree_minutes"] == 30
    assert rows["exc-4"]["severity_band"] == "minor"
    assert rows["exc-3"]["duration_minutes"] is None
    assert report["open_ended_excursions"] == ["exc-3"]
    assert report["bands"] == {"minor": 1, "moderate": 1, "major": 0, "severe": 1}
    assert report["total_degree_minutes"] == 1407
    assert report["total_exposure_units"] == 143490
    worst = [row["code"] for row in report["worst_excursions"]]  # type: ignore[attr-defined]
    assert worst == ["exc-1", "exc-4", "exc-2"]  # exposure ranks exc-4 over hotter exc-2
    by_store = report["by_store"]  # type: ignore[attr-defined]
    assert [cell["cold_store"] for cell in by_store] == ["cold-1", "cold-2"]
    assert by_store[0]["total_exposure_units"] == 138240
    assert by_store[0]["open_ended_excursions"] == 1
    assert by_store[0]["units_affected"] == 125
    assert by_store[1]["total_degree_minutes"] == 255
    assert by_store[1]["total_duration_minutes"] == 180
    coverage = report["assessment_coverage"]  # type: ignore[attr-defined]
    assert coverage["assessed_excursions"] == 3
    assert coverage["coverage_bp"] == 7500
    assert coverage["unassessed_excursions"] == ["exc-3"]
    assert coverage["lag_days"] == {
        "count": 3,
        "total": 14,
        "mean": 4,
        "median": 4,
        "min": 1,
        "max": 9,
    }
    empty = excursion_severity_report(seeded, "2026-07")
    assert empty["excursion_count"] == 0
    assert empty["worst_excursions"] == []
    assert empty["assessment_coverage"]["coverage_bp"] is None  # type: ignore[index]


def test_severity_band_boundaries() -> None:
    assert [severity_band(v) for v in (59, 60, 239, 240, 719, 720)] == [
        "minor",
        "moderate",
        "moderate",
        "major",
        "major",
        "severe",
    ]


def test_store_stability_warm_run_and_logger_drift(seeded: SeedStore) -> None:
    seed_store_room(seeded)
    seed_store_room(seeded, "cold-2", name="Cold Store 2")
    seed_store_room(seeded, "cold-3", name="Cold Store 3")
    seed_logger(seeded)  # logger-1 in cold-1, offset -300
    seed_logger(
        seeded,
        "logger-2",
        serial="LOG-002",
        cold_store="cold-3",
        offset_mdeg=0,
    )
    seed_log(seeded)
    seed_log(
        seeded,
        "log-2",
        logged_on="2026-06-03",
        temperature_mdeg=8500,
        corrective_action="door seal checked",
    )
    seed_log(
        seeded,
        "log-3",
        logged_on="2026-06-04",
        temperature_mdeg=9000,
        corrective_action="compressor serviced",
    )
    seed_log(seeded, "log-4", logged_on="2026-06-05", temperature_mdeg=4200)
    seed_log(seeded, "log-5", cold_store="cold-3", temperature_mdeg=4000)
    seed_reading(seeded, temperature_mdeg=5200, corrected_mdeg=4900)
    seed_reading(
        seeded,
        "read-2",
        recorded_on="2026-06-03",
        temperature_mdeg=9200,
        corrected_mdeg=8900,
    )
    seed_reading(
        seeded,
        "read-3",
        recorded_on="2026-06-03",
        recorded_at="09:00",
        temperature_mdeg=9500,
        corrected_mdeg=9200,
    )
    seed_reading(
        seeded,
        "read-4",
        recorded_on="2026-06-06",
        temperature_mdeg=4400,
        corrected_mdeg=4100,
    )
    seed_reading(
        seeded,
        "read-5",
        logger="logger-2",
        temperature_mdeg=4100,
        corrected_mdeg=4100,
    )
    report = store_stability_report(seeded, "2026-06")
    stores = {row["code"]: row for row in report["stores"]}  # type: ignore[attr-defined]
    cold1 = stores["cold-1"]
    assert cold1["readings"] == 8
    assert cold1["temperature_log_readings"] == 4
    assert cold1["logger_readings"] == 4
    assert cold1["mean_mdeg"] == 6600
    assert cold1["median_mdeg"] == 6700
    assert cold1["min_mdeg"] == 4000
    assert cold1["max_mdeg"] == 9200
    assert cold1["spread_mdeg"] == 5200
    assert cold1["in_band_readings"] == 4
    assert cold1["in_band_bp"] == 5000
    assert cold1["warm_readings"] == 4
    assert cold1["longest_warm_run"] == 4  # 06-03 log+2 logger, then 06-04 log
    assert stores["cold-2"]["readings"] == 0
    assert stores["cold-2"]["mean_mdeg"] is None
    assert stores["cold-2"]["in_band_bp"] is None
    assert report["zero_reading_stores"] == ["cold-2"]
    assert report["warm_readings"] == 4
    drift = {row["logger"]: row for row in report["logger_drift"]}  # type: ignore[attr-defined]
    assert drift["logger-1"]["matched_readings"] == 3
    assert drift["logger-1"]["mean_difference_mdeg"] == 666  # (900+400+700)//3
    assert drift["logger-1"]["drift_flagged"] is True
    assert drift["logger-2"]["mean_difference_mdeg"] == 100
    assert drift["logger-2"]["drift_flagged"] is False
    assert report["drift_flagged_loggers"] == ["logger-1"]
    assert report["drift_tolerance_mdeg"] == 500
    assert report["unmatched_logger_readings"] == 1  # read-4, no manual log 06-06
    assert report["unmatched_temperature_logs"] == 2  # log-3 and log-4 days


def test_cold_chain_analytics_commands_through_cli(cli_admin: Cli) -> None:
    distribution = cli_admin.group("distribution")
    severity = distribution.json("excursion-severity", "2026-06")
    assert severity["excursion_count"] == 0
    assert severity["threshold_mdeg"] == 8000
    stability = distribution.json("store-stability", "2026-06")
    assert stability["stores"] == []
    assert stability["zero_reading_stores"] == []
