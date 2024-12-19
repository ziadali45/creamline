"""Planning commands: summary and plan position."""

from creamline.commands import Context
from creamline.commands_rows import code_command, on_command, period_command, summary_command
from creamline.declarations import Value
from creamline.domain_planning import plan_position, planning_summary
from creamline.domain_planning_depth import (
    forecast_accuracy,
    ingredient_shortages,
    seasonal_capacity,
    vat_utilisation,
)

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


period_command(
    "planning", "forecast-accuracy", "published forecasts versus units packed", forecast_accuracy
)
on_command(
    "planning",
    "ingredient-shortages",
    "ingredient lines short of stock by date",
    ingredient_shortages,
)
on_command(
    "planning", "vat-utilisation", "reserved vat capacity over fourteen days", vat_utilisation
)


def _seasonal(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return seasonal_capacity(ctx.store, int(str(args["year"])))


code_command(
    "planning",
    "seasonal-capacity",
    "approved seasonal plans for one year",
    "year",
    _seasonal,
    help="plan year, for example 2026",
)
