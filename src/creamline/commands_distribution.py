"""Distribution commands: summary, excursions, run sheet."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    Arg,
    Context,
    read_command,
    summary_command,
    within_days_arg,
    within_days_value,
)
from creamline.declarations import Value
from creamline.domain_distribution import distribution_summary, excursions, run_sheet

summary_command(
    "distribution",
    "cold stores, vehicles, runs, excursions, delivered units",
    distribution_summary,
    dated=True,
)


@read_command(
    "distribution",
    "excursions",
    "cold-store temperature excursions in a recent window",
    args=(within_days_arg(7),),
)
def excursion_report(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    days = within_days_value(args, 7)
    rows = excursions(ctx.store, date.today(), days)
    return {"within_days": days, "excursions": rows, "count": len(rows)}


@read_command(
    "distribution",
    "run-sheet",
    "shipments, totals, and return temperature for one delivery run",
    args=(Arg("run", positional=True, required=True, help="delivery run code"),),
)
def sheet(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return run_sheet(ctx.store, str(args["run"]))
