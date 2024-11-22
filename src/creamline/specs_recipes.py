"""Recipe declarations: formulations and scaled ingredients."""

from creamline.declarations import bp, choice, count, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("recipes", "cheese formulations scaled to vat volume")

CHEESE_RECIPE = area.declare(
    "cheese_recipe",
    text("name", required=True, help="display name of the cheese recipe"),
    text("style", required=True, help="style of this cheese recipe"),
    bp("target_yield_bp", required=True, minimum=1, maximum=10000),
    count("min_age_days", minimum=0, default=0),
    flow="draft>active|retired; active>retired",
    summary="One formulation. Ingredients are stated per 100 "
    "litres of milk and scaled exactly to any vat volume; "
    "ingredients change only while the recipe is draft, so an "
    "active formulation is a controlled document.",
)

RECIPE_INGREDIENT = area.declare(
    "recipe_ingredient",
    ref("recipe", "cheese_recipe", required=True),
    choice(
        "ingredient",
        "starter_culture",
        "rennet",
        "salt",
        "calcium_chloride",
        "annatto",
        "lipase",
        "mould_culture",
        "other",
        required=True,
    ),
    count("grams_per_100l", required=True, minimum=1),
    flow="recorded>void",
    summary="One ingredient dose per 100 litres of milk. A recipe "
    "states each ingredient once; void and re-record to change a "
    "dose while the recipe is still draft.",
)
