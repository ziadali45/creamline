"""Recipe domain rules: controlled formulations, exact scaling.

Ingredients change only on draft recipes and each ingredient is
stated once. Scaling to a vat volume is exact integer arithmetic:
grams = grams_per_100l * milk_ml / 100_000, floored, with the
remainder reported so nothing vanishes silently. Expected cheese
mass applies the target yield basis points to milk mass at
1 gram per millilitre, stated as an approximation in the output.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary

if TYPE_CHECKING:
    from creamline.store import Store

ML_PER_100L = 100_000


def _ingredient_validate(store: Store, values: Record, existing: Record | None) -> None:
    recipe = store.find("cheese_recipe", str(values.get("recipe")))
    if recipe is not None and recipe["status"] != "draft":
        raise conflict(
            "recipe_not_draft",
            f"recipe {recipe['code']!r} is {recipe['status']}; ingredients change only while draft",
        )
    rows = store.conn.execute(
        "SELECT code FROM recipe_ingredients "
        "WHERE recipe = ? AND ingredient = ? AND status = 'recorded'",
        (values.get("recipe"), values.get("ingredient")),
    ).fetchall()
    for (code,) in rows:
        if existing is None or code != existing["code"]:
            raise conflict(
                "ingredient_already_stated",
                f"recipe {values.get('recipe')!r} already states "
                f"{values.get('ingredient')} as {code!r}",
            )


def scale_recipe(store: Store, recipe_code: str, milk_ml: int) -> dict[str, object]:
    """Exact ingredient grams for one vat volume of milk."""
    recipe = store.get("cheese_recipe", recipe_code)
    if milk_ml <= 0:
        raise conflict("invalid_volume", "milk volume must be positive millilitres")
    rows: list[dict[str, object]] = []
    for row in store.all_records(
        "recipe_ingredient", filters={"recipe": recipe_code, "status": "recorded"}
    ):
        numerator = int(row["grams_per_100l"] or 0) * milk_ml
        rows.append(
            {
                "ingredient": row["ingredient"],
                "grams_per_100l": row["grams_per_100l"],
                "grams": numerator // ML_PER_100L,
                "remainder_numerator": numerator % ML_PER_100L,
            }
        )
    rows.sort(key=lambda row: str(row["ingredient"]))
    return {
        "recipe": recipe["code"],
        "style": recipe["style"],
        "status": recipe["status"],
        "milk_ml": milk_ml,
        "ingredients": rows,
        "expected_cheese_grams": milk_ml * int(recipe["target_yield_bp"] or 0) // 10_000,
        "yield_basis": "target_yield_bp applied to milk mass at 1 g/ml",
    }


def recipes_summary(store: Store, today: date) -> dict[str, object]:
    active = store.all_records("cheese_recipe", filters={"status": "active"})
    return merged_summary(
        store,
        {
            "active_styles": sorted({str(row["style"]) for row in active}),
        },
        recipes="cheese_recipe",
        ingredients="recipe_ingredient",
    )


register("recipe_ingredient", Hooks(validate=_ingredient_validate))
