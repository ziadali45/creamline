"""Planning commands: summary and plan position."""

from creamline.commands import Arg, Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_planning import plan_position, planning_summary

summary_command(
    "planning",
    "plans, confirmed milk budget versus allocated, target wheels",
    planning_summary,
    dated=True,
)


@read_command(
    "planning",
    "position",
    "one plan's budget, allocations, and remaining milk",
    args=(Arg("plan", positional=True, required=True, help="production plan code"),),
)
def position(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return plan_position(ctx.store, str(args["plan"]))
