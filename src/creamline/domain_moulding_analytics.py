"""Moulding yield analytics: capture, trim, press and brine load.

Runs moulded in the period are the cohort (abandoned apart).
Capture groups runs by vat batch over that batch's recorded
actual cheese grams, so two runs share one denominator; zero
actual is unrecorded, named and excluded. Trim is total grams
against mould_count x target wheel weight. Gaps: no labour or
price field on run, press cycle or immersion, so both are
None and press minutes are machine time; removed_on is a date,
so immersion duration is whole days and late means days x 24
exceeds planned_hours; period immersions may belong to earlier
runs, so their volume and cohort coverage are reported apart.
Wheel current weight is affinage, unread; discarded is reject.
"""

from __future__ import annotations

from collections.abc import Callable

from creamline.declarations import Record
from creamline.domain_moulding import BRINE_MAX_BP, BRINE_MIN_BP, immersion_due_on
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
)
from creamline.units import date_of, period_bounds

_BASIS = {
    "cohort": "moulding runs moulded in period, abandoned excluded and counted apart",
    "capture": "moulded grams per batch over actual_cheese_grams; zero named, excluded",
    "immersion_duration": "whole days; late when days x 24 exceeds planned_hours",
    "labour_and_value": "no labour/price field; both None, press minutes are machine time",
}


def _n(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _total(rows: list[Record], field: str) -> int:
    return sum(_n(row, field) for row in rows)


def _cells(
    groups: dict[str, list[Record]], measures: dict[str, Callable[[list[Record]], object]]
) -> dict[str, dict[str, object]]:
    return {
        key: {name: measure(rows) for name, measure in measures.items()}
        for key, rows in sorted(groups.items())
    }


def _nominal(rows: list[Record]) -> int:
    return sum(_n(row, "mould_count") * _n(row, "wheel_weight_grams") for row in rows)


def _run_cells(groups: dict[str, list[Record]]) -> dict[str, dict[str, object]]:
    return _cells(
        groups,
        {
            "runs": len,
            "wheels": lambda rows: _total(rows, "mould_count"),
            "total_grams": lambda rows: _total(rows, "total_grams"),
            "mean_wheel_grams": lambda rows: (
                _total(rows, "total_grams") // max(1, _total(rows, "mould_count"))
            ),
            "trim_delta_bp": lambda rows: ratio_bp_or_none(
                _total(rows, "total_grams") - _nominal(rows), _nominal(rows)
            ),
        },
    )


def _capture(runs: list[Record], batches: dict[str, Record]) -> dict[str, object]:
    by_batch = grouped_by(runs, "batch")
    known = {
        code: rows for code, rows in by_batch.items() if _n(batches[code], "actual_cheese_grams")
    }
    moulded = sum(_total(rows, "total_grams") for rows in known.values())
    actual = sum(_n(batches[code], "actual_cheese_grams") for code in known)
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
            if _total(rows, "total_grams") > _n(batches[code], "actual_cheese_grams")
        ),
    }


def _press(runs: list[Record], cycles: list[Record]) -> dict[str, object]:
    by_run = grouped_by(cycles, "run")
    recorded = [row for row in cycles if row["status"] == "done" and _n(row, "actual_minutes")]
    planned = _total(cycles, "minutes")
    wheels = _total(runs, "mould_count")
    grams = _total(runs, "total_grams")
    return {
        "cycles": len(cycles),
        "by_status": dict(sorted(count_by(cycles, "status").items())),
        "planned_minutes": planned,
        "actual_minutes_recorded": _total(recorded, "actual_minutes"),
        "actual_coverage_bp": ratio_bp_or_none(
            len(recorded), sum(1 for row in cycles if row["status"] == "done")
        ),
        "overrun_minutes": sum(_n(row, "actual_minutes") - _n(row, "minutes") for row in recorded),
        "overrun_bp": ratio_bp_or_none(
            sum(_n(row, "actual_minutes") - _n(row, "minutes") for row in recorded),
            _total(recorded, "minutes"),
        ),
        "skipped_bp": ratio_bp_or_none(
            sum(1 for row in cycles if row["status"] == "skipped"), len(cycles)
        ),
        "peak_pressure_kpa": max((_n(row, "pressure_kpa") for row in cycles), default=None),
        "pressure_kpa_minutes_planned": sum(
            _n(row, "pressure_kpa") * _n(row, "minutes") for row in cycles
        ),
        "planned_minutes_per_wheel_x100": planned * 100 // wheels if wheels else None,
        "planned_minutes_per_kg_x100": planned * 100_000 // grams if grams else None,
        "cycles_per_run": distribution([len(by_run.get(str(run["code"]), [])) for run in runs]),
        "runs_without_cycles": sorted(
            str(run["code"]) for run in runs if str(run["code"]) not in by_run
        ),
        "labour_minutes": None,
    }


