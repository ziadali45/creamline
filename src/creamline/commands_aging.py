"""Aging commands: summary, due tasks, wheel information."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_aging import aging_summary, wheel_info
from creamline.units import parse_date


@command("aging", "summary", "read", "room utilisation, wheels, tasks due today")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return aging_summary(ctx.store, date.today())


@command(
    "aging",
    "due-tasks",
    "read",
    "pending affinage tasks due on or before a date",
    args=(Arg("on", help="date YYYY-MM-DD, default today"),),
)
def due_tasks(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = parse_date(str(args["on"]), "on") if args["on"] else date.today()
    report = aging_summary(ctx.store, on)
    return {
        "on": on.isoformat(),
        "tasks_due": report["tasks_due"],
        "count": report["tasks_due_count"],
    }


@command(
    "aging",
    "wheel-info",
    "read",
    "age, ready date, and weight loss for one wheel",
    args=(Arg("wheel", positional=True, required=True, help="wheel code"),),
)
def wheel(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return wheel_info(ctx.store.get("cheese_wheel", str(args["wheel"])), date.today())
