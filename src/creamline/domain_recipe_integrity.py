"""Recipe integrity: recipes, ingredients, trials, parameters, and costings agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_recipe_agreement import mparameter_cells, rcosting_cells, rtrial_cells
from creamline.domain_recipe_sections import crecipe_cells, ringredient_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_RECIPE_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "cheese_recipe": "period by whole register, grouped by style, sums of "
    "target_yield_bp, min_age_days",
    "recipe_ingredient": "period by whole register, grouped by ingredient, sums of grams_per_100l",
    "recipe_trial": "period by trial_on, grouped by outcome, sums of milk_ml, "
    "actual_yield_bp, sensory_score",
    "make_parameter": "period by whole register, grouped by parameter, sums of "
    "target_value, minimum_value, maximum_value",
    "recipe_costing": "period by costed_on, grouped by recipe, sums of "
    "milk_cost_cents_per_100l, ingredient_cost_cents_per_100l, labour_cost_cents_per_100l",
    "recipe_trial_agreement": "recipe_trial grouped by recipe against every "
    "cheese_recipe; childless parents named",
    "recipe_costing_agreement": "recipe_costing grouped by recipe against every "
    "cheese_recipe; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "trial_labour_minutes, ingredient_price_cents, "
    "sensory_panel_size, energy_kwh None; no record carries them",
}

_RECIPE_GAPS = {
    "trial_labour_minutes": None, "ingredient_price_cents": None, "sensory_panel_size": None,
    "energy_kwh": None,
}  # fmt: skip


def _recipe_headline(
    cheese_recipe: list[Record],
    recipe_ingredient: list[Record],
    recipe_trial: list[Record],
    make_parameter: list[Record],
    recipe_costing: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "cheese_recipe_count": len(cheese_recipe),
        "cheese_recipe_target_yield_bp": total_of(cheese_recipe, "target_yield_bp"),
        "recipe_ingredient_count": len(recipe_ingredient),
        "recipe_ingredient_grams_per_100l": total_of(recipe_ingredient, "grams_per_100l"),
        "recipe_trial_count": len(in_period(recipe_trial, "trial_on", period)),
        "recipe_trial_milk_ml": sum(
            int_field(r, "milk_ml") for r in in_period(recipe_trial, "trial_on", period)
        ),
        "make_parameter_count": len(make_parameter),
        "make_parameter_target_value": total_of(make_parameter, "target_value"),
        "recipe_costing_count": len(in_period(recipe_costing, "costed_on", period)),
        "recipe_costing_milk_cost_cents_per_100l": sum(
            int_field(r, "milk_cost_cents_per_100l")
            for r in in_period(recipe_costing, "costed_on", period)
        ),
    }


def _recipe_trial_agreement(
    cheese_recipe: list[Record], recipe_trial: list[Record]
) -> dict[str, object]:
    recipe_trial_by_parent = grouped_by(recipe_trial, "recipe")
    cheese_recipe_codes = sorted(str(r["code"]) for r in cheese_recipe)
    recipe_trial_with = sorted(c for c in cheese_recipe_codes if c in recipe_trial_by_parent)
    recipe_trial_without = sorted(c for c in cheese_recipe_codes if c not in recipe_trial_by_parent)
    recipe_trial_cover = ratio_bp_or_none(len(recipe_trial_with), len(cheese_recipe_codes))
    recipe_trial_amt_by = {
        c: total_of(recipe_trial_by_parent.get(c, []), "milk_ml") for c in cheese_recipe_codes
    }
    recipe_trial_n_by = {c: len(recipe_trial_by_parent.get(c, [])) for c in cheese_recipe_codes}
    recipe_trial_amt_total = total_of(recipe_trial, "milk_ml")
    return {
        "cheese_recipe_count": len(cheese_recipe), "recipe_trial_count": len(recipe_trial),
        "cheese_recipe_with_recipe_trial": recipe_trial_with,
        "cheese_recipe_without_recipe_trial": recipe_trial_without,
        "cheese_recipe_cover_bp": recipe_trial_cover,
        "recipe_trial_milk_ml_total": recipe_trial_amt_total,
        "recipe_trial_per_cheese_recipe": recipe_trial_n_by,
        "recipe_trial_milk_ml_per_cheese_recipe": recipe_trial_amt_by,
    }  # fmt: skip


def _recipe_costing_agreement(
    cheese_recipe: list[Record], recipe_costing: list[Record]
) -> dict[str, object]:
    recipe_costing_by_parent = grouped_by(recipe_costing, "recipe")
    cheese_recipe_codes = sorted(str(r["code"]) for r in cheese_recipe)
    recipe_costing_with = sorted(c for c in cheese_recipe_codes if c in recipe_costing_by_parent)
    recipe_costing_without = sorted(
        c for c in cheese_recipe_codes if c not in recipe_costing_by_parent
    )
    recipe_costing_cover = ratio_bp_or_none(len(recipe_costing_with), len(cheese_recipe_codes))
    recipe_costing_amt_by = {
        c: total_of(recipe_costing_by_parent.get(c, []), "milk_cost_cents_per_100l")
        for c in cheese_recipe_codes
    }
    recipe_costing_n_by = {c: len(recipe_costing_by_parent.get(c, [])) for c in cheese_recipe_codes}
    recipe_costing_amt_total = total_of(recipe_costing, "milk_cost_cents_per_100l")
    return {
        "cheese_recipe_count": len(cheese_recipe), "recipe_costing_count": len(recipe_costing),
        "cheese_recipe_with_recipe_costing": recipe_costing_with,
        "cheese_recipe_without_recipe_costing": recipe_costing_without,
        "cheese_recipe_cover_bp": recipe_costing_cover,
        "recipe_costing_milk_cost_cents_per_100l_total": recipe_costing_amt_total,
        "recipe_costing_per_cheese_recipe": recipe_costing_n_by,
        "recipe_costing_milk_cost_cents_per_100l_per_cheese_recipe": recipe_costing_amt_by,
    }  # fmt: skip


def recipe_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Recipe integrity: recipes, ingredients, trials, parameters, and costings agreed."""
    recipe_start, recipe_end = period_bounds(period)
    cheese_recipe = store.all_records("cheese_recipe")
    recipe_ingredient = store.all_records("recipe_ingredient")
    recipe_trial = store.all_records("recipe_trial")
    make_parameter = store.all_records("make_parameter")
    recipe_costing = store.all_records("recipe_costing")
    recipe_headline_now = _recipe_headline(
        cheese_recipe, recipe_ingredient, recipe_trial, make_parameter, recipe_costing, period
    )
    recipe_previous = _recipe_headline(
        cheese_recipe,
        recipe_ingredient,
        recipe_trial,
        make_parameter,
        recipe_costing,
        previous_period(period),
    )
    cheese_recipe_section = crecipe_cells(cheese_recipe, recipe_start, recipe_end)
    recipe_ingredient_section = ringredient_cells(recipe_ingredient, recipe_start, recipe_end)
    recipe_trial_section = rtrial_cells(recipe_trial, recipe_start, recipe_end)
    make_parameter_section = mparameter_cells(make_parameter, recipe_start, recipe_end)
    recipe_costing_section = rcosting_cells(recipe_costing, recipe_start, recipe_end)
    recipe_sections: dict[str, object] = {
        "cheese_recipe": cheese_recipe_section,
        "recipe_ingredient": recipe_ingredient_section,
        "recipe_trial": recipe_trial_section,
        "make_parameter": make_parameter_section,
        "recipe_costing": recipe_costing_section,
        "recipe_trial_agreement": _recipe_trial_agreement(cheese_recipe, recipe_trial),
        "recipe_costing_agreement": _recipe_costing_agreement(cheese_recipe, recipe_costing),
        "cycle": {
            "cheese_recipe_period_count": cheese_recipe_section["crecipe_period_count"],
            "recipe_ingredient_period_count": recipe_ingredient_section["ringredient_period_count"],
            "recipe_trial_period_count": recipe_trial_section["rtrial_period_count"],
            "make_parameter_period_count": make_parameter_section["mparameter_period_count"],
            "recipe_costing_period_count": recipe_costing_section["rcosting_period_count"],
        },
        "previous": previous_section(
            period,
            recipe_previous,
            cheese_recipe_count_delta=recipe_headline_now["cheese_recipe_count"]
            - recipe_previous["cheese_recipe_count"],
        ),
    }
    return analytics_report(period, _RECIPE_BASIS, recipe_sections, gaps=dict(_RECIPE_GAPS))
