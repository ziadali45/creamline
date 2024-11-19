"""Planning commands: summary and plan position."""

from creamline.commands_rows import (
    code_command,
    summary_command,
)
from creamline.domain_planning import plan_position, planning_summary

summary_command(
    "planning",
    "plans, confirmed milk budget versus allocated, target wheels",
    planning_summary,
    dated=True,
)


code_command(
    "planning",
    "position",
    "one plan's budget, allocations, and remaining milk",
    "plan",
    plan_position,
    help="production plan code",
)
