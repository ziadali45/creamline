"""Substitution economics: dose mass, coverage, break-even price.

An approved substitution states a dose ratio (substitute grams
per original gram, in basis points) but the records carry no
price for either side: the substitute is free text, and a
costing's ingredient line is one aggregate for every culture,
rennet, and salt in the recipe. So this report never states a
cost delta in cents -- that field is None, named as
undeterminable -- and instead derives what the records do
support. Dose economics are exact: substitute grams per 100
litres are stated times 10,000 (dose_g x ratio_bp) so no
fraction is floored away, with the floored gram figure beside
it. The break-even price ratio is the substitute price per gram,
as basis points of the original's price per gram, at which the
swap costs the same: 10,000 / ratio_bp, in basis points
100,000,000 // ratio_bp. A swap at 15,000 bp dose breaks even
only if the substitute costs at most 6,666 bp (two thirds) of
the original per gram; above that it is a cost increase whatever
the aggregate ingredient line later shows. Coverage joins
approved swaps to the recorded ingredient doses of each recipe:
an approved swap whose original has no recorded dose is named
undosed and excluded from dose-mass totals, never dosed by
guess. Substitutions carry no dates and no trial link, so
ageing, period movement, and efficacy of a swap are all
undeterminable from the records and are not approximated.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, median_of, records_by_code
from creamline.units import ratio_bp


def _dose_map(ingredients: list[Record]) -> dict[tuple[str, str], int]:
    return {
        (str(row["recipe"]), str(row["ingredient"])): int(row["grams_per_100l"] or 0)
        for row in ingredients
        if row["status"] == "recorded"
    }


def _swap_row(
    swap: Record,
    recipe: Record | None,
    dose: int | None,
    total_dose: int,
    ingredient_cost: int | None,
) -> dict[str, object]:
    ratio = int(swap["ratio_bp"] or 0)
    substitute_x10000 = dose * ratio if dose is not None else None
    delta_x10000 = dose * (ratio - 10_000) if dose is not None else None
    return {
        "code": swap["code"],
        "recipe": swap["recipe"],
        "style": recipe["style"] if recipe is not None else None,
        "recipe_status": recipe["status"] if recipe is not None else None,
        "original": swap["original"],
        "substitute": swap["substitute"],
        "ratio_bp": ratio,
        "direction": "heavier" if ratio > 10_000 else "lighter" if ratio < 10_000 else "equal",
        "dose_grams_per_100l": dose,
        "substitute_grams_x10000_per_100l": substitute_x10000,
        "substitute_grams_per_100l": (
            substitute_x10000 // 10_000 if substitute_x10000 is not None else None
        ),
        "delta_grams_x10000_per_100l": delta_x10000,
        "delta_grams_x10000_per_1000l": delta_x10000 * 10 if delta_x10000 is not None else None,
        "original_share_of_dose_mass_bp": (
            ratio_bp(dose, total_dose) if dose is not None and total_dose else None
        ),
        "dose_mass_change_bp": (
            ratio_bp(delta_x10000, total_dose * 10_000)
            if delta_x10000 is not None and total_dose
            else None
        ),
        "breakeven_price_ratio_bp": 100_000_000 // ratio if ratio else None,
        "published_ingredient_cost_cents_per_100l": ingredient_cost,
        "cost_delta_cents_per_100l": None,
    }


def _coverage_rows(
    recipes: dict[str, Record],
    ingredients: list[Record],
    approved: list[Record],
    doses: dict[tuple[str, str], int],
) -> list[dict[str, object]]:
    stated = grouped_by([row for row in ingredients if row["status"] == "recorded"], "recipe")
    swaps_by_recipe = grouped_by(approved, "recipe")
    rows: list[dict[str, object]] = []
    for code in sorted(set(stated) | set(swaps_by_recipe)):
        recipe = recipes.get(code)
        if recipe is None:
            continue
        names = sorted(str(row["ingredient"]) for row in stated.get(code, []))
        covered = sorted(str(row["original"]) for row in swaps_by_recipe.get(code, []))
        total_dose = sum(doses.get((code, name), 0) for name in names)
        delta_x10000 = sum(
            doses[(code, str(row["original"]))] * (int(row["ratio_bp"] or 0) - 10_000)
            for row in swaps_by_recipe.get(code, [])
            if (code, str(row["original"])) in doses
        )
        rows.append(
            {
                "recipe": code,
                "style": recipe["style"],
                "recipe_status": recipe["status"],
                "stated_ingredients": names,
                "covered_ingredients": covered,
                "uncovered_ingredients": [name for name in names if name not in covered],
                "coverage_bp": ratio_bp(len([n for n in covered if n in names]), len(names))
                if names
                else None,
                "total_dose_grams_per_100l": total_dose,
                "substituted_dose_grams_x10000_per_100l": total_dose * 10_000 + delta_x10000,
                "dose_mass_change_bp": (
                    ratio_bp(delta_x10000, total_dose * 10_000) if total_dose else None
                ),
                "undosed_approved_swaps": [
                    str(row["code"])
                    for row in swaps_by_recipe.get(code, [])
                    if (code, str(row["original"])) not in doses
                ],
            }
        )
    return rows


def _by_original(swaps: list[Record], approved: list[Record]) -> list[dict[str, object]]:
    grouped = grouped_by(swaps, "original")
    approved_grouped = grouped_by(approved, "original")
    rows: list[dict[str, object]] = []
    for original in sorted(grouped):
        live = approved_grouped.get(original, [])
        ratios = [int(row["ratio_bp"] or 0) for row in live]
        rows.append(
            {
                "original": original,
                "approved": len(live),
                "proposed": sum(1 for row in grouped[original] if row["status"] == "proposed"),
                "declined": sum(1 for row in grouped[original] if row["status"] == "declined"),
                "retired": sum(1 for row in grouped[original] if row["status"] == "retired"),
                "median_approved_ratio_bp": median_of(ratios),
                "heavier": sum(1 for ratio in ratios if ratio > 10_000),
                "lighter": sum(1 for ratio in ratios if ratio < 10_000),
            }
        )
    return rows


def _reused_substitutes(approved: list[Record]) -> list[dict[str, object]]:
    grouped = grouped_by(
        approved, lambda row: str(row["substitute"]).strip().lower().replace(" ", "_")
    )
    reused = [
        {
            "substitute": name,
            "approved_swaps": len(group),
            "recipes": sorted({str(row["recipe"]) for row in group}),
            "originals": sorted({str(row["original"]) for row in group}),
        }
        for name, group in sorted(grouped.items())
        if len(group) > 1
    ]
    return sorted(reused, key=lambda row: -int(str(row["approved_swaps"])))


def substitution_economics_report(store: Store) -> dict[str, object]:
    """Approved swaps priced by dose mass and break-even, not cents."""
    recipes = records_by_code(store, "cheese_recipe")
    ingredients = store.all_records("recipe_ingredient")
    swaps = store.all_records("ingredient_substitution")
    approved = sorted(
        (row for row in swaps if row["status"] == "approved"),
        key=lambda row: (str(row["recipe"]), str(row["original"])),
    )
    doses = _dose_map(ingredients)
    dose_totals: dict[str, int] = {}
    for (recipe_code, _ingredient), grams in doses.items():
        dose_totals[recipe_code] = dose_totals.get(recipe_code, 0) + grams
    ingredient_costs = {
        str(row["recipe"]): int(row["ingredient_cost_cents_per_100l"] or 0)
        for row in store.all_records("recipe_costing", filters={"status": "published"})
    }
    rows = [
        _swap_row(
            swap,
            recipes.get(str(swap["recipe"])),
            doses.get((str(swap["recipe"]), str(swap["original"]))),
            dose_totals.get(str(swap["recipe"]), 0),
            ingredient_costs.get(str(swap["recipe"])),
        )
        for swap in approved
    ]
    coverage = _coverage_rows(recipes, ingredients, approved, doses)
    ratios = [int(row["ratio_bp"] or 0) for row in approved]
    extremes = sorted(rows, key=lambda row: int(str(row["ratio_bp"])))
    return {
        "swaps": rows,
        "approved_swaps": len(rows),
        "by_status": count_by(swaps, "status"),
        "by_original": _by_original(swaps, approved),
        "ratio_bp_distribution": distribution(ratios),
        "heavier_swaps": sum(1 for row in rows if row["direction"] == "heavier"),
        "lighter_swaps": sum(1 for row in rows if row["direction"] == "lighter"),
        "equal_swaps": sum(1 for row in rows if row["direction"] == "equal"),
        "median_breakeven_price_ratio_bp": median_of(
            [int(str(row["breakeven_price_ratio_bp"])) for row in rows]
        ),
        "highest_ratio_swap": (
            {"code": extremes[-1]["code"], "ratio_bp": extremes[-1]["ratio_bp"]}
            if extremes
            else None
        ),
        "lowest_ratio_swap": (
            {"code": extremes[0]["code"], "ratio_bp": extremes[0]["ratio_bp"]} if extremes else None
        ),
        "undosed_approved_swaps": [
            row["code"] for row in rows if row["dose_grams_per_100l"] is None
        ],
        "coverage": coverage,
        "recipes_fully_covered": [
            row["recipe"] for row in coverage if row["coverage_bp"] == 10_000
        ],
        "active_recipes_without_coverage": [
            row["recipe"]
            for row in coverage
            if row["recipe_status"] == "active" and not row["covered_ingredients"]
        ],
        "reused_substitutes": _reused_substitutes(approved),
        "basis": {
            "cost_delta": "None: no per-ingredient price exists and the "
            "substitute is free text; the costing ingredient line is an "
            "aggregate for the whole recipe, shown beside, never allocated",
            "breakeven": "substitute price per gram as bp of the original's "
            "at which the swap costs the same: 100,000,000 // ratio_bp",
            "dose_mass": "substitute grams x10,000 per 100l is exact "
            "(dose_g x ratio_bp); floored grams stated beside it",
            "undosed": "approved swap with no recorded dose for its "
            "original: named, excluded from dose-mass totals",
            "dates_trials": "substitutions carry no date or trial link, "
            "so ageing and efficacy are undeterminable, not approximated",
        },
    }
