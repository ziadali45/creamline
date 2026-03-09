"""Moulding yield analytics: capture, trim, press and brine load.

Runs moulded in the period are the cohort (abandoned apart).
Capture groups runs by vat batch over that batch's recorded
actual cheese grams, so two runs share one denominator; zero
actual is unrecorded, named and excluded. Trim is total grams
against mould_count x target wheel weight. Gaps: no labour or
price field, so both are None and press minutes are machine
time; removed_on is a date, so duration is whole days and late
means days x 24 exceeds planned_hours; period immersions may
belong to earlier runs, so volume and cohort coverage are apart.
Wheel current weight is affinage, unread; discarded is reject.
"""

from __future__ import annotations

from collections.abc import Callable

from creamline.declarations import Record
from creamline.domain_moulding import immersion_due_on, in_brine_band
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    codes_of,
    cohort_head,
    count_where,
    distribution,
    grouped_by,
    in_period,
    missing_codes,
    ordered_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sorted_counts,
    total_of,
)
from creamline.units import date_of, mean_of, per_of, period_bounds, stored_int_field

_MOULDING_BASIS = {
    "capture": "moulded grams per batch over actual_cheese_grams; zero named, excluded",
    "immersion_duration": "whole days; late when days x 24 exceeds planned_hours",
    "labour_and_value": "no labour/price field; both None, press minutes are machine time",
}


def _nominal(rows: list[Record]) -> int:
    return sum(
        stored_int_field(row, "mould_count") * stored_int_field(row, "wheel_weight_grams")
        for row in rows
    )


def _run_cells(groups: dict[str, list[Record]]) -> dict[str, dict[str, object]]:
    measures: dict[str, Callable[[list[Record]], object]] = {
        "runs": len,
        "wheels": lambda rows: total_of(rows, "mould_count"),
        "total_grams": lambda rows: total_of(rows, "total_grams"),
        "mean_wheel_grams": lambda rows: (
            total_of(rows, "total_grams") // max(1, total_of(rows, "mould_count"))
        ),
        "trim_delta_bp": lambda rows: ratio_bp_or_none(
            total_of(rows, "total_grams") - _nominal(rows), _nominal(rows)
        ),
    }
    return cells_of(groups, lambda rows: {n: m(rows) for n, m in measures.items()})


def _capture(runs: list[Record], batches: dict[str, Record]) -> dict[str, object]:
    by_batch = grouped_by(runs, "batch")
    known = {
        c: r for c, r in by_batch.items() if stored_int_field(batches[c], "actual_cheese_grams")
    }
    moulded = sum(total_of(rows, "total_grams") for rows in known.values())
    actual = total_of([batches[code] for code in known], "actual_cheese_grams")
    return {
        "batches": len(by_batch),
        "batches_with_actual": len(known),
        "runs_on_unrecorded_batch": sorted(
            str(row["code"]) for code, rows in by_batch.items() if code not in known for row in rows
        ),
        "moulded_grams_known": moulded,
        "batch_actual_grams": actual,
        "capture_bp": ratio_bp_or_none(moulded, actual),
        "unmoulded_grams": actual - moulded,
        "over_captured_batches": sorted(
            code
            for code, rows in known.items()
            if total_of(rows, "total_grams")
            > stored_int_field(batches[code], "actual_cheese_grams")
        ),
    }


