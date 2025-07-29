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

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import merged_summary, pick

ML_PER_100L = 100_000


def _ingredient_validate(store: Store, values: Record, existing: Record | None) -> None:
    recipe = store.find("cheese_recipe", str(values.get("recipe")))
    if recipe is not None:
        require_status(recipe, "draft", "recipe_not_draft", "ingredients change only while draft")
    code = store.conflicting_code(
        "recipe_ingredient",
        {
            "recipe": values.get("recipe"),
            "ingredient": values.get("ingredient"),
            "status": "recorded",
        },
        existing_code=str(existing["code"]) if existing else None,
    )
    if code is not None:
        raise conflict(
            "ingredient_already_stated",
            f"recipe {values.get('recipe')!r} already states "
            f"{values.get('ingredient')} as {code!r}",
        )


def _scaled_row(row: Record, milk_ml: int) -> dict[str, object]:
    numerator = int(row["grams_per_100l"] or 0) * milk_ml
    return {
        **pick(row, "ingredient", "grams_per_100l"),
        "grams": numerator // ML_PER_100L,
        "remainder_numerator": numerator % ML_PER_100L,
    }


def scale_recipe(store: Store, recipe_code: str, milk_ml: int) -> dict[str, object]:
    """Exact ingredient grams for one vat volume of milk."""
    recipe = store.get("cheese_recipe", recipe_code)
    if milk_ml <= 0:
        raise conflict("invalid_volume", "milk volume must be positive millilitres")
    ingredients = store.all_records(
        "recipe_ingredient", filters={"recipe": recipe_code, "status": "recorded"}
    )
    scaled = (_scaled_row(row, milk_ml) for row in ingredients)
    rows = sorted(scaled, key=lambda row: str(row["ingredient"]))
    return {
        "recipe": recipe["code"],
        **pick(recipe, "style", "status"),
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


register("recipe_ingredient", validate=_ingredient_validate)