def _brine(
    store: Store, period: str, runs: list[Record], immersions: list[Record]
) -> dict[str, object]:
    _, period_end = period_bounds(period)
    live = [row for row in immersions if row["status"] != "void"]
    run_codes = {str(run["code"]) for run in runs}
    cohort = [row for row in live if str(row["run"]) in run_codes]
    in_period = [row for row in live if str(row["immersed_on"]).startswith(period)]
    by_run = grouped_by(live, "run")
    removed = [row for row in cohort if row["status"] == "removed" and row["removed_on"]]
    durations = [
        (
            (date_of(row["removed_on"]) or period_end) - (date_of(row["immersed_on"]) or period_end)
        ).days
        for row in removed
    ]
    late = [
        days * 24 - _n(row, "planned_hours")
        for row, days in zip(removed, durations, strict=True)
        if days * 24 > _n(row, "planned_hours")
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
        brine: _n(ordered[-1], "concentration_bp") - _n(ordered[0], "concentration_bp")
        for brine, rows in sorted(by_brine_tests.items())
        for ordered in [sorted(rows, key=lambda row: (str(row["tested_on"]), str(row["code"])))]
    }
    wheels = _total(runs, "mould_count")
    return {
        "immersions_in_period": len(in_period),
        "wheels_immersed_in_period": _total(in_period, "wheel_count"),
        "cohort_immersions": len(cohort),
        "cohort_wheels_immersed": _total(cohort, "wheel_count"),
        "cohort_coverage_bp": ratio_bp_or_none(_total(cohort, "wheel_count"), wheels),
        "runs_never_immersed": sorted(
            str(run["code"]) for run in runs if str(run["code"]) not in by_run
        ),
        "over_immersed_runs": sorted(
            str(run["code"])
            for run in runs
            if _total(by_run.get(str(run["code"]), []), "wheel_count") > _n(run, "mould_count")
        ),
        "planned_hours": distribution([_n(row, "planned_hours") for row in cohort]),
        "removed_days": distribution(durations),
        "removed_late": len(late),
        "late_excess_hours_proxy": distribution(late),
        "still_immersed": sum(1 for row in cohort if row["status"] == "immersed"),
        "overdue_at_period_end": sorted(overdue, key=lambda row: str(row["code"])),
        "by_brine": _cells(
            grouped_by(in_period, "brine"),
            {
                "immersions": len,
                "wheels": lambda rows: _total(rows, "wheel_count"),
                "planned_wheel_hours": lambda rows: sum(
                    _n(row, "wheel_count") * _n(row, "planned_hours") for row in rows
                ),
            },
        ),
        "tests_in_period": len(tests),
        "tests_in_band_bp": ratio_bp_or_none(
            sum(1 for row in tests if BRINE_MIN_BP <= _n(row, "concentration_bp") <= BRINE_MAX_BP),
            len(tests),
        ),
        "concentration_bp": distribution([_n(row, "concentration_bp") for row in tests]),
        "salt_added_grams": _total(tests, "salt_added_grams"),
        "test_actions": dict(sorted(count_by(tests, "action").items())),
        "concentration_drift_bp_by_brine": drift,
    }


def _wheels(runs: list[Record], wheels: list[Record]) -> dict[str, object]:
    run_codes = {str(run["code"]) for run in runs}
    cohort = [row for row in wheels if str(row["run"]) in run_codes]
    targets = {str(run["code"]): _n(run, "wheel_weight_grams") for run in runs}
    deviations = [_n(row, "weight_grams") - targets[str(row["run"])] for row in cohort]
    by_run = grouped_by(cohort, "run")
    discarded = sum(1 for row in cohort if row["status"] == "discarded")
    return {
        "recorded": len(cohort),
        "coverage_bp": ratio_bp_or_none(len(cohort), _total(runs, "mould_count")),
        "weight_grams": _total(cohort, "weight_grams"),
        "weight_capture_bp": ratio_bp_or_none(
            _total(cohort, "weight_grams"), _total(runs, "total_grams")
        ),
        "by_status": dict(sorted(count_by(cohort, "status").items())),
        "discarded": discarded,
        "discarded_bp": ratio_bp_or_none(discarded, len(cohort)),
        "deviation_from_target_grams": distribution(deviations),
        "mean_abs_deviation_grams": (
            sum(abs(value) for value in deviations) // len(deviations) if deviations else None
        ),
        "runs_without_wheels": sorted(
            str(run["code"]) for run in runs if str(run["code"]) not in by_run
        ),
        "over_recorded_runs": sorted(
            str(run["code"])
            for run in runs
            if len(by_run.get(str(run["code"]), [])) > _n(run, "mould_count")
        ),
        "value_cents": None,
    }


def moulding_yield_report(store: Store, period: str) -> dict[str, object]:
    """Capture, trim, press load, brine coverage and wheel rejects."""
    period_bounds(period)
    dated = period_rows(store, "moulding_run", "moulded_on", period)
    runs = [row for row in dated if row["status"] != "abandoned"]
    batches = records_by_code(store, "vat_batch")
    run_codes = {str(run["code"]) for run in runs}
    cycles = [row for row in store.all_records("press_cycle") if str(row["run"]) in run_codes]
    nominal = _nominal(runs)
    trim = _total(runs, "total_grams") - nominal
    return period_report(
        period,
        basis=_BASIS,
        runs={
            "count": len(runs),
            "abandoned": len(dated) - len(runs),
            "by_status": dict(sorted(count_by(runs, "status").items())),
            "moulded_wheels": _total(runs, "mould_count"),
            "total_grams": _total(runs, "total_grams"),
            "nominal_grams": nominal,
            "trim_delta_grams": trim,
            "trim_delta_bp": ratio_bp_or_none(trim, nominal),
            "mean_abs_trim_grams_per_wheel": (
                sum(
                    abs(
                        _n(row, "total_grams")
                        - _n(row, "mould_count") * _n(row, "wheel_weight_grams")
                    )
                    for row in runs
                )
                // _total(runs, "mould_count")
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
        capture=_capture(runs, batches),
        press=_press(runs, cycles),
        brine=_brine(store, period, runs, store.all_records("brine_immersion")),
        wheels=_wheels(runs, store.all_records("cheese_wheel")),
    )
