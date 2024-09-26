"""Dairy commands: summary and churn yield."""

from __future__ import annotations

from creamline.commands import Arg, Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_dairy import churn_yield, dairy_summary, whey_value

summary_command(
    "dairy", "cream status, butter totals, yoghurt status, whey by disposition", dairy_summary
)


@read_command(
    "dairy",
    "churn-yield",
    "butter recovery against the fat ceiling for one churn",
    args=(Arg("churn", positional=True, required=True, help="butter churn code"),),
)
def yield_report(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return churn_yield(ctx.store, str(args["churn"]))


@read_command(
    "dairy",
    "whey-value",
    "used animal-feed whey priced under its contract for a period",
    args=(Arg("period", positional=True, required=True, help="period as YYYY-MM"),),
)
def whey(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return whey_value(ctx.store, str(args["period"]))
