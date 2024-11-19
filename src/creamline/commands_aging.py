"""Aging commands: summary, due tasks, wheel information."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    Context,
    code_arg,
    date_value,
    read_command,
)
from creamline.commands_rows import (
    code_command,
    dated_command,
    optional_code_command,
    summary_command,
)
from creamline.declarations import Value
from creamline.domain_affinage import cave_excursions, defect_register, wheel_weight_curve
from creamline.domain_aging import (
    aging_inventory,
    aging_summary,
    wheel_history,
    wheel_info,
)

summary_command("aging", "room utilisation, wheels, tasks due today", aging_summary, dated=True)


@read_command(
    "aging", "due-tasks", "pending affinage tasks due on or before a date", args=(ON_ARG,)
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
    args=(code_arg("wheel"),),
)
def wheel(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return wheel_info(ctx.store.get("cheese_wheel", str(args["wheel"])), date.today())


code_command(
    "aging", "wheel-history", "room movements recorded for one wheel", "wheel", wheel_history
)


dated_command("aging", "inventory", "aging and ready wheels by style and age band", aging_inventory)


optional_code_command(
    "aging",
    "excursions",
    "cave readings outside room temperature and humidity bands",
    "room",
    cave_excursions,
    help="limit to one aging room code",
)


dated_command(
    "aging", "defect-register", "unresolved rind defects by severity and type", defect_register
)


code_command(
    "aging",
    "weight-curve",
    "moulding weight and weighings with loss rate for one wheel",
    "wheel",
    wheel_weight_curve,
)
