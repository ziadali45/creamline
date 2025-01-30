"""Distribution commands: summary, excursions, run sheet."""

from __future__ import annotations

from creamline.commands_rows import area_commands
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
