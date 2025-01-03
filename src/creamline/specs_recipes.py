"""Recipe declarations: formulations and scaled ingredients."""

from creamline.declarations import bp, choice, count, date_field, integer, ml, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("recipes", "cheese formulations scaled to vat volume")

INGREDIENTS = (
    "starter_culture",
    "rennet",
    "salt",
    "calcium_chloride",
    "annatto",
    "lipase",
    "mould_culture",
    "other",
)

MAKE_PARAMETERS = (
    "cook_temperature",
    "cut_size",
    "drain_ph",
    "press_weight",
    "press_minutes",
    "brine_hours",
    "stretch_temperature",
)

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
    choice("ingredient", *INGREDIENTS, required=True),
    count("grams_per_100l", required=True, minimum=1),
    flow="recorded>void",
    summary="One ingredient dose per 100 litres of milk. A recipe "
    "states each ingredient once; void and re-record to change a "
    "dose while the recipe is still draft.",
)

RECIPE_TRIAL = area.declare(
    "recipe_trial",
    ref("recipe", "cheese_recipe", required=True, help="formulation under trial"),
    date_field("trial_on", required=True, help="date the trial vat was made"),
    ml("milk_ml", required=True, minimum=1, help="milk volume used in the trial"),
    bp("actual_yield_bp", required=True, minimum=0, maximum=10000, help="yield achieved"),
    count("sensory_score", minimum=0, maximum=100, default=0, help="panel score out of 100"),
    choice("outcome", "promising", "adopted", "rejected", "repeat", required=True),
    text("notes", help="what the panel and maker observed"),
    flow="recorded>verified|void",
    summary="One trial make of a formulation. Yield variance is "
    "measured against the recipe target, so adoption rests on "
    "repeated makes at known yield and score, not one good vat.",
)

INGREDIENT_SUBSTITUTION = area.declare(
    "ingredient_substitution",
    ref("recipe", "cheese_recipe", required=True, help="recipe the swap applies to"),
    choice(
        "original",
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
    text("substitute", required=True, help="ingredient used instead"),
    bp(
        "ratio_bp",
        required=True,
        minimum=1,
        maximum=30000,
        help="substitute grams per original gram, in basis points",
    ),
    text("reason", required=True, help="why the substitution exists"),
    flow="proposed>approved|declined; approved>retired",
    summary="One approved ingredient swap for a recipe. A recipe "
    "and original ingredient hold one approved substitution, "
    "with the dose ratio stated exactly so a shortage does not "
    "become guesswork at the vat.",
)

MAKE_PARAMETER = area.declare(
    "make_parameter",
    ref("recipe", "cheese_recipe", required=True, help="recipe this parameter governs"),
    choice(
        "parameter",
        "cook_temperature",
        "cut_size",
        "drain_ph",
        "press_weight",
        "press_minutes",
        "brine_hours",
        "stretch_temperature",
        required=True,
    ),
    integer("target_value", required=True, help="target in the stated unit"),
    integer("minimum_value", required=True, help="lowest acceptable value"),
    integer("maximum_value", required=True, help="highest acceptable value"),
    text("unit", required=True, help="unit the values are stated in"),
    flow="recorded>void",
    summary="One controlled make parameter with its tolerance "
    "band. Target must sit inside the band; a recipe states "
    "each parameter once, voiding to revise while draft.",
)

RECIPE_COSTING = area.declare(
    "recipe_costing",
    ref("recipe", "cheese_recipe", required=True, help="formulation being costed"),
    date_field("costed_on", required=True, help="date the costing was struck"),
    integer("milk_cost_cents_per_100l", required=True, minimum=0, help="milk cost per 100 litres"),
    integer(
        "ingredient_cost_cents_per_100l",
        minimum=0,
        default=0,
        help="cultures and rennet per 100 litres",
    ),
    integer("labour_cost_cents_per_100l", minimum=0, default=0, help="maker time per 100 litres"),
    integer("packaging_cost_cents_per_100l", minimum=0, default=0, help="packaging per 100 litres"),
    flow="draft>published|superseded; published>superseded",
    summary="One costing of a formulation per 100 litres. One "
    "published costing per recipe; cost per kilogram divides "
    "the total by expected cheese mass at target yield.",
)

RECIPE_CHANGE_REQUEST = area.declare(
    "recipe_change_request",
    ref("recipe", "cheese_recipe", required=True, help="active recipe to change"),
    date_field("requested_on", required=True, help="date the change was requested"),
    text("change_summary", required=True, help="what would change in the formulation"),
    text("rationale", required=True, help="evidence or problem behind the change"),
    choice("risk", "low", "medium", "high", default="medium"),
    flow="submitted>approved|declined; approved>implemented",
    summary="One proposed change to an active formulation. "
    "Approval is segregated from the requester and high-risk "
    "changes need a verified trial before implementation, so "
    "controlled documents never drift informally.",
)
