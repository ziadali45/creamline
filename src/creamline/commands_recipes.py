"""Recipe commands: summary and exact vat scaling."""

from creamline.commands import Arg, Context, code_arg, read_command
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_recipe_analytics import costing_variance_report
from creamline.domain_recipe_integrity import recipe_integrity_report
from creamline.domain_recipes import recipes_summary, scale_recipe
from creamline.domain_recipes_reports import (
    change_register,
    costing_report,
    parameter_sheet,
    substitution_register,
    trial_report,
)
from creamline.domain_substitution_analytics import substitution_economics_report

recipes = area_commands("recipes")


recipes.summary("formulations by status and active styles", recipes_summary, dated=True)


@read_command(
    "recipes",
    "scale",
    "exact ingredient grams and expected yield for a milk volume",
    args=(
        code_arg("recipe"),
        Arg("milk-ml", required=True, kind="int", help="milk volume in millilitres"),
    ),
)
def scale(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return scale_recipe(ctx.store, str(args["recipe"]), int(str(args["milk-ml"])))


recipes.code(
    "trial-report",
    "trial yields and scores against target",
    "recipe",
    trial_report,
    help="recipe code",
)
recipes.code(
    "parameter-sheet",
    "stated make parameters and gaps",
    "recipe",
    parameter_sheet,
    help="recipe code",
)
recipes.report("substitutions", "approved ingredient swaps with dose ratios", substitution_register)
recipes.report("costing-report", "published costings as cost per kilogram", costing_report)
recipes.on("change-register", "recipe change requests by risk and age", change_register)
recipes.period(
    "costing-variance",
    "costing movement by component with trial-yield repricing",
    costing_variance_report,
)
recipes.report(
    "substitution-economics",
    "approved swaps by dose mass, coverage, and break-even price",
    substitution_economics_report,
)


recipes.period(
    "recipe-integrity",
    "recipe integrity: recipes, ingredients, trials, parameters, and costings agreed",
    recipe_integrity_report,
)
