"""Distribution commands: summary, excursions, run sheet."""

from __future__ import annotations

from creamline.commands_rows import (
    code_command,
    period_command,
    summary_command,
    window_command,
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

summary_command(
    "distribution",
    "cold stores, vehicles, runs, excursions, delivered units",
    distribution_summary,
    dated=True,
)


window_command(
    "distribution",
    "excursions",
    "cold-store temperature excursions in a recent window",
    "excursions",
    excursions,
    default_days=7,
)


code_command(
    "distribution",
    "run-sheet",
    "shipments, totals, and return temperature for one delivery run",
    "run",
    run_sheet,
    help="delivery run code",
)


code_command(
    "distribution",
    "route-sheet",
    "stops in sequence order with planned and delivered totals",
    "run",
    route_sheet,
    help="delivery run code",
)


period_command(
    "distribution",
    "excursion-report",
    "temperature excursions with degree-minutes for a period",
    excursion_report,
)


window_command(
    "distribution",
    "precheck-failures",
    "vehicle prechecks with failed items in a recent window",
    "prechecks",
    precheck_report,
    default_days=30,
)


period_command(
    "distribution",
    "exception-report",
    "delivery exceptions and credits for a period",
    exception_report,
)


period_command(
    "distribution",
    "fuel-report",
    "fuel bought, distance, and consumption per vehicle for a period",
    fuel_report,
)
