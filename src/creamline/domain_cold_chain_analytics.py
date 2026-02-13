"""Cold-chain analytics: excursion severity and store stability.

Severity is a peak-based approximation: excursions record only a
peak, not a time series, so degree-minutes assume peak excess over
the established 8.000 C threshold held for the whole duration
(end-date minus start-date in days x1440 plus HH:MM difference, so
cross-midnight is exact). Open-ended excursions are named and
excluded from severity figures. Assessment lag is earliest
non-rejected assessed_on minus started_on. Stability joins manual
logs (no clock, ordered at midnight) with corrected logger readings
via their logger's store, ordered date/clock/code; in-band is store
target +/-2000 mdeg, warm is above threshold, longest warm run is
consecutive readings in that order. Drift is corrected logger minus
mean manual log same store/date; unmatched readings (including any
unknown logger) are named, never paired across days. Integer only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from creamline.declarations import Record
from creamline.domain_distribution import EXCURSION_LIMIT_MDEG
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    distribution,
    grouped_by,
    ordered_by,
    period_rows,
    pick,
    ratio_bp_or_none,
    sorted_codes,
    total_of,
)
from creamline.units import date_of, int_value, minutes_of_day

THRESHOLD_MDEG = EXCURSION_LIMIT_MDEG
TARGET_BAND_MDEG = 2000
DRIFT_TOLERANCE_MDEG = 500
# Bands by whole degree-minutes, lower bound inclusive.
SEVERITY_BANDS = (("minor", 0), ("moderate", 60), ("major", 240), ("severe", 720))
_Read = tuple[str, str, str, int]  # day, clock, code, temperature_mdeg


_SEVERITY_BASIS = "peak excess held for whole duration; no time series recorded or claimed"


_STABILITY_BASIS = "logs at midnight + corrected logger readings; drift vs mean log same store/date"


def excursion_duration_minutes(record: Mapping[str, object]) -> int | None:
    """Start-to-end minutes across dates, or None when open-ended."""
    started, ended = date_of(record.get("started_on")), date_of(record.get("ended_on"))
    if started is None or ended is None or not record.get("ended_at"):
        return None
    clock = minutes_of_day(record.get("ended_at"), "ended_at")
    clock -= minutes_of_day(record.get("started_at"), "started_at")
    return (ended - started).days * 1440 + clock


def peak_excess_mdeg(record: Mapping[str, object]) -> int:
    return max(0, int_value(record.get("peak_mdeg")) - THRESHOLD_MDEG)


def degree_minutes_mdeg(record: Mapping[str, object]) -> int | None:
    minutes = excursion_duration_minutes(record)
    return peak_excess_mdeg(record) * minutes if minutes is not None else None


def degree_minutes(record: Mapping[str, object]) -> int | None:
    milli = degree_minutes_mdeg(record)
    return milli // 1000 if milli is not None else None


def severity_band(whole_degree_minutes: int) -> str:
    return [name for name, lower in SEVERITY_BANDS if whole_degree_minutes >= lower][-1]


def is_warm(temperature_mdeg: object) -> bool:
    return temperature_mdeg is not None and int_value(temperature_mdeg) > THRESHOLD_MDEG


def warm_count(rows: Iterable[Mapping[str, object]], field: str) -> int:
    return sum(1 for row in rows if is_warm(row.get(field)))


def longest_warm_run(temperatures_mdeg: Iterable[int]) -> int:
    longest = current = 0
    for temperature in temperatures_mdeg:
        current = current + 1 if is_warm(temperature) else 0
        longest = max(longest, current)
    return longest


def _band_counts(closed: list[dict[str, object]]) -> dict[str, int]:
    return {
        name: sum(1 for r in closed if r["severity_band"] == name) for name, _ in SEVERITY_BANDS
    }


def _ranked(
    rows: list[dict[str, object]], field: str, key: str = "code"
) -> list[dict[str, object]]:
    return sorted(rows, key=lambda row: (-int_value(row[field]), str(row[key])))


def _severity_row(row: Record, assessment: Record | None) -> dict[str, object]:
    whole, units = degree_minutes(row), int_value(row["units_affected"])
    started = date_of(row["started_on"])
    assessed = date_of(assessment["assessed_on"]) if assessment else None
    return {
        **pick(row, "code", "cold_store", "started_on", "started_at", "ended_on", "ended_at"),
        **pick(row, "peak_mdeg", "units_affected", "disposition", "status"),
        "duration_minutes": excursion_duration_minutes(row),
        "peak_excess_mdeg": peak_excess_mdeg(row),
        "degree_minutes": whole,
        "exposure_units": whole * units if whole is not None else None,
        "severity_band": severity_band(whole) if whole is not None else None,
        "assessment_code": assessment["code"] if assessment else None,
        "assessed_on": assessment["assessed_on"] if assessment else None,
        "assessment_lag_days": (assessed - started).days if assessed and started else None,
    }


def _store_severity(code: str, group: list[dict[str, object]]) -> dict[str, object]:
    closed = [row for row in group if row["degree_minutes"] is not None]
    total_degree = total_of(closed, "degree_minutes")
    return {
        "cold_store": code, "excursions": len(group), "closed_excursions": len(closed),
        "open_ended_excursions": len(group) - len(closed),
        "total_duration_minutes": total_of(closed, "duration_minutes"),
        "total_degree_minutes": total_degree,
        "total_exposure_units": total_of(closed, "exposure_units"),
        "units_affected": total_of(group, "units_affected")}  # fmt: skip


def excursion_severity_report(store: Store, period: str) -> dict[str, object]:
    """Excursions starting in a period, ranked by weighted exposure."""
    excursions = period_rows(
        store, "temperature_excursion", "started_on", period, exclude_statuses=("void",)
    )
    live = [r for r in store.all_records("excursion_assessment") if r["status"] != "rejected"]
    first = {
        code: min(group, key=lambda r: (str(r["assessed_on"]), str(r["code"])))
        for code, group in grouped_by(live, "excursion").items()
    }
    severity: list[dict[str, object]] = [
        _severity_row(r, first.get(str(r["code"]))) for r in excursions
    ]
    closed = [row for row in severity if row["degree_minutes"] is not None]
    by_store_groups: dict[str, list[dict[str, object]]] = {}
    for row in severity:
        by_store_groups.setdefault(str(row["cold_store"]), []).append(row)
    assessed = sum(1 for row in severity if row["assessment_code"] is not None)
    open_codes = sorted_codes(severity, lambda r: r["duration_minutes"] is None)
    unassessed = sorted_codes(severity, lambda r: r["assessment_code"] is None)
    lags = [int_value(v) for r in severity if (v := r["assessment_lag_days"]) is not None]
    severity_sections: dict[str, object] = {
        "threshold_mdeg": THRESHOLD_MDEG,
        "severity_band_lower_bounds": dict(SEVERITY_BANDS),
        "excursions": ordered_by(severity, "started_on"),
        "excursion_count": len(severity),
        "closed_excursions": len(closed),
        "open_ended_excursions": open_codes,
        "total_degree_minutes": total_of(closed, "degree_minutes"),
        "total_exposure_units": total_of(closed, "exposure_units"),
        "bands": _band_counts(closed),
        "by_store": _ranked(
            [_store_severity(c, g) for c, g in by_store_groups.items()],
            "total_exposure_units",
            "cold_store",
        ),
        "worst_excursions": _ranked(closed, "exposure_units")[:5],
        "assessment_coverage": {
            "assessed_excursions": assessed,
            "total_excursions": len(severity),
            "coverage_bp": ratio_bp_or_none(assessed, len(severity)),
            "unassessed_excursions": unassessed,
            "lag_days": distribution(lags),
        },
    }
    return analytics_report(period, _SEVERITY_BASIS, severity_sections)


def _stability_row(row: Record, readings: list[_Read], src: dict[str, int]) -> dict[str, object]:
    ordered = sorted(readings)
    temperatures = [item[3] for item in ordered]
    target, stats = int_value(row["target_mdeg"]), distribution(temperatures)
    in_band = sum(1 for temp in temperatures if abs(temp - target) <= TARGET_BAND_MDEG)
    warm = sum(1 for temp in temperatures if is_warm(temp))
    return {
        **pick(row, "code", "name", "status", "target_mdeg"),
        "readings": len(ordered),
        "temperature_log_readings": src.get("temperature_log", 0),
        "logger_readings": src.get("logger_reading", 0),
        **{f"{key}_mdeg": stats[key] for key in ("mean", "median", "min", "max")},
        "spread_mdeg": int_value(stats["max"]) - int_value(stats["min"]) if temperatures else None,
        "in_band_readings": in_band,
        "in_band_bp": ratio_bp_or_none(in_band, len(ordered)),
        "warm_readings": warm,
        "longest_warm_run": longest_warm_run(temperatures),
    }


_Drift = tuple[list[dict[str, object]], int, set[tuple[str, str]]]


def _drift(
    rows_in: list[Record], loggers: dict[str, Record], means: dict[tuple[str, str], int]
) -> _Drift:
    differences: dict[str, list[int]] = {}
    matched_days: set[tuple[str, str]] = set()
    unmatched = 0
    for row in rows_in:
        logger = loggers.get(str(row["logger"]))
        key = (str(logger["cold_store"]), str(row["recorded_on"])) if logger else None
        reference = means.get(key) if key else None
        matched_days.add(key) if key else None
        if reference is None:
            unmatched += 1
        else:
            differences.setdefault(str(row["logger"]), []).append(
                int_value(row["corrected_mdeg"]) - reference
            )
    drift_rows: list[dict[str, object]] = [
        {
            "logger": code,
            "cold_store": loggers[code]["cold_store"] if code in loggers else None,
            "matched_readings": len(values),
            "mean_difference_mdeg": sum(values) // len(values),
            "drift_flagged": abs(sum(values) // len(values)) > DRIFT_TOLERANCE_MDEG,
        }
        for code, values in sorted(differences.items())
    ]
    return drift_rows, unmatched, matched_days


def store_stability_report(store: Store, period: str) -> dict[str, object]:
    """Per-store temperature stability and logger drift for a period."""
    loggers = {str(r["code"]): r for r in store.all_records("temperature_logger")}
    logs = period_rows(store, "temperature_log", "logged_on", period, only_statuses=("recorded",))
    logger_readings = period_rows(
        store, "logger_reading", "recorded_on", period, exclude_statuses=("void",)
    )
    by_store: dict[str, list[_Read]] = {}
    sources: dict[str, dict[str, int]] = {}

    def add(code: str, source: str, day: object, clock: object, row: Record, field: str) -> None:
        by_store.setdefault(code, []).append(
            (str(day), str(clock), str(row["code"]), int_value(row[field]))
        )
        cell = sources.setdefault(code, {})
        cell[source] = cell.get(source, 0) + 1

    for row in logs:
        add(
            str(row["cold_store"]),
            "temperature_log",
            row["logged_on"],
            "00:00",
            row,
            "temperature_mdeg",
        )
    for row in logger_readings:
        logger = loggers.get(str(row["logger"]))
        if logger is not None:
            add(
                str(logger["cold_store"]),
                "logger_reading",
                row["recorded_on"],
                row["recorded_at"],
                row,
                "corrected_mdeg",
            )
    store_rows = [
        _stability_row(row, by_store.get(str(row["code"]), []), sources.get(str(row["code"]), {}))
        for row in sorted(store.all_records("cold_store"), key=lambda row: str(row["code"]))
    ]
    log_groups = grouped_by(logs, lambda row: f"{row['cold_store']}|{row['logged_on']}")
    log_means = {
        (key.split("|")[0], key.split("|")[1]): total_of(group, "temperature_mdeg") // len(group)
        for key, group in log_groups.items()
    }
    drift, unmatched_logger, matched_days = _drift(logger_readings, loggers, log_means)
    stability_sections: dict[str, object] = {
        "threshold_mdeg": THRESHOLD_MDEG,
        "target_band_mdeg": TARGET_BAND_MDEG,
        "drift_tolerance_mdeg": DRIFT_TOLERANCE_MDEG,
        "stores": store_rows,
        "zero_reading_stores": [str(row["code"]) for row in store_rows if row["readings"] == 0],
        "warm_readings": total_of(store_rows, "warm_readings"),
        "logger_drift": drift,
        "drift_flagged_loggers": [str(row["logger"]) for row in drift if row["drift_flagged"]],
        "unmatched_logger_readings": unmatched_logger,
        "unmatched_temperature_logs": sum(
            1 for row in logs if (str(row["cold_store"]), str(row["logged_on"])) not in matched_days
        ),
    }
    return analytics_report(period, _STABILITY_BASIS, stability_sections)
