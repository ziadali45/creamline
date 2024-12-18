"""Planning declarations: weekly production plans and allocations."""

from creamline.declarations import choice, count, date_field, grams, integer, ml, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("planning", "weekly production plans and vat allocations")

PRODUCTION_PLAN = area.declare(
    "production_plan",
    date_field("week_start", required=True),
    text("style", required=True, help="style of this production plan"),
    count("target_wheels", required=True, minimum=1),
    ml("milk_budget_ml", required=True, minimum=1),
    flow="draft>confirmed|abandoned; confirmed>completed|abandoned",
    summary="One week's make plan for one style. Vat allocations "
    "draw against the milk budget; allocating beyond it is "
    "refused, so the plan is a real constraint, not a wish.",
)

PLAN_ALLOCATION = area.declare(
    "plan_allocation",
    ref("plan", "production_plan", required=True),
    ref("vat", "cheese_vat", required=True, help="cheese vat for this plan allocation"),
    date_field("planned_on", required=True),
    ml("milk_ml", required=True, minimum=1, help="milk ml of this plan allocation"),
    flow="planned>made|cancelled",
    summary="Milk allocated to one vat on one day under a plan. "
    "Live allocations sum against the plan budget; cancelling "
    "frees the milk. Planned date falls inside the plan week.",
)

DEMAND_FORECAST = area.declare(
    "demand_forecast",
    text("style", required=True, help="cheese style being forecast"),
    text("period", required=True, help="forecast month as YYYY-MM"),
    count("forecast_units", required=True, minimum=0, help="units expected to sell"),
    count(
        "confidence_bp", minimum=0, maximum=10000, default=5000, help="confidence in the forecast"
    ),
    text("based_on", help="evidence behind the forecast"),
    flow="draft>published|superseded; published>superseded",
    summary="One style's demand forecast for a month. One "
    "published forecast per style and period; accuracy reporting "
    "compares published forecasts with lots actually packed.",
)

INGREDIENT_REQUIREMENT = area.declare(
    "ingredient_requirement",
    ref("plan", "production_plan", required=True, help="plan needing the ingredient"),
    text("ingredient", required=True, help="culture, rennet, salt, or other input"),
    grams("required_grams", required=True, minimum=1, help="grams the plan needs"),
    grams("available_grams", minimum=0, default=0, help="grams already in store"),
    date_field("needed_on", required=True, help="date the ingredient is needed"),
    flow="calculated>ordered|fulfilled; ordered>fulfilled",
    summary="One ingredient line under a production plan. "
    "Shortage is required minus available, reported by needed "
    "date so ordering happens before the vat is waiting.",
)

SEASONAL_PLAN = area.declare(
    "seasonal_plan",
    choice("season", "spring", "summer", "autumn", "winter", required=True),
    count("year", required=True, minimum=2020, maximum=2100, help="plan year"),
    text("style", required=True, help="cheese style planned for the season"),
    count("target_wheels", required=True, minimum=1, help="wheels planned that season"),
    ml("milk_budget_ml", required=True, minimum=1, help="milk budgeted for the season"),
    integer(
        "expected_revenue_cents", minimum=0, default=0, help="revenue the season should return"
    ),
    flow="draft>approved|archived; approved>archived",
    summary="One season's make plan for one style. A season, "
    "year, and style hold one live plan; capacity reporting sums "
    "approved seasons against the milk they will need.",
)

CAPACITY_RESERVATION = area.declare(
    "capacity_reservation",
    ref("vat", "cheese_vat", required=True, help="vat being reserved"),
    date_field("reserved_on", required=True, help="date the vat is reserved for"),
    ml("milk_ml", required=True, minimum=1, help="milk volume reserved in the vat"),
    choice("purpose", "production", "trial", "cleaning", required=True),
    text("style", help="cheese style planned for the reservation"),
    flow="reserved>used|released",
    summary="One vat-day reservation. Reserved milk across live "
    "reservations may not exceed vat capacity that day, so two "
    "plans cannot promise the same vat twice.",
)
