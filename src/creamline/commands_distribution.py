"""Distribution commands: summary, excursions, run sheet."""

from __future__ import annotations

from creamline.commands import (
    Arg,
    Context,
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
    args=(Arg("run", positional=True, required=True, help="delivery run code"),),
)
def sheet(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return run_sheet(ctx.store, str(args["run"]))


@read_command(
    "distribution",
    "route-sheet",
    "stops in sequence order with planned and delivered totals",
    args=(Arg("run", positional=True, required=True, help="delivery run code"),),
)
def route(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return route_sheet(ctx.store, str(args["run"]))