def _press(runs: list[Record], cycles: list[Record]) -> dict[str, object]:
    by_run = grouped_by(cycles, "run")
    recorded = [
        row for row in cycles if row["status"] == "done" and stored_int_field(row, "actual_minutes")
    ]
    planned = total_of(cycles, "minutes")
    wheels = total_of(runs, "mould_count")
    grams = total_of(runs, "total_grams")
    overrun = total_of(recorded, "actual_minutes") - total_of(recorded, "minutes")
    return {
        "cycles": len(cycles),
        "by_status": sorted_counts(cycles, "status"),
        "planned_minutes": planned,
        "actual_minutes_recorded": total_of(recorded, "actual_minutes"),
        "actual_coverage_bp": ratio_bp_or_none(
            len(recorded), count_where(cycles, "status", "done")
        ),
        "overrun_minutes": overrun,
        "overrun_bp": ratio_bp_or_none(overrun, total_of(recorded, "minutes")),
        "skipped_bp": ratio_bp_or_none(count_where(cycles, "status", "skipped"), len(cycles)),
        "peak_pressure_kpa": max(
            (stored_int_field(row, "pressure_kpa") for row in cycles), default=None
        ),
        "pressure_kpa_minutes_planned": sum(
            stored_int_field(row, "pressure_kpa") * stored_int_field(row, "minutes")
            for row in cycles
        ),
        "planned_minutes_per_wheel_x100": per_of(planned, wheels, 100),
        "planned_minutes_per_kg_x100": per_of(planned, grams, 100_000),
        "cycles_per_run": distribution([len(by_run.get(str(run["code"]), [])) for run in runs]),
        "runs_without_cycles": missing_codes(runs, by_run),
        "labour_minutes": None,
    }


def _brine(
    store: Store, period: str, runs: list[Record], immersions: list[Record]
) -> dict[str, object]:
    _, period_end = period_bounds(period)
    live = [row for row in immersions if row["status"] != "void"]
    run_codes = codes_of(runs)
    cohort = [row for row in live if str(row["run"]) in run_codes]
    period_live = in_period(live, "immersed_on", period)
    by_run = grouped_by(live, "run")
    removed = [row for row in cohort if row["status"] == "removed" and row["removed_on"]]
    durations = [
        (
            (date_of(row["removed_on"]) or period_end) - (date_of(row["immersed_on"]) or period_end)
        ).days
        for row in removed
    ]
    late = [
        days * 24 - stored_int_field(row, "planned_hours")
        for row, days in zip(removed, durations, strict=True)
        if days * 24 > stored_int_field(row, "planned_hours")
    ]
    overdue = [
        {
            "code": row["code"],
            "run": row["run"],
            "due_on": immersion_due_on(row),
            "days_overdue": (period_end - (date_of(immersion_due_on(row)) or period_end)).days,
        }
        for row in cohort
        if row["status"] == "immersed" and immersion_due_on(row) <= period_end.isoformat()
    ]
    tests = period_rows(store, "brine_test", "tested_on", period, only_statuses=("recorded",))
    by_brine_tests = grouped_by(tests, "brine")
    drift = {
        brine: stored_int_field(ordered[-1], "concentration_bp")
        - stored_int_field(ordered[0], "concentration_bp")
        for brine, rows in sorted(by_brine_tests.items())
        for ordered in [ordered_by(rows, "tested_on")]
    }
    wheels = total_of(runs, "mould_count")
    return {
        "immersions_in_period": len(period_live),
        "wheels_immersed_in_period": total_of(period_live, "wheel_count"),
        "cohort_immersions": len(cohort),
        "cohort_wheels_immersed": total_of(cohort, "wheel_count"),
        "cohort_coverage_bp": ratio_bp_or_none(total_of(cohort, "wheel_count"), wheels),
        "runs_never_immersed": missing_codes(runs, by_run),
        "over_immersed_runs": sorted(
            str(run["code"])
            for run in runs
            if total_of(by_run.get(str(run["code"]), []), "wheel_count")
            > stored_int_field(run, "mould_count")
        ),
        "planned_hours": distribution([stored_int_field(row, "planned_hours") for row in cohort]),
        "removed_days": distribution(durations),
        "removed_late": len(late),
        "late_excess_hours_proxy": distribution(late),
        "still_immersed": count_where(cohort, "status", "immersed"),
        "overdue_at_period_end": sorted(overdue, key=lambda row: str(row["code"])),
        "by_brine": cells_of(
            grouped_by(period_live, "brine"),
            lambda rows: {
                "immersions": len(rows),
                "wheels": total_of(rows, "wheel_count"),
                "planned_wheel_hours": sum(
                    stored_int_field(row, "wheel_count") * stored_int_field(row, "planned_hours")
                    for row in rows
                ),
            },
        ),
        "tests_in_period": len(tests),
        "tests_in_band_bp": ratio_bp_or_none(
            sum(1 for row in tests if in_brine_band(stored_int_field(row, "concentration_bp"))),
            len(tests),
        ),
        "concentration_bp": distribution(
            [stored_int_field(row, "concentration_bp") for row in tests]
        ),
        "salt_added_grams": total_of(tests, "salt_added_grams"),
        "test_actions": sorted_counts(tests, "action"),
        "concentration_drift_bp_by_brine": drift,
    }


