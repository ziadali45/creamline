"""HACCP/lab period analytics: due cohort, lateness, recurrence, limits."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, refuses
from test_safety import seed_haccp, seed_result, seed_sample

from creamline.domain_haccp_lab_analytics import haccp_lab_report

# code, checkpoint, area, due, interval, result, checked, action, status
_CHECKS = [
    ("chk-aug-1", "past-temp", "pasteurisation", "2026-08-03", 0,
     "pass", "2026-08-03", None, "done"),
    ("chk-aug-2", "seal-check", "packaging", "2026-08-10", 0,
     "fail", "2026-08-12", "replaced seal", "done"),
    ("chk-1", "past-temp", "pasteurisation", "2026-09-01", 7, "pass", "2026-09-01", None, "done"),
    ("chk-3", "seal-check", "packaging", "2026-09-05", 0,
     "fail", "2026-09-09", "replaced seal", "done"),
    ("chk-4", "seal-check", "packaging", "2026-09-19", 0,
     "pass", "2026-09-19", "tightened seal", "done"),
    ("chk-5", "brine-strength", "vat", "2026-09-12", 14, "pass", "2026-09-10", None, "done"),
    ("chk-6", "cold-room-temp", "cold_store", "2026-09-15", 0, "pending", None, None, "pending"),
    ("chk-7", "intake-screen", "intake", "2026-09-20", 0, "pending", None, None, "skipped"),
    ("chk-8", "vat-ph", "vat", "2026-09-25", 30, "pass", "2026-09-27", None, "done"),
    ("chk-9", "vat-turn", "vat", "2026-09-28", 7, "pass", "2026-09-28", None, "pending"),
    ("chk-10", "rinse-temp", "packaging", "2026-09-06", 7, "pass", "2026-09-06", None, "done"),
]  # fmt: skip
# code, source_type, source_code, sampled, sampler, status
_SAMPLES = [
    ("smp-0", "lot", "lot-0", "2026-08-20", QA, "reported"),
    ("smp-1", "lot", "lot-1", "2026-09-02", QA, "reported"),
    ("smp-2", "lot", "lot-1", "2026-09-09", QA, "reported"),
    ("smp-3", "silo", "silo-1", "2026-09-03", "maker", "testing"),
    ("smp-4", "wheel", "wheel-7", "2026-09-10", None, "received"),
    ("smp-5", "environment", "env-1", "2026-09-16", QA, "reported"),
    ("smp-6", "intake", "load-9", "2026-09-17", "maker", "void"),
    ("smp-7", "lot", "lot-2", "2026-09-23", QA, "reported"),
]  # fmt: skip
# code, sample, analyte, value, limit, unit, status
_RESULTS = [
    ("res-0a", "smp-0", "listeria", 0, 0, "cfu/g", "recorded"),
    ("res-0b", "smp-0", "ecoli", 120, 100, "cfu/g", "recorded"),
    ("res-1", "smp-1", "listeria", 0, 0, "cfu/g", "verified"),
    ("res-2", "smp-1", "ecoli", 40, 100, "cfu/g", "recorded"),
    ("res-3", "smp-1", "ecoli", 90, 100, "cfu/g", "recorded"),
    ("res-4", "smp-2", "salmonella", 3, 0, "cfu/g", "recorded"),
    ("res-5", "smp-2", "bacterial", 150000, 100000, "cfu/ml", "verified"),
    ("res-6", "smp-3", "somatic_cell", 180000, 200000, "cells/ml", "recorded"),
    ("res-7", "smp-7", "moisture", 380, 400, "g/kg", "verified"),
    ("res-8", "smp-7", "fat", 320, 300, "g/kg", "recorded"),
    ("res-9", "smp-7", "bacterial", 50000, 100000, "cfu/g", "recorded"),
    ("res-10", "smp-6", "antibiotic", 5, 10, "ug/kg", "recorded"),
    ("res-11", "smp-2", "antibiotic", 12, 10, None, "recorded"),
    ("res-12", "smp-1", "moisture", 500, 400, "g/kg", "void"),
]  # fmt: skip


def seed_haccp_lab(seeded: SeedStore) -> None:
    for code, checkpoint, area, due, interval, result, checked, action, status in _CHECKS:
        seed_haccp(
            seeded, code, checkpoint=checkpoint, area=area, due_on=due,
            interval_days=interval, result=result, checked_on=checked,
            corrective_action=action,
        )  # fmt: skip
        if status != "pending":
            seeded.move("haccp_check", code, status)
    # The rinse successor (due 2026-09-13) is skipped, so chk-10's
    # recurrence is no longer on the books; chk-3's action is cleared
    # after completion, a row the transition itself would refuse.
    seeded.move("haccp_check", "rinse-temp-2", "skipped")
    seeded.update("haccp_check", "chk-3", corrective_action=None)
    for code, source_type, source_code, sampled, sampler, status in _SAMPLES:
        seed_sample(
            seeded, code, source_type=source_type, source_code=source_code,
            sampled_on=sampled, sampler=sampler,
        )  # fmt: skip
        if status in ("testing", "reported"):
            seeded.move("lab_sample", code, "testing")
        if status == "reported":
            seeded.move("lab_sample", code, "reported")
    for code, sample, analyte, value, limit, unit, status in _RESULTS:
        seed_result(
            seeded, code, sample=sample, analyte=analyte, result_value=value,
            limit_value=limit, unit=unit, passed=int(value <= limit),
        )  # fmt: skip
        if status == "verified":
            seeded.move("lab_result", code, "verified", actor=QA)
        elif status == "void":
            seeded.move("lab_result", code, "void")
    seeded.move("lab_sample", "smp-6", "void")


def _section(report: dict[str, object], name: str) -> dict[str, object]:
    found = report[name]
    assert isinstance(found, dict)
    return found


def _dist(count: int, total: int, mean: int, median: int, low: int, high: int) -> dict:
    return {"count": count, "total": total, "mean": mean, "median": median,
            "min": low, "max": high}  # fmt: skip


def _cohort(due: int, done: int, pass_bp: int | None, open_end: int, skipped: int) -> dict:
    return {"due": due, "done": done, "pass_bp": pass_bp,
            "open_at_period_end": open_end, "skipped": skipped}  # fmt: skip


def _analyte(
    results: int,
    failures: int,
    failure_bp: int,
    verified_bp: int,
    max_utilisation_bp: int | None,
    zero_limit_results: int,
) -> dict:
    return {"results": results, "failures": failures, "failure_bp": failure_bp,
            "verified_bp": verified_bp, "max_utilisation_bp": max_utilisation_bp,
            "zero_limit_results": zero_limit_results}  # fmt: skip


def _source(
    samples: int, reported: int, results: int, failures: int, failure_bp: int | None
) -> dict:
    return {"samples": samples, "reported": reported, "results": results,
            "failures": failures, "failure_bp": failure_bp}  # fmt: skip


def test_check_cohort_lateness_and_recurrence(seeded: SeedStore) -> None:
    seed_haccp_lab(seeded)
    checks = _section(haccp_lab_report(seeded, "2026-09"), "checks")
    # 11 seeded September dues plus successors past-temp-3 (09-08),
    # brine-strength-2 (09-26) and rinse-temp-2 (09-13, skipped);
    # vat-ph-2 falls in October. Seeded dues are 10, so cohort is 13
    # only if every successor lands in period -- vat-ph's does not.
    assert checks["count"] == 12
    assert checks["by_status"] == {"done": 6, "pending": 4, "skipped": 2}
    assert checks["by_area"] == {
        "cold_store": 1, "intake": 1, "packaging": 4, "pasteurisation": 2, "vat": 4,
    }  # fmt: skip
    assert checks["by_result"] == {"fail": 1, "pass": 6, "pending": 5}
    assert checks["areas_without_due_checks"] == ["aging"]
    assert checks["area_cells"] == {
        "cold_store": _cohort(1, 0, None, 1, 0),
        "intake": _cohort(1, 0, None, 0, 1),
        "packaging": _cohort(4, 3, 6667, 0, 1),
        "pasteurisation": _cohort(2, 1, 10000, 1, 0),
        "vat": _cohort(4, 2, 10000, 2, 0),
    }  # fmt: skip
    assert (checks["done"], checks["passed"], checks["failed"]) == (6, 5, 1)
    assert checks["pass_bp"] == 8333
    assert checks["failed_checks"] == ["chk-3"]
    assert checks["fail_without_corrective_action"] == ["chk-3"]
    assert checks["pass_with_corrective_action"] == ["chk-4"]
    assert checks["lateness_days"] == _dist(6, 4, 0, 0, -2, 4)
    assert checks["on_time_bp"] == 6667
    assert checks["done_late"] == ["chk-3", "chk-8"]
    assert checks["done_early"] == ["chk-5"]
    assert checks["done_without_checked_on"] == []
    assert checks["checked_on_without_done"] == ["chk-9"]
    assert checks["open_at_period_end"] == 4
    assert checks["open_age_days"] == _dist(4, 43, 10, 9, 2, 22)
    assert checks["open_over_stale_days"] == 2
    assert checks["skipped_checks"] == ["chk-7", "rinse-temp-2"]
    assert checks["checkpoints"] == 8
    assert checks["repeat_checkpoints"] == [
        "brine-strength", "past-temp", "rinse-temp", "seal-check",
    ]  # fmt: skip
    assert checks["interval_days"] == _dist(8, 93, 11, 7, 7, 30)
    assert checks["one_off_checks"] == 4
    assert checks["recurring_done"] == 4
    assert checks["recurrence_cover_bp"] == 7500
    assert checks["recurring_without_successor"] == ["chk-10"]
    assert checks["by_due_weekday"] == {
        "friday": 1, "monday": 1, "saturday": 4, "sunday": 3, "tuesday": 3,
    }  # fmt: skip
    assert checks["repeat_checkpoint_cells"] == {
        "brine-strength": _cohort(2, 1, 10000, 1, 0),
        "past-temp": _cohort(2, 1, 10000, 1, 0),
        "rinse-temp": _cohort(2, 1, 10000, 0, 1),
        "seal-check": _cohort(2, 2, 5000, 0, 0),
    }  # fmt: skip
    assert checks["checkpoints_with_failures"] == ["seal-check"]
    assert checks["checkpoints_fully_done"] == ["seal-check", "vat-ph"]
    assert checks["fail_bp_of_done"] == 1667
    assert checks["active_due_days"] == 12
    assert checks["due_day_gaps"] == _dist(11, 27, 2, 2, 1, 5)
    assert checks["previous_count"] == 2
    assert checks["previous_pass_bp"] == 5000
    assert checks["pass_bp_delta_bp"] == 6666


def test_lab_cohort_limits_and_cross_checks(seeded: SeedStore) -> None:
    seed_haccp_lab(seeded)
    lab = _section(haccp_lab_report(seeded, "2026-09"), "lab")
    assert (lab["samples"], lab["void_samples"]) == (6, 1)
    assert lab["by_status"] == {"received": 1, "reported": 4, "testing": 1}
    assert lab["by_source_type"] == {"environment": 1, "lot": 3, "silo": 1, "wheel": 1}
    assert lab["source_cells"] == {
        "environment": _source(1, 1, 0, 0, None),
        "lot": _source(3, 3, 9, 4, 4444),
        "silo": _source(1, 0, 1, 0, 0),
        "wheel": _source(1, 0, 0, 0, None),
    }  # fmt: skip
    assert lab["source_types_not_seen"] == ["intake"]
    assert lab["distinct_sources"] == 5
    assert lab["repeat_sources"] == ["lot-1"]
    assert lab["top_sampler"] == {"name": QA, "samples": 4, "share_bp": 8000}
    assert lab["sampler_cells"] == {
        "maker": _source(1, 0, 1, 0, 0),
        QA: _source(4, 4, 9, 4, 4444),
    }  # fmt: skip
    assert lab["top_analyte_by_failures"] == {
        "name": "antibiotic", "failures": 1, "share_bp": 2500,
    }  # fmt: skip
    assert lab["samples_without_sampler"] == ["smp-4"]
    assert lab["reported_without_results"] == ["smp-5"]
    assert lab["samples_without_results"] == ["smp-4", "smp-5"]
    assert lab["results_on_unreported_samples"] == ["res-6"]
    assert (lab["results"], lab["void_results"], lab["results_on_void_samples"]) == (10, 1, 1)
    assert lab["by_result_status"] == {"recorded": 7, "verified": 3}
    assert lab["verified_bp"] == 3000
    assert (lab["failures"], lab["failure_bp"]) == (4, 4000)
    assert lab["analyte_cells"] == {
        "antibiotic": _analyte(1, 1, 10000, 0, 12000, 0),
        "bacterial": _analyte(2, 1, 5000, 5000, 15000, 0),
        "ecoli": _analyte(2, 0, 0, 0, 9000, 0),
        "fat": _analyte(1, 1, 10000, 0, 10666, 0),
        "listeria": _analyte(1, 0, 0, 10000, None, 1),
        "moisture": _analyte(1, 0, 0, 10000, 9500, 0),
        "salmonella": _analyte(1, 1, 10000, 0, None, 1),
        "somatic_cell": _analyte(1, 0, 0, 0, 9000, 0),
    }  # fmt: skip
    assert lab["analytes_not_seen"] == []
    assert lab["utilisation_bp"] == _dist(8, 74166, 9270, 9250, 4000, 15000)
    assert lab["zero_limit_results"] == 2
    assert lab["zero_limit_failures"] == ["res-4"]
    assert lab["near_limit_passes"] == ["res-3", "res-6", "res-7"]
    assert lab["failures_by_excess"] == [
        {"code": "res-5", "analyte": "bacterial", "excess": 50000, "utilisation_bp": 15000},
        {"code": "res-8", "analyte": "fat", "excess": 20, "utilisation_bp": 10666},
        {"code": "res-4", "analyte": "salmonella", "excess": 3, "utilisation_bp": None},
        {"code": "res-11", "analyte": "antibiotic", "excess": 2, "utilisation_bp": 12000},
    ]  # fmt: skip
    assert lab["results_without_unit"] == ["res-11"]
    assert lab["analytes_with_mixed_units"] == ["bacterial"]
    assert lab["samples_with_duplicate_analyte"] == ["smp-1"]
    assert lab["results_per_sample"] == _dist(6, 10, 1, 2, 0, 3)
    assert lab["samples_with_results"] == 4
    assert lab["samples_with_failures"] == ["smp-2", "smp-7"]
    assert lab["sample_failure_bp"] == 5000
    assert lab["active_sample_days"] == 6
    assert lab["sample_day_gaps"] == _dist(5, 21, 4, 6, 1, 7)
    assert lab["previous_samples"] == 1
    assert lab["previous_failure_bp"] == 5000
    assert lab["failure_bp_delta_bp"] == -2000


def test_empty_period_gaps_and_invalid_period(seeded: SeedStore) -> None:
    seed_haccp_lab(seeded)
    report = haccp_lab_report(seeded, "2026-11")
    checks, lab = _section(report, "checks"), _section(report, "lab")
    assert report["period"] == "2026-11"
    assert checks["count"] == 0  # vat-ph-2 is due 2026-10-25, not November
    assert lab["samples"] == 0
    assert lab["failure_bp"] is None
    assert lab["analytes_not_seen"] == [
        "antibiotic", "bacterial", "ecoli", "fat",
        "listeria", "moisture", "salmonella", "somatic_cell",
    ]  # fmt: skip
    assert report["gaps"] == {
        "checker": None, "check_duration_minutes": None,
        "sample_turnaround_hours": None, "lab_method": None, "retest_of": None,
    }  # fmt: skip
    basis = _section(report, "basis")
    assert "zero apart" in str(basis["utilisation_bp"])
    with refuses("invalid_period"):
        haccp_lab_report(seeded, "2026-13")


def test_august_period_reads_previous_cohorts(seeded: SeedStore) -> None:
    seed_haccp_lab(seeded)
    report = haccp_lab_report(seeded, "2026-08")
    checks, lab = _section(report, "checks"), _section(report, "lab")
    assert checks["count"] == 2
    assert checks["pass_bp"] == 5000
    assert checks["previous_count"] == 0
    assert checks["pass_bp_delta_bp"] is None
    assert (lab["samples"], lab["results"], lab["failures"]) == (1, 2, 1)
    assert lab["previous_failure_bp"] is None


def test_haccp_lab_analytics_cli(cli_admin: Cli) -> None:
    safety = cli_admin.group("safety")
    out = safety.json("haccp-lab-analytics", "2026-09")
    assert out["period"] == "2026-09"
    assert out["checks"]["count"] == 0
    assert out["lab"]["samples"] == 0
    safety.add(
        "haccp-check", "chk-cli", checkpoint="past-temp", area="pasteurisation",
        due_on="2026-09-05", interval_days=7,
    )  # fmt: skip
    safety.add(
        "lab-sample", "smp-cli", source_type="lot", source_code="lot-1",
        sampled_on="2026-09-03", sampler="quinn",
    )  # fmt: skip
    safety.add(
        "lab-result", "res-cli", sample="smp-cli", analyte="ecoli",
        result_value=40, limit_value=100, unit="cfu/g", passed=1,
    )  # fmt: skip
    out = safety.json("haccp-lab-analytics", "2026-09")
    assert out["checks"]["count"] == 1
    assert out["checks"]["open_at_period_end"] == 1
    assert out["lab"]["samples"] == 1
    assert out["lab"]["results"] == 1
    assert out["lab"]["failures"] == 0
    assert out["lab"]["results_on_unreported_samples"] == ["res-cli"]


def test_october_cohort_is_the_vat_ph_successor(seeded: SeedStore) -> None:
    seed_haccp_lab(seeded)
    checks = _section(haccp_lab_report(seeded, "2026-10"), "checks")
    assert checks["count"] == 1
    assert checks["by_status"] == {"pending": 1}
    assert checks["by_area"] == {"vat": 1}
    assert checks["interval_days"] == _dist(1, 30, 30, 30, 30, 30)
    assert checks["open_at_period_end"] == 1
    assert checks["open_age_days"] == _dist(1, 6, 6, 6, 6, 6)
    assert checks["previous_count"] == 12
    assert checks["previous_pass_bp"] == 8333
    assert checks["pass_bp"] is None
    assert checks["pass_bp_delta_bp"] is None


def test_october_lab_previous_is_september(seeded: SeedStore) -> None:
    seed_haccp_lab(seeded)
    lab = _section(haccp_lab_report(seeded, "2026-10"), "lab")
    assert lab["samples"] == 0
    assert lab["results"] == 0
    assert lab["previous_samples"] == 6
    assert lab["previous_failure_bp"] == 4000
    assert lab["failure_bp"] is None
    assert lab["failure_bp_delta_bp"] is None
    assert lab["top_sampler"] is None
    assert lab["source_cells"] == {}
