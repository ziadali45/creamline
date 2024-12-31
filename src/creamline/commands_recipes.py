"""Recipe commands: summary and exact vat scaling."""

from creamline.commands import Arg, Context, code_arg, read_command
from creamline.commands_rows import code_command, on_command, report_command, summary_command
from creamline.declarations import Value
from creamline.domain_recipes import recipes_summary, scale_recipe
from creamline.domain_recipes_reports import (
    change_register,
    costing_report,
    parameter_sheet,
    substitution_register,
    trial_report,
)

summary_command("recipes", "formulations by status and active styles", recipes_summary, dated=True)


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


code_command(
    "recipes",
    "trial-report",
    "trial yields and scores against target",
    "recipe",
    trial_report,
    help="recipe code",
)
code_command(
    "recipes",
    "parameter-sheet",
    "stated make parameters and gaps",
    "recipe",
    parameter_sheet,
    help="recipe code",
)
report_command(
    "recipes", "substitutions", "approved ingredient swaps with dose ratios", substitution_register
)
report_command(
    "recipes", "costing-report", "published costings as cost per kilogram", costing_report
)
on_command("recipes", "change-register", "recipe change requests by risk and age", change_register)