def _wheels(runs: list[Record], wheels: list[Record]) -> dict[str, object]:
    run_codes = codes_of(runs)
    cohort = [row for row in wheels if str(row["run"]) in run_codes]
    targets = {str(run["code"]): stored_int_field(run, "wheel_weight_grams") for run in runs}
    deviations = [
        stored_int_field(row, "weight_grams") - targets[str(row["run"])] for row in cohort
    ]
    by_run = grouped_by(cohort, "run")
    discarded = count_where(cohort, "status", "discarded")
    return {
        "recorded": len(cohort),
        "coverage_bp": ratio_bp_or_none(len(cohort), total_of(runs, "mould_count")),
        "weight_grams": total_of(cohort, "weight_grams"),
        "weight_capture_bp": ratio_bp_or_none(
            total_of(cohort, "weight_grams"), total_of(runs, "total_grams")
        ),
        "by_status": sorted_counts(cohort, "status"),
        "discarded": discarded,
        "discarded_bp": ratio_bp_or_none(discarded, len(cohort)),
        "deviation_from_target_grams": distribution(deviations),
        "mean_abs_deviation_grams": (mean_of(abs(value) for value in deviations)),
        "runs_without_wheels": missing_codes(runs, by_run),
        "over_recorded_runs": sorted(
            str(run["code"])
            for run in runs
            if len(by_run.get(str(run["code"]), [])) > stored_int_field(run, "mould_count")
        ),
        "value_cents": None,
    }


def moulding_yield_report(store: Store, period: str) -> dict[str, object]:
    """Capture, trim, press load, brine coverage and wheel rejects."""
    period_bounds(period)
    dated = period_rows(store, "moulding_run", "moulded_on", period)
    runs = [row for row in dated if row["status"] != "abandoned"]
    batches = records_by_code(store, "vat_batch")
    run_codes = codes_of(runs)
    cycles = [row for row in store.all_records("press_cycle") if str(row["run"]) in run_codes]
    nominal = _nominal(runs)
    trim = total_of(runs, "total_grams") - nominal
    moulding_sections: dict[str, object] = {
        "runs": {
            **cohort_head(dated, runs),
            "moulded_wheels": total_of(runs, "mould_count"),
            "total_grams": total_of(runs, "total_grams"),
            "nominal_grams": nominal,
            "trim_delta_grams": trim,
            "trim_delta_bp": ratio_bp_or_none(trim, nominal),
            "mean_abs_trim_grams_per_wheel": (
                sum(
                    abs(
                        stored_int_field(row, "total_grams")
                        - stored_int_field(row, "mould_count")
                        * stored_int_field(row, "wheel_weight_grams")
                    )
                    for row in runs
                )
                // total_of(runs, "mould_count")
                if runs
                else None
            ),
            "by_mould_type": _run_cells(
                grouped_by(runs, lambda row: str(row["mould_type"] or "(unstated)"))
            ),
            "by_style": _run_cells(
                grouped_by(
                    runs,
                    lambda row: str(batches[str(row["batch"])]["cheese_style"] or "(unstated)"),
                )
            ),
        },
        "capture": _capture(runs, batches),
        "press": _press(runs, cycles),
        "brine": _brine(store, period, runs, store.all_records("brine_immersion")),
        "wheels": _wheels(runs, store.all_records("cheese_wheel")),
    }
    return analytics_report(period, _MOULDING_BASIS, moulding_sections)
