"""Planning commands: summary and plan position."""

from creamline.commands_rows import area_commands
from creamline.domain_plan_integrity import plan_integrity_report
from creamline.domain_planning import plan_position, planning_summary
from creamline.domain_planning_analytics import capacity_forecast_report
from creamline.domain_planning_depth import (
    forecast_accuracy,
    ingredient_shortages,
    seasonal_capacity,
    vat_utilisation,
)
from creamline.store_api import Store

planning = area_commands("planning")


planning.summary(
    "plans, confirmed milk budget versus allocated, target wheels", planning_summary, dated=True
)


planning.code(
    "position",
    "one plan's budget, allocations, and remaining milk",
    "plan",
    plan_position,
    help="production plan code",
)


planning.period("forecast-accuracy", "published forecasts versus units packed", forecast_accuracy)
planning.on("ingredient-shortages", "ingredient lines short of stock by date", ingredient_shortages)
planning.on("vat-utilisation", "reserved vat capacity over fourteen days", vat_utilisation)


def _seasonal(store: Store, year: str) -> dict[str, object]:
    return seasonal_capacity(store, int(year))


planning.code(
    "seasonal-capacity",
    "approved seasonal plans for one year",
    "year",
    _seasonal,
    help="plan year, for example 2026",
)

planning.period(
    "capacity-forecast",
    "planned versus actual make, forecast error, vat load, risk",
    capacity_forecast_report,
)
planning.period(
    "plan-integrity",
    "weekly plans, allocations, reservations, and seasons agreed",
    plan_integrity_report,
)
