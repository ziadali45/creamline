"""Aging commands: summary, due tasks, wheel information."""

from __future__ import annotations

from datetime import date

from creamline.commands import ON_ARG, Arg, Context, date_value, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_aging import (
    aging_inventory,
    aging_summary,
    wheel_history,
    wheel_info,
)

summary_command("aging", "room utilisation, wheels, tasks due today", aging_summary, dated=True)


@read_command(
    "aging",
    "due-tasks",
    "pending affinage tasks due on or before a date",
    args=(ON_ARG,),
)
def due_tasks(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    report = aging_summary(ctx.store, on)
    return {
        "on": on.isoformat(),
        "tasks_due": report["tasks_due"],
        "count": report["tasks_due_count"],
    }


@read_command(
    "aging",
    "wheel-info",
    "age, ready date, and weight loss for one wheel",
    args=(Arg("wheel", positional=True, required=True, help="wheel code"),),
)
def wheel(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return wheel_info(ctx.store.get("cheese_wheel", str(args["wheel"])), date.today())


@read_command(
    "aging",
    "wheel-history",
    "room movements recorded for one wheel",
    args=(Arg("wheel", positional=True, required=True, help="wheel code"),),
)
def history(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return wheel_history(ctx.store, str(args["wheel"]))


@read_command(
    "aging",
    "inventory",
    "aging and ready wheels by style and age band",
)
def inventory(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return aging_inventory(ctx.store, date.today())
