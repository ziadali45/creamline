"""Distribution commands: summary, excursions, run sheet."""

from __future__ import annotations

from creamline.commands import (
    PERIOD_ARG,
    Context,
    code_arg,
    read_command,
    summary_command,
    window_command,
)
from creamline.declarations import Value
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


@read_command(
    "distribution",
    "run-sheet",
    "shipments, totals, and return temperature for one delivery run",
    args=(code_arg("run", "delivery run code"),),
)
def sheet(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return run_sheet(ctx.store, str(args["run"]))


@read_command(
    "distribution",
    "route-sheet",
    "stops in sequence order with planned and delivered totals",
    args=(code_arg("run", "delivery run code"),),
)
def route(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return route_sheet(ctx.store, str(args["run"]))


@read_command(
    "distribution",
    "excursion-report",
    "temperature excursions with degree-minutes for a period",
    args=(PERIOD_ARG,),
)
def excursion_period(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return excursion_report(ctx.store, str(args["period"]))


window_command(
    "distribution",
    "precheck-failures",
    "vehicle prechecks with failed items in a recent window",
    "prechecks",
    precheck_report,
    default_days=30,
)


@read_command(
    "distribution",
    "exception-report",
    "delivery exceptions and credits for a period",
    args=(PERIOD_ARG,),
)
def exceptions(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return exception_report(ctx.store, str(args["period"]))


@read_command(
    "distribution",
    "fuel-report",
    "fuel bought, distance, and consumption per vehicle for a period",
    args=(PERIOD_ARG,),
)
def fuel(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return fuel_report(ctx.store, str(args["period"]))
