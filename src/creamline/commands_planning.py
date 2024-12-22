"""Planning commands: summary and plan position."""

from creamline.commands_rows import code_command, on_command, period_command, summary_command
from creamline.domain_planning import plan_position, planning_summary
from creamline.domain_planning_depth import (
    forecast_accuracy,
    ingredient_shortages,
    seasonal_capacity,
    vat_utilisation,
)
from creamline.store_api import Store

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


def _seasonal(store: Store, year: str) -> dict[str, object]:
    return seasonal_capacity(store, int(year))


code_command(
    "planning",
    "seasonal-capacity",
    "approved seasonal plans for one year",
    "year",
    _seasonal,
    help="plan year, for example 2026",
)
