"""Dairy commands: summary and churn yield."""

from __future__ import annotations

from creamline.commands import Arg, Context, read_command
from creamline.declarations import Value
from creamline.domain_dairy import churn_yield, dairy_summary


@read_command(
    "dairy",
    "summary",
    "cream status, butter totals, yoghurt status, whey by disposition",
)
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return dairy_summary(ctx.store)


@read_command(
    "dairy",
    "churn-yield",
    "butter recovery against the fat ceiling for one churn",
    args=(Arg("churn", positional=True, required=True, help="butter churn code"),),
)
def yield_report(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return churn_yield(ctx.store, str(args["churn"]))
