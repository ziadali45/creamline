"""Distribution commands: summary, excursions, run sheet."""

from __future__ import annotations

from creamline.commands_rows import area_commands
from creamline.domain_cold_chain_analytics import excursion_severity_report, store_stability_report
from creamline.domain_cold_chain_reports import (
    assessment_register,
    calibration_due,
    handover_report,
    logger_health,
    reading_compliance,
    vehicle_check_report,
)
from creamline.domain_distribution import (
    distribution_summary,
    excursions,
    route_sheet,
    run_sheet,
)
from creamline.domain_distribution_fleet import (
    exception_report,
    excursion_report,
    fuel_report,
    precheck_report,
)
from creamline.domain_fleet_analytics import fleet_reliability_report
from creamline.domain_handover_chain import handover_chain_report
from creamline.domain_route_reconciliation import route_reconciliation_report

distribution = area_commands("distribution")


distribution.summary(
    "cold stores, vehicles, runs, excursions, delivered units", distribution_summary, dated=True
)


distribution.window(
    "excursions",
    "cold-store temperature excursions in a recent window",
    "excursions",
    excursions,
    default_days=7,
)


distribution.code(
    "run-sheet",
    "shipments, totals, and return temperature for one delivery run",
    "run",
    run_sheet,
    help="delivery run code",
)


distribution.code(
    "route-sheet",
    "stops in sequence order with planned and delivered totals",
    "run",
    route_sheet,
    help="delivery run code",
)


distribution.period(
    "excursion-report", "temperature excursions with degree-minutes for a period", excursion_report
)


distribution.window(
    "precheck-failures",
    "vehicle prechecks with failed items in a recent window",
    "prechecks",
    precheck_report,
    default_days=30,
)


distribution.period(
    "exception-report", "delivery exceptions and credits for a period", exception_report
)


distribution.period(
    "fuel-report", "fuel bought, distance, and consumption per vehicle for a period", fuel_report
)


distribution.dated("logger-health", "loggers, calibration state, latest readings", logger_health)

distribution.period(
    "reading-compliance", "logger readings by store with warm share", reading_compliance
)

distribution.dated(
    "assessment-register", "excursion assessments and product at risk", assessment_register
)

distribution.period("vehicle-checks", "vehicle temperature checks by vehicle", vehicle_check_report)

distribution.period("handovers", "cold-chain handovers, warmth and disputes", handover_report)

distribution.window(
    "calibration-due",
    "loggers whose calibration falls due in a window",
    "loggers",
    calibration_due,
    default_days=30,
)

distribution.period("excursion-severity", "severity and assessment lag", excursion_severity_report)
distribution.period("store-stability", "stability and logger drift", store_stability_report)
distribution.period("fleet-reliability", "fleet reliability figures", fleet_reliability_report)

distribution.period(
    "handover-chain",
    "custody continuity, seal breaks and uncovered deliveries for a period",
    handover_chain_report,
)
distribution.period(
    "route-reconciliation",
    "stop, shipment, and exception agreement for a period",
    route_reconciliation_report,
)
