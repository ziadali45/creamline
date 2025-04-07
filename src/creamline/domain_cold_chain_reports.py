"""Cold-chain depth reports: logger health, excursions, handovers.

Read side of domain_cold_chain. Loggers, excursions, vehicles, and
shipments are scanned once and joined in memory; corrected
temperatures are the recorded evidence, never recomputed here.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_cold_chain import HANDOVER_LIMIT_MDEG
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
    sorted_by,
)
from creamline.units import date_of, ratio_bp


def logger_health(store: Store, today: date) -> dict[str, object]:
    """Loggers with calibration state and latest corrected reading."""
    readings = [row for row in store.all_records("logger_reading") if row["status"] != "void"]
    warm_readings = sum(
        1 for row in readings if int(row["corrected_mdeg"] or 0) > HANDOVER_LIMIT_MDEG
    )
    latest = {
        key: {
            "stamp": f"{row['recorded_on']} {row['recorded_at']}",
            **pick(row, "code", "corrected_mdeg", "recorded_on"),
        }
        for key, row in latest_by(readings, "logger", "recorded_on", "recorded_at").items()
    }
    rows: list[dict[str, object]] = []
    for row in store.all_records("temperature_logger"):
        due = date_of(row["calibration_due_on"]) or today
        rows.append(
            {
                **pick(
                    row,
                    "code",
                    "serial",
                    "cold_store",
                    "calibrated_on",
                    "calibration_due_on",
                    "offset_mdeg",
                    "status",
                ),
                "days_to_calibration_due": (due - today).days,
                "calibration_overdue": row["status"] != "retired" and due < today,
                "latest_reading": latest.get(str(row["code"])),
            }
        )
    live = [row for row in rows if row["status"] != "retired"]
    return as_of_report(
        today,
        loggers=sorted_by(rows, "serial"),
        live_loggers=len(live),
        calibration_overdue=[row["code"] for row in live if row["calibration_overdue"]],
        due_within_30_days=[
            row["code"] for row in live if 0 <= int(str(row["days_to_calibration_due"])) <= 30
        ],
        silent_loggers=[row["code"] for row in live if row["latest_reading"] is None],
        warm_readings=warm_readings,
    )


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
            "warm": sum(
                1 for row in group if int(row["corrected_mdeg"] or 0) > HANDOVER_LIMIT_MDEG
            ),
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
        if int(row["corrected_mdeg"] or 0) > HANDOVER_LIMIT_MDEG
    ]
    total_warm = sum(cell["warm"] for cell in stores.values())
    return period_report(
        period,
        readings=len(readings),
        warm_readings=total_warm,
        compliance_bp=ratio_bp(len(readings) - total_warm, len(readings)) if readings else 0,
        by_store={
            name: {
                **cell,
                "compliance_bp": ratio_bp(cell["readings"] - cell["warm"], cell["readings"]),
            }
            for name, cell in sorted(stores.items())
        },
        warm=warm,
    )


def assessment_register(store: Store, today: date) -> dict[str, object]:
    """Excursion assessments with disposition and product at risk."""
    excursions = records_by_code(store, "temperature_excursion")
    rows: list[dict[str, object]] = [
        {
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
            "cold_store": excursions[str(row["excursion"])]["cold_store"]
            if str(row["excursion"]) in excursions
            else "",
            "peak_mdeg": excursions[str(row["excursion"])]["peak_mdeg"]
            if str(row["excursion"]) in excursions
            else 0,
        }
        for row in store.all_records("excursion_assessment")
    ]
    assessed_excursions = {str(row["excursion"]) for row in rows}
    open_excursions = [
        code
        for code, row in excursions.items()
        if row["status"] == "open" and code not in assessed_excursions
    ]
    return as_of_report(
        today,
        assessments=sorted_by(rows, "assessed_on"),
        by_disposition=count_by(rows, "product_disposition"),
        by_status=count_by(rows, "status"),
        product_at_risk_grams=sum(int(str(row["product_at_risk_grams"])) for row in rows),
        destroy_grams=sum(
            int(str(row["product_at_risk_grams"]))
            for row in rows
            if row["product_disposition"] == "destroy"
        ),
        open_excursions_without_assessment=sorted(open_excursions),
        awaiting_approval=sum(1 for row in rows if row["status"] == "draft"),
    )


def vehicle_check_report(store: Store, period: str) -> dict[str, object]:
    """Vehicle temperature checks in a period by vehicle."""
    vehicles = records_by_code(store, "vehicle")
    checks = period_rows(
        store, "vehicle_temperature_check", "checked_on", period, exclude_statuses=("void",)
    )
    by_vehicle = {
        vehicle: {
            "checks": len(group),
            "within_band": sum(1 for row in group if row["within_band"]),
        }
        for vehicle, group in grouped_by(checks, "vehicle").items()
    }
    within = sum(cell["within_band"] for cell in by_vehicle.values())
    latest_by_vehicle = {
        str(row["vehicle"]): "within" if row["within_band"] else "outside"
        for row in sorted(checks, key=lambda r: f"{r['checked_on']} {r['checked_at']}")
    }
    return period_report(
        period,
        checks=len(checks),
        within_band=within,
        within_band_bp=ratio_bp(within, len(checks)) if checks else 0,
        by_vehicle={
            code: {
                **cell,
                "registration": vehicles[code]["registration"] if code in vehicles else "",
                "within_band_bp": ratio_bp(cell["within_band"], cell["checks"]),
                "latest": latest_by_vehicle.get(code, ""),
            }
            for code, cell in sorted(by_vehicle.items())
        },
        vehicles_latest_outside=sorted(
            code for code, verdict in latest_by_vehicle.items() if verdict == "outside"
        ),
    )


def handover_report(store: Store, period: str) -> dict[str, object]:
    """Cold-chain handovers in a period: warmth, disputes, parties."""
    handovers = period_rows(store, "cold_chain_handover", "handed_over_on", period)
    warm = [row for row in handovers if int(row["temperature_mdeg"] or 0) > HANDOVER_LIMIT_MDEG]
    party_groups = [
        grouped_by(handovers, party_field) for party_field in ("from_party", "to_party")
    ]
    by_party = {
        party: {
            "handovers": sum(len(groups.get(party, [])) for groups in party_groups),
            "warm": sum(
                1
                for groups in party_groups
                for row in groups.get(party, [])
                if int(row["temperature_mdeg"] or 0) > HANDOVER_LIMIT_MDEG
            ),
        }
        for party in {party for groups in party_groups for party in groups}
    }
    return period_report(
        period,
        handovers=len(handovers),
        by_status=count_by(handovers, "status"),
        warm_handovers=len(warm),
        warmest_mdeg=max((int(row["temperature_mdeg"] or 0) for row in handovers), default=0),
        disputed=sum(1 for row in handovers if row["status"] == "disputed"),
        unsealed=sum(1 for row in handovers if not str(row["seal_number"] or "").strip()),
        by_party={name: by_party[name] for name in sorted(by_party)},
        warm_shipments=sorted(str(row["shipment"]) for row in warm),
    )


def calibration_due(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Live loggers whose calibration falls due inside the window."""
    horizon = today + timedelta(days=within_days)
    rows: list[dict[str, object]] = [
        {
            **pick(row, "code", "serial", "cold_store", "calibration_due_on", "status"),
            "days_to_due": ((date_of(row["calibration_due_on"]) or today) - today).days,
        }
        for row in store.all_records("temperature_logger")
        if row["status"] != "retired" and (date_of(row["calibration_due_on"]) or horizon) <= horizon
    ]
    return sorted_by(rows, "calibration_due_on")
