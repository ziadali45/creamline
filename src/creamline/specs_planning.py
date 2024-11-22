"""Planning declarations: weekly production plans and allocations."""

from creamline.declarations import count, date_field, ml, ref, text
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
