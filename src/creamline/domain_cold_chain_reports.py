"""Cold-chain depth reports: logger health, excursions, handovers.

Read side of domain_cold_chain. Loggers, excursions, vehicles, and
shipments are scanned once and joined in memory; corrected
temperatures are the recorded evidence, never recomputed here.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_cold_chain_analytics import is_warm, warm_count
from creamline.domain_fleet_analytics import handover_party_counts, vehicle_check_cells
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    due_within,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
    sorted_by,
)
from creamline.units import date_of, ratio_bp


def _logger_row(row: Record, reading: dict[str, object] | None, on: date) -> dict[str, object]:
    due = date_of(row["calibration_due_on"]) or on
    return {
        **pick(row, "code", "serial", "cold_store", "calibrated_on"),
        **pick(row, "calibration_due_on", "offset_mdeg", "status"),
        "days_to_calibration_due": (due - on).days,
        "calibration_overdue": row["status"] != "retired" and due < on,
        "latest_reading": reading,
    }


def logger_health(store: Store, today: date) -> dict[str, object]:
    """Loggers with calibration state and latest corrected reading."""
    readings = [row for row in store.all_records("logger_reading") if row["status"] != "void"]
    warm_readings = warm_count(readings, "corrected_mdeg")
    latest: dict[str, dict[str, object]] = {
        key: {
            "stamp": f"{row['recorded_on']} {row['recorded_at']}",
            **pick(row, "code", "corrected_mdeg", "recorded_on"),
        }
        for key, row in latest_by(readings, "logger", "recorded_on", "recorded_at").items()
    }
    loggers = store.all_records("temperature_logger")
    rows = [_logger_row(row, latest.get(str(row["code"])), today) for row in loggers]
    live = [row for row in rows if row["status"] != "retired"]
    logger_health_figures: dict[str, object] = {
        "loggers": sorted_by(rows, "serial"),
        "live_loggers": len(live),
        "calibration_overdue": [row["code"] for row in live if row["calibration_overdue"]],
        "due_within_30_days": [
            row["code"] for row in live if 0 <= int(str(row["days_to_calibration_due"])) <= 30
        ],
        "silent_loggers": [row["code"] for row in live if row["latest_reading"] is None],
        "warm_readings": warm_readings,
    }
    return as_of_report(today, **logger_health_figures)


def reading_compliance(store: Store, period: str) -> dict[str, object]:
    """Logger readings in a period by store, with warm share."""
    loggers = records_by_code(store, "temperature_logger")
    readings = period_rows(
        store, "logger_reading", "recorded_on", period, exclude_statuses=("void",)
    )

    def store_of(row: Record) -> str:
        logger = loggers.get(str(row["logger"]))
        return str(logger["cold_store"]) if logger else "unknown"

    stores = {
        store_code: {
            "readings": len(group),
            "warm": warm_count(group, "corrected_mdeg"),
            "peak_corrected_mdeg": max(-30000, *(int(row["corrected_mdeg"] or 0) for row in group)),
        }
        for store_code, group in grouped_by(readings, store_of).items()
    }
    warm: list[dict[str, object]] = [
        {
            **pick(row, "code", "logger", "recorded_on", "recorded_at", "corrected_mdeg"),
            "cold_store": store_of(row),
        }
        for row in readings
        if is_warm(row["corrected_mdeg"])
    ]
    total_warm = warm_count(readings, "corrected_mdeg")
    reading_compliance_figures: dict[str, object] = {
        "readings": len(readings),
        "warm_readings": total_warm,
        "compliance_bp": ratio_bp(len(readings) - total_warm, len(readings)) if readings else 0,
        "by_store": {
            name: {
                **cell,
                "compliance_bp": ratio_bp(cell["readings"] - cell["warm"], cell["readings"]),
            }
            for name, cell in sorted(stores.items())
        },
        "warm": warm,
    }
    return period_report(period, **reading_compliance_figures)


def _assessment_row(row: Record, excursions: dict[str, Record]) -> dict[str, object]:
    excursion = excursions.get(str(row["excursion"]))
    return {
        **pick(
            row,
            "code",
            "excursion",
            "assessed_on",
            "mean_kinetic_mdeg",
            "minutes_above_limit",
            "product_at_risk_grams",
            "product_disposition",
            "status",
        ),
        "cold_store": excursion["cold_store"] if excursion else "",
        "peak_mdeg": excursion["peak_mdeg"] if excursion else 0,
    }


def assessment_register(store: Store, today: date) -> dict[str, object]:
    """Excursion assessments with disposition and product at risk."""
    excursions = records_by_code(store, "temperature_excursion")
    assessments = store.all_records("excursion_assessment")
    rows = [_assessment_row(row, excursions) for row in assessments]
    assessed_excursions = {str(row["excursion"]) for row in rows}
    open_excursions = [
        code
        for code, row in excursions.items()
        if row["status"] == "open" and code not in assessed_excursions
    ]
    assessment_register_figures: dict[str, object] = {
        "assessments": sorted_by(rows, "assessed_on"),
        "by_disposition": count_by(rows, "product_disposition"),
        "by_status": count_by(rows, "status"),
        "product_at_risk_grams": sum(int(str(row["product_at_risk_grams"])) for row in rows),
        "destroy_grams": sum(
            int(str(row["product_at_risk_grams"]))
            for row in rows
            if row["product_disposition"] == "destroy"
        ),
        "open_excursions_without_assessment": sorted(open_excursions),
        "awaiting_approval": count_where(rows, "status", "draft"),
    }
    return as_of_report(today, **assessment_register_figures)


def vehicle_check_report(store: Store, period: str) -> dict[str, object]:
    """Vehicle temperature checks in a period by vehicle."""
    vehicles = records_by_code(store, "vehicle")
    checks = period_rows(
        store, "vehicle_temperature_check", "checked_on", period, exclude_statuses=("void",)
    )
    cold_cells = vehicle_check_cells(checks)
    within = sum(int(str(cell["within_band"])) for cell in cold_cells.values())
    latest_by_vehicle = {
        vehicle: "within" if row["within_band"] else "outside"
        for vehicle, row in latest_by(checks, "vehicle", "checked_on", "checked_at").items()
    }
    vehicle_check_report_figures: dict[str, object] = {
        "checks": len(checks),
        "within_band": within,
        "within_band_bp": ratio_bp(within, len(checks)) if checks else 0,
        "by_vehicle": {
            code: {
                "checks": cell["checks"],
                "within_band": cell["within_band"],
                "registration": vehicles[code]["registration"] if code in vehicles else "",
                "within_band_bp": ratio_bp(int(str(cell["within_band"])), int(str(cell["checks"]))),
                "latest": latest_by_vehicle.get(code, ""),
            }
            for code, cell in sorted(cold_cells.items())
        },
        "vehicles_latest_outside": sorted(
            code for code, verdict in latest_by_vehicle.items() if verdict == "outside"
        ),
    }
    return period_report(period, **vehicle_check_report_figures)


def handover_report(store: Store, period: str) -> dict[str, object]:
    """Cold-chain handovers in a period: warmth, disputes, parties."""
    handovers = period_rows(store, "cold_chain_handover", "handed_over_on", period)
    warm = [row for row in handovers if is_warm(row["temperature_mdeg"])]
    handover_report_figures: dict[str, object] = {
        "handovers": len(handovers),
        "by_status": count_by(handovers, "status"),
        "warm_handovers": len(warm),
        "warmest_mdeg": max((int(row["temperature_mdeg"] or 0) for row in handovers), default=0),
        "disputed": count_where(handovers, "status", "disputed"),
        "unsealed": sum(1 for row in handovers if not str(row["seal_number"] or "").strip()),
        "by_party": handover_party_counts(handovers),
        "warm_shipments": sorted(str(row["shipment"]) for row in warm),
    }
    return period_report(period, **handover_report_figures)


def _calibration_row(row: Record, today: date) -> dict[str, object]:
    return {
        **pick(row, "code", "serial", "cold_store", "calibration_due_on", "status"),
        "days_to_due": ((date_of(row["calibration_due_on"]) or today) - today).days,
    }


def calibration_due(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Live loggers whose calibration falls due inside the window."""
    live = [row for row in store.all_records("temperature_logger") if row["status"] != "retired"]
    loggers = due_within(live, "calibration_due_on", today, within_days, include_overdue=True)
    rows = [_calibration_row(row, today) for row in loggers]
    return sorted_by(rows, "calibration_due_on")
