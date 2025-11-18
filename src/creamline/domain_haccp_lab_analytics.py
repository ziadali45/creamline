"""HACCP check and lab sample/result analytics for one period.

The safety summary lists all-time lab failures and pending checks
past due as they stand; this is the period computation behind
them. Checks are due in the period, status as it stands, lateness
checked_on against due_on. Samples are sampled in the period,
void beside; results follow their sample cohort. Utilisation is
result as basis points of limit over positive limits only; a
zero limit has no margin, so those results count apart. A fail
without a corrective action and a reported sample without
results are cross-checked, not assumed away. Gaps ``None``:
checker, duration, turnaround, method, retest linkage.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    codes_where,
    distribution,
    grouped_by,
    in_period,
    period_report,
    period_rows,
    ratio_bp_or_none,
    sorted_codes,
    sorted_counts,
    top_of,
)  # fmt: skip
from creamline.units import WEEKDAYS, date_of, delta_bp, int_field, period_bounds, previous_period

_BASIS = {
    "checks": "due in period, status as stands; lateness checked_on minus due_on",
    "samples": "sampled in period, void beside; results follow the sample cohort",
    "utilisation_bp": "result x10000 over limit, positive limits only; zero apart",
    "recurrence": "done interval check whose checkpoint has a later round still open",
    "gaps": "checker, duration, turnaround, method, retest linkage None",
}
_AREAS = ("intake", "pasteurisation", "vat", "aging", "packaging", "cold_store")
_SOURCES = ("intake", "silo", "wheel", "lot", "environment")
_ANALYTES = ("listeria", "salmonella", "ecoli", "somatic_cell",
             "bacterial", "antibiotic", "moisture", "fat")  # fmt: skip
_NEAR_LIMIT_BP, _OPEN_STALE_DAYS = 8000, 7
_GAPS = dict.fromkeys(("checker", "check_duration_minutes", "sample_turnaround_hours",
                       "lab_method", "retest_of"))  # fmt: skip


def _delta(current: int | None, previous: int | None) -> int | None:
    return None if current is None or previous is None else delta_bp(current, previous)


def _span_days(row: Record, start: str, end: str) -> int | None:
    first, last = date_of(row.get(start)), date_of(row.get(end))
    return (last - first).days if first and last else None


def _utilisation_bp(row: Record) -> int | None:
    limit = int_field(row, "limit_value")
    return int_field(row, "result_value") * 10_000 // limit if limit else None


def _has_action(row: Record) -> bool:
    return bool(str(row.get("corrective_action") or "").strip())


def _cohort_cell(group: list[Record], end: date) -> dict[str, object]:
    done = [row for row in group if row["status"] == "done"]
    passed = sum(1 for row in done if row["result"] == "pass")
    return {
        "due": len(group), "done": len(done),
        "pass_bp": ratio_bp_or_none(passed, len(done)),
        "open_at_period_end": sum(
            1 for row in group
            if row["status"] in ("pending", "overdue") and str(row["due_on"]) <= end.isoformat()
        ),
        "skipped": sum(1 for row in group if row["status"] == "skipped"),
    }  # fmt: skip


def _check_figures(store: Store, period: str, end: date) -> dict[str, object]:
    cohort = period_rows(store, "haccp_check", "due_on", period)
    every = store.all_records("haccp_check")
    done = [row for row in cohort if row["status"] == "done"]
    passed = [row for row in done if row["result"] == "pass"]
    failed = [row for row in done if row["result"] == "fail"]
    lateness = [d for r in done if (d := _span_days(r, "due_on", "checked_on")) is not None]
    open_rows = [r for r in cohort if r["status"] in ("pending", "overdue")
                 and str(r["due_on"]) <= end.isoformat()]  # fmt: skip
    ages = [(end - due).days for row in open_rows if (due := date_of(row["due_on"]))]
    siblings = grouped_by(every, "checkpoint")
    recurring = [row for row in done if int_field(row, "interval_days")]
    covered = [row for row in recurring if any(
        str(o["due_on"]) > str(row["due_on"]) and o["status"] in ("pending", "overdue")
        for o in siblings[str(row["checkpoint"])])]  # fmt: skip
    by_checkpoint = grouped_by(cohort, "checkpoint")
    previous = in_period(every, "due_on", previous_period(period))
    previous_done = [row for row in previous if row["status"] == "done"]
    previous_pass = ratio_bp_or_none(
        sum(1 for r in previous_done if r["result"] == "pass"), len(previous_done)
    )
    pass_bp = ratio_bp_or_none(len(passed), len(done))
    due_days = sorted({str(row["due_on"]) for row in cohort})
    gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in pairwise(due_days)]
    figures: dict[str, object] = {
        "count": len(cohort), "by_status": sorted_counts(cohort, "status"),
        "by_area": sorted_counts(cohort, "area"),
        "by_result": sorted_counts(cohort, "result"),
        "area_cells": cells_of(grouped_by(cohort, "area"), lambda g: _cohort_cell(g, end)),
        "areas_without_due_checks": sorted(set(_AREAS) - {str(r["area"]) for r in cohort}),
        "done": len(done), "passed": len(passed), "failed": len(failed),
        "pass_bp": pass_bp, "fail_bp_of_done": ratio_bp_or_none(len(failed), len(done)),
        "failed_checks": sorted_codes(failed),
        "fail_without_corrective_action": codes_where(failed, lambda r: not _has_action(r)),
        "pass_with_corrective_action": codes_where(passed, _has_action),
        "lateness_days": distribution(lateness),
        "on_time_bp": ratio_bp_or_none(sum(1 for d in lateness if d <= 0), len(lateness)),
        "done_late": sorted_codes(
            [r for r in done if (_span_days(r, "due_on", "checked_on") or 0) > 0]),
        "done_early": sorted_codes(
            [r for r in done if (_span_days(r, "due_on", "checked_on") or 0) < 0]),
        "done_without_checked_on": codes_where(done, lambda r: not r.get("checked_on")),
        "checked_on_without_done": codes_where(
            cohort, lambda r: bool(r.get("checked_on")) and r["status"] != "done"),
        "open_at_period_end": len(open_rows), "open_age_days": distribution(ages),
        "open_over_stale_days": sum(1 for age in ages if age > _OPEN_STALE_DAYS),
        "skipped_checks": codes_where(cohort, lambda r: r["status"] == "skipped"),
        "checkpoints": len(by_checkpoint),
        "repeat_checkpoints": sorted(n for n, g in by_checkpoint.items() if len(g) >= 2),
        "checkpoints_with_failures": sorted({str(r["checkpoint"]) for r in failed}),
        "repeat_checkpoint_cells": cells_of(
            {n: g for n, g in by_checkpoint.items() if len(g) >= 2},
            lambda g: _cohort_cell(g, end)),
        "checkpoints_fully_done": sorted(
            n for n, g in by_checkpoint.items() if all(r["status"] == "done" for r in g)),
        "interval_days": distribution(
            int_field(r, "interval_days") for r in cohort if int_field(r, "interval_days")),
        "one_off_checks": sum(1 for r in cohort if not int_field(r, "interval_days")),
        "recurring_done": len(recurring),
        "recurrence_cover_bp": ratio_bp_or_none(len(covered), len(recurring)),
        "recurring_without_successor": sorted_codes(
            [r for r in recurring if str(r["code"]) not in {str(c["code"]) for c in covered}]),
        "by_due_weekday": sorted_counts(
            cohort, lambda r: WEEKDAYS[day.weekday()] if (day := date_of(r["due_on"])) else ""),
        "active_due_days": len(due_days), "due_day_gaps": distribution(gaps),
        "previous_count": len(previous), "previous_pass_bp": previous_pass,
        "pass_bp_delta_bp": _delta(pass_bp, previous_pass),
    }  # fmt: skip
    return figures


def _source_cell(group: list[Record], results: dict[str, list[Record]]) -> dict[str, object]:
    held = [row for sample in group for row in results.get(str(sample["code"]), [])]
    live = [row for row in held if row["status"] != "void"]
    failures = sum(1 for row in live if not row["passed"])
    return {
        "samples": len(group),
        "reported": sum(1 for row in group if row["status"] == "reported"),
        "results": len(live), "failures": failures,
        "failure_bp": ratio_bp_or_none(failures, len(live)),
    }  # fmt: skip


def _analyte_cell(group: list[Record]) -> dict[str, object]:
    failures = sum(1 for row in group if not row["passed"])
    utils = [bp for row in group if (bp := _utilisation_bp(row)) is not None]
    return {
        "results": len(group), "failures": failures,
        "failure_bp": ratio_bp_or_none(failures, len(group)),
        "verified_bp": ratio_bp_or_none(
            sum(1 for row in group if row["status"] == "verified"), len(group)),
        "max_utilisation_bp": max(utils, default=None),
        "zero_limit_results": len(group) - len(utils),
    }  # fmt: skip


def _live_results(by_sample: dict[str, list[Record]], sample: Record) -> list[Record]:
    return [x for x in by_sample.get(str(sample["code"]), []) if x["status"] != "void"]


def _lab_figures(store: Store, period: str) -> dict[str, object]:
    dated = period_rows(store, "lab_sample", "sampled_on", period)
    live = [row for row in dated if row["status"] != "void"]
    by_sample = grouped_by(store.all_records("lab_result"), "sample")
    held = [row for sample in live for row in by_sample.get(str(sample["code"]), [])]
    results = [row for row in held if row["status"] != "void"]
    failures = [row for row in results if not row["passed"]]
    utils = [bp for row in results if (bp := _utilisation_bp(row)) is not None]
    samplers = sorted_counts([r for r in live if r.get("sampler")], "sampler")
    by_source_code = grouped_by(live, "source_code")
    analyte_units = {a: {str(r.get("unit") or "") for r in g}
                     for a, g in grouped_by(results, "analyte").items()}  # fmt: skip
    duplicates = sorted(
        str(s["code"])
        for s in live
        if len({str(r["analyte"]) for r in _live_results(by_sample, s)})
        < len(_live_results(by_sample, s))
    )
    previous_samples = [r for r in in_period(
        store.all_records("lab_sample"), "sampled_on", previous_period(period))
        if r["status"] != "void"]  # fmt: skip
    previous_results = [r for s in previous_samples for r in _live_results(by_sample, s)]
    previous_failure = ratio_bp_or_none(
        sum(1 for r in previous_results if not r["passed"]), len(previous_results)
    )
    failure_bp = ratio_bp_or_none(len(failures), len(results))
    sampled_days = sorted({str(row["sampled_on"]) for row in live})
    gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days
            for a, b in pairwise(sampled_days)]  # fmt: skip
    sample_status = {str(row["code"]): str(row["status"]) for row in live}
    ranked = sorted(
        failures,
        key=lambda r: (
            -(int_field(r, "result_value") - int_field(r, "limit_value")),
            str(r["code"]),
        ),
    )
    with_results = [s for s in live if _live_results(by_sample, s)]
    figures: dict[str, object] = {
        "samples": len(live), "void_samples": len(dated) - len(live),
        "by_status": sorted_counts(live, "status"),
        "by_source_type": sorted_counts(live, "source_type"),
        "source_cells": cells_of(
            grouped_by(live, "source_type"), lambda g: _source_cell(g, by_sample)),
        "source_types_not_seen": sorted(set(_SOURCES) - {str(r["source_type"]) for r in live}),
        "distinct_sources": len(by_source_code),
        "repeat_sources": sorted(n for n, g in by_source_code.items() if len(g) >= 2),
        "top_sampler": top_of(samplers, sum(samplers.values()), "samples"),
        "sampler_cells": cells_of(
            grouped_by([r for r in live if r.get("sampler")], "sampler"),
            lambda g: _source_cell(g, by_sample)),
        "top_analyte_by_failures": top_of(
            {a: sum(1 for r in g if not r["passed"])
             for a, g in grouped_by(results, "analyte").items()},
            len(failures), "failures"),
        "samples_without_sampler": codes_where(live, lambda r: not r.get("sampler")),
        "reported_without_results": codes_where(
            live, lambda r: r["status"] == "reported" and not _live_results(by_sample, r)),
        "samples_without_results": codes_where(
            live, lambda r: not _live_results(by_sample, r)),
        "results_on_unreported_samples": sorted_codes(
            [r for r in results if sample_status[str(r["sample"])] != "reported"]),
        "results": len(results), "void_results": len(held) - len(results),
        "results_on_void_samples": sum(
            len(_live_results(by_sample, s)) for s in dated if s["status"] == "void"),
        "by_result_status": sorted_counts(results, "status"),
        "verified_bp": ratio_bp_or_none(
            sum(1 for r in results if r["status"] == "verified"), len(results)),
        "failures": len(failures), "failure_bp": failure_bp,
        "analyte_cells": cells_of(grouped_by(results, "analyte"), _analyte_cell),
        "analytes_not_seen": sorted(set(_ANALYTES) - {str(r["analyte"]) for r in results}),
        "utilisation_bp": distribution(utils),
        "zero_limit_results": len(results) - len(utils),
        "zero_limit_failures": codes_where(failures, lambda r: not int_field(r, "limit_value")),
        "near_limit_passes": codes_where(
            results, lambda r: bool(r["passed"]) and (_utilisation_bp(r) or 0) >= _NEAR_LIMIT_BP),
        "failures_by_excess": [
            {"code": str(r["code"]), "analyte": str(r["analyte"]),
             "excess": int_field(r, "result_value") - int_field(r, "limit_value"),
             "utilisation_bp": _utilisation_bp(r)} for r in ranked],
        "results_without_unit": codes_where(results, lambda r: not r.get("unit")),
        "analytes_with_mixed_units": sorted(a for a, u in analyte_units.items() if len(u) > 1),
        "samples_with_duplicate_analyte": duplicates,
        "results_per_sample": distribution(len(_live_results(by_sample, s)) for s in live),
        "samples_with_results": len(with_results),
        "samples_with_failures": sorted({str(r["sample"]) for r in failures}),
        "sample_failure_bp": ratio_bp_or_none(
            len({str(r["sample"]) for r in failures}), len(with_results)),
        "active_sample_days": len(sampled_days), "sample_day_gaps": distribution(gaps),
        "previous_samples": len(previous_samples),
        "previous_failure_bp": previous_failure,
        "failure_bp_delta_bp": _delta(failure_bp, previous_failure),
    }  # fmt: skip
    return figures


def haccp_lab_report(store: Store, period: str) -> dict[str, object]:
    """Period HACCP due cohort and lab sample/result computation."""
    _start, end = period_bounds(period)
    return period_report(
        period, basis=_BASIS, checks=_check_figures(store, period, end),
        lab=_lab_figures(store, period), gaps=_GAPS,
    )  # fmt: skip
