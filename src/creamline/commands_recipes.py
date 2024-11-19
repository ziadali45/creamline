"""Recipe commands: summary and exact vat scaling."""

from creamline.commands import Arg, Context, code_arg, read_command
from creamline.commands_rows import summary_command
from creamline.declarations import Value
from creamline.domain_recipes import recipes_summary, scale_recipe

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
