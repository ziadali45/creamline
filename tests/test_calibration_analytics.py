"""Calibration period analytics: results, providers, cover, lateness."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses, seed_equipment
from test_operations import seed_calibration

from creamline.domain_calibration_analytics import calibration_analytics_report

# code, name, kind, final status
_EQUIPMENT = [
    ("scale-1", "Scale 1", "other", "active"),
    ("ph-1", "pH meter", "other", "active"),
    ("vat-1", "Vat 1", "vat", "active"),
    ("boiler-1", "Boiler 1", "boiler", "active"),
    ("fridge-1", "Fridge 1", "refrigeration", "active"),
    ("pack-1", "Packing line", "packaging_line", "active"),
    ("press-1", "Press 1", "press", "retired"),
]  # fmt: skip
# code, equipment, calibrated_on, due_on, result, certificate, provider, status
_RECORDS = [
    ("cal-a1", "past-1", "2026-02-01", "2026-08-01", "pass", "CAL-A", "CalCo", "recorded"),
    ("cal-a2", "scale-1", "2026-03-01", "2026-09-10", "adjusted", "CAL-B", "CalCo", "recorded"),
    ("cal-a3", "ph-1", "2026-08-05", "2027-02-05", "fail", "CAL-C", "LabServe", "recorded"),
    ("cal-a4", "vat-1", "2025-09-01", "2026-09-01", "pass", "CAL-D", "", "recorded"),
    ("cal-a5", "press-1", "2026-01-10", "2026-07-10", "pass", "CAL-E", "CalCo", "recorded"),
    ("cal-a6", "pack-1", "2025-10-01", "2026-04-01", "pass", "CAL-F", "LabServe", "recorded"),
    ("cal-a8", "vat-1", "2026-08-20", "2026-11-20", "adjusted", "CAL-G", "CalCo", "recorded"),
    ("cal-1", "past-1", "2026-09-05", "2027-03-05", "pass", "CAL-1", "CalCo", "recorded"),
    ("cal-2", "scale-1", "2026-09-08", "2026-09-20", "adjusted", "", "CalCo", "recorded"),
    ("cal-3", "scale-1", "2026-09-15", "2027-03-15", "pass", "CAL-2", "CalCo", "recorded"),
    ("cal-4", "ph-1", "2026-09-10", "2027-03-10", "pass", "CAL-3", "LabServe", "recorded"),
    ("cal-5", "vat-1", "2026-09-01", "2026-10-01", "fail", "CAL-4", "", "recorded"),
    ("cal-6", "boiler-1", "2026-09-20", "2027-09-20", "adjusted", "CAL-1", "LabServe", "recorded"),
    ("cal-8", "scale-1", "2026-09-25", "2027-03-25", "fail", "CAL-9", "CalCo", "void"),
    ("cal-9", "fridge-1", "2026-10-05", "2027-04-05", "pass", "CAL-H", "CalCo", "recorded"),
]  # fmt: skip


def seed_calibrations(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    for code, name, kind, status in _EQUIPMENT:
        seeded.make("equipment", code, name=name, kind=kind)
        if status == "retired":
            seeded.move("equipment", code, "retired")
    for code, equipment, on, due, result, cert, provider, status in _RECORDS:
        seed_calibration(seeded, code, equipment=equipment, calibrated_on=on,
                         due_on=due, result=result, certificate_reference=cert,
                         provider=provider)  # fmt: skip
        if status == "void":
            seeded.move("calibration_record", code, "void")


def _section(report: dict[str, object], name: str) -> dict[str, object]:
    found = report[name]
    assert isinstance(found, dict)
    return found


def _dist(count: int, total: int, mean: int, median: int, low: int, high: int) -> dict:
    return {"count": count, "total": total, "mean": mean, "median": median,
            "min": low, "max": high}  # fmt: skip


def test_record_cohort_intervals_and_certificates(seeded: SeedStore) -> None:
    seed_calibrations(seeded)
    records = _section(calibration_analytics_report(seeded, "2026-09"), "records")
    assert (records["count"], records["void_records"]) == (6, 1)
    assert records["by_result"] == {"adjusted": 2, "fail": 1, "pass": 3}
    assert (records["pass_bp"], records["adjusted_bp"], records["fail_bp"]) == (5000, 3333, 1667)
    assert records["usable_bp"] == 8333
    assert records["by_weekday"] == {"saturday": 1, "sunday": 1, "thursday": 1, "tuesday": 3}
    assert records["active_days"] == 6
    assert records["day_gaps"] == _dist(5, 19, 3, 4, 2, 5)
    assert records["interval_days"] == _dist(6, 950, 158, 181, 12, 365)
    assert records["mean_interval_days"] == 158
    assert records["short_interval"] == ["cal-2", "cal-5"]
    assert records["long_interval"] == ["cal-6"]
    assert (records["due_in_period"], records["due_by_period_end"]) == (1, 1)
    assert records["certificate_missing"] == ["cal-2"]
    assert records["certificates"] == 4
    assert records["duplicate_certificates"] == {"CAL-1": ["cal-1", "cal-6"]}


def test_provider_cells_and_concentration(seeded: SeedStore) -> None:
    seed_calibrations(seeded)
    providers = _section(calibration_analytics_report(seeded, "2026-09"), "providers")
    assert providers["cells"] == {
        "CalCo": {"records": 3, "pass": 2, "adjusted": 1, "fail": 0, "pass_bp": 6667,
                  "mean_interval_days": 124, "missing_certificates": 1,
                  "equipment": 2, "share_bp": 5000},
        "LabServe": {"records": 2, "pass": 1, "adjusted": 1, "fail": 0,
                     "pass_bp": 5000, "mean_interval_days": 273,
                     "missing_certificates": 0, "equipment": 2, "share_bp": 3333},
        "unstated": {"records": 1, "pass": 0, "adjusted": 0, "fail": 1, "pass_bp": 0,
                     "mean_interval_days": 30, "missing_certificates": 0,
                     "equipment": 1, "share_bp": 1667},
    }  # fmt: skip
    assert providers["repeat_providers"] == ["CalCo", "LabServe"]
    assert providers["top_provider"] == {"name": "CalCo", "records": 3, "share_bp": 5000}
    assert (providers["unstated_records"], providers["unstated_share_bp"]) == (1, 1667)


def test_equipment_recovery_and_lateness(seeded: SeedStore) -> None:
    seed_calibrations(seeded)
    equipment = _section(calibration_analytics_report(seeded, "2026-09"), "equipment")
    assert equipment["cells"]["scale-1"] == {
        "records": 2, "by_result": {"adjusted": 1, "pass": 1},
        "latest_result": "pass", "latest_on": "2026-09-15", "providers": 1,
        "recovered_after_fail": False}  # fmt: skip
    assert equipment["cells"]["ph-1"]["recovered_after_fail"] is True
    assert equipment["repeat_equipment"] == ["scale-1"]
    assert equipment["with_fail"] == ["vat-1"]
    assert equipment["with_adjusted"] == ["boiler-1", "scale-1"]
    assert equipment["recovered_after_fail"] == ["ph-1"]
    assert equipment["fail_without_later_record"] == ["vat-1"]
    assert equipment["first_calibrations"] == 1
    # Lags vs previous due: +35, -2, -5, -148, -80.
    assert equipment["lateness_days"] == _dist(5, -200, -40, -5, -148, 35)
    assert equipment["late_records"] == [
        {"record": "cal-1", "equipment": "past-1", "lag_days": 35, "previous_due_on": "2026-08-01"}
    ]
    assert equipment["on_time_bp"] == 8000


def test_coverage_at_period_end(seeded: SeedStore) -> None:
    seed_calibrations(seeded)
    cover = _section(calibration_analytics_report(seeded, "2026-09"), "coverage")
    assert (cover["register_equipment"], cover["retired_excluded"]) == (7, 1)
    assert (cover["covered"], cover["expired"], cover["failed_latest"]) == (4, 1, 1)
    assert cover["cover_bp"] == 5714
    assert cover["never_calibrated"] == ["fridge-1"]
    assert cover["first_calibration_after_end"] == ["fridge-1"]
    assert cover["expired_register"] == [
        {
            "equipment": "pack-1",
            "result": "pass",
            "calibrated_on": "2025-10-01",
            "due_on": "2026-04-01",
            "days_overdue": 182,
        }
    ]
    assert cover["failed_register"] == [
        {
            "equipment": "vat-1",
            "result": "fail",
            "calibrated_on": "2026-09-01",
            "due_on": "2026-10-01",
        }
    ]
    assert cover["due_buckets"] == {
        "within_30": 0,
        "days_31_90": 0,
        "days_91_180": 3,
        "over_180": 1,
    }
    assert cover["soonest_due"] == {"equipment": "past-1", "due_on": "2027-03-05", "days_left": 156}
    assert cover["by_kind"]["other"] == {
        "equipment": 2,
        "covered": 2,
        "expired": 0,
        "failed": 0,
        "never": 0,
        "cover_bp": 10000,
    }
    assert cover["by_kind"]["vat"]["failed"] == 1
    assert cover["by_kind"]["refrigeration"]["never"] == 1


def test_previous_empty_gaps_and_invalid(seeded: SeedStore) -> None:
    seed_calibrations(seeded)
    report = calibration_analytics_report(seeded, "2026-09")
    assert report["previous"] == {
        "records": 2,
        "pass_bp": 0,
        "pass_bp_delta_bp": None,
        "records_delta_bp": 20000,
        "fail_bp": 5000,
    }
    empty = calibration_analytics_report(seeded, "2026-11")
    assert _section(empty, "records")["count"] == 0
    assert _section(empty, "records")["pass_bp"] is None
    assert _section(empty, "providers")["top_provider"] is None
    assert _section(empty, "coverage")["covered"] == 5  # fridge calibrated in Oct
    assert empty["gaps"] == {
        "cost_cents": None, "downtime_minutes": None, "as_found_error": None,
        "technician": None, "standard_reference": None, "measured_values": None,
    }  # fmt: skip
    basis = empty["basis"]
    assert isinstance(basis, dict) and "previous recorded due_on" in str(basis["lateness"])
    with refuses("invalid_period"):
        calibration_analytics_report(seeded, "2026-9")


def test_calibration_analytics_cli(cli_admin: Cli) -> None:
    operations = cli_admin.group("operations")
    out = operations.json("calibration-analytics", "2026-09")
    assert out["records"]["count"] == 0
    operations.add("equipment", "scale-cli", name="Scale", kind="other")
    operations.add("calibration-record", "cal-cli", equipment="scale-cli",
                   calibrated_on="2026-09-05", due_on="2027-03-05", result="pass",
                   certificate_reference="CAL-CLI", provider="CalCo")  # fmt: skip
    out = operations.json("calibration-analytics", "2026-09")
    assert out["records"]["count"] == 1
    assert out["records"]["pass_bp"] == 10000
    assert out["coverage"]["covered"] == 1
    assert out["equipment"]["first_calibrations"] == 1
