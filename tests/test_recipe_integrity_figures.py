"""Recipe integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_recipe_integrity import _recipe_scenario

from creamline.domain_recipe_integrity import recipe_integrity_report


def test_recipe_integrity_figures(seeded: SeedStore) -> None:
    _recipe_scenario(seeded)
    report = recipe_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    cheese_recipe_section = section(report, "cheese_recipe")
    assert cheese_recipe_section["crecipe_all_count"] == 9
    assert cheese_recipe_section["crecipe_by_status"] == {"active": 3, "draft": 3, "retired": 3}
    # fmt: off
    assert cheese_recipe_section["crecipe_closed_codes"] == [
        'cheese-recipe-1', 'cheese-recipe-5', 'cheese-recipe-7',
    ]
    # fmt: on
    assert cheese_recipe_section["crecipe_closed_count"] == 3
    recipe_ingredient_section = section(report, "recipe_ingredient")
    assert recipe_ingredient_section["ringredient_all_count"] == 9
    assert recipe_ingredient_section["ringredient_by_status"] == {"recorded": 3, "void": 6}
    # fmt: off
    assert recipe_ingredient_section["ringredient_closed_codes"] == [
        'recipe-ingredient-1', 'recipe-ingredient-2', 'recipe-ingredient-4',
        'recipe-ingredient-5', 'recipe-ingredient-7', 'recipe-ingredient-8',
    ]
    # fmt: on
    assert recipe_ingredient_section["ringredient_closed_count"] == 6
    recipe_trial_section = section(report, "recipe_trial")
    # fmt: off
    assert recipe_trial_section["rtrial_actual_yield_bp_distribution"] == {
        'count': 6, 'max': 3049, 'mean': 2025, 'median': 1974, 'min': 1207,
        'total': 12154,
    }
    # fmt: on
    assert recipe_trial_section["rtrial_actual_yield_bp_per_milk_ml_bp"] == 228
    assert recipe_trial_section["rtrial_actual_yield_bp_total"] == 12154
    assert recipe_trial_section["rtrial_all_count"] == 9
    make_parameter_section = section(report, "make_parameter")
    assert make_parameter_section["mparameter_all_count"] == 9
    assert make_parameter_section["mparameter_by_status"] == {"recorded": 3, "void": 6}
    # fmt: off
    assert make_parameter_section["mparameter_closed_codes"] == [
        'make-parameter-1', 'make-parameter-2', 'make-parameter-4', 'make-parameter-5',
        'make-parameter-7', 'make-parameter-8',
    ]
    # fmt: on
    assert make_parameter_section["mparameter_closed_count"] == 6
    recipe_costing_section = section(report, "recipe_costing")
    assert recipe_costing_section["rcosting_all_count"] == 9
    # fmt: off
    assert recipe_costing_section["rcosting_by_status"] == {
        'draft': 1, 'published': 2, 'superseded': 3,
    }
    # fmt: on
    # fmt: off
    assert recipe_costing_section["rcosting_closed_codes"] == [
        'recipe-costing-1', 'recipe-costing-5', 'recipe-costing-7',
    ]
    # fmt: on
    assert recipe_costing_section["rcosting_closed_count"] == 3
    recipe_trial_agree = section(report, "recipe_trial_agreement")
    assert recipe_trial_agree["cheese_recipe_count"] == 9
    assert recipe_trial_agree["cheese_recipe_cover_bp"] == 10000
    # fmt: off
    assert recipe_trial_agree["cheese_recipe_with_recipe_trial"] == [
        'cheese-recipe-0', 'cheese-recipe-1', 'cheese-recipe-2', 'cheese-recipe-3',
        'cheese-recipe-4', 'cheese-recipe-5', 'cheese-recipe-6', 'cheese-recipe-7',
        'cheese-recipe-8',
    ]
    # fmt: on
    assert recipe_trial_agree["cheese_recipe_without_recipe_trial"] == []
    assert recipe_trial_agree["recipe_trial_count"] == 9
    # fmt: off
    assert recipe_trial_agree["recipe_trial_milk_ml_per_cheese_recipe"] == {
        'cheese-recipe-0': 40000, 'cheese-recipe-1': 53340, 'cheese-recipe-2': 66680,
        'cheese-recipe-3': 80020, 'cheese-recipe-4': 93360, 'cheese-recipe-5': 106700,
        'cheese-recipe-6': 120040, 'cheese-recipe-7': 133380, 'cheese-recipe-8': 146720,
    }
    # fmt: on
    assert recipe_trial_agree["recipe_trial_milk_ml_total"] == 840240
    recipe_costing_agree = section(report, "recipe_costing_agreement")
    assert recipe_costing_agree["cheese_recipe_count"] == 9
    assert recipe_costing_agree["cheese_recipe_cover_bp"] == 10000
    # fmt: off
    assert recipe_costing_agree["cheese_recipe_with_recipe_costing"] == [
        'cheese-recipe-0', 'cheese-recipe-1', 'cheese-recipe-2', 'cheese-recipe-3',
        'cheese-recipe-4', 'cheese-recipe-5', 'cheese-recipe-6', 'cheese-recipe-7',
        'cheese-recipe-8',
    ]
    # fmt: on
    assert recipe_costing_agree["cheese_recipe_without_recipe_costing"] == []
    assert recipe_costing_agree["recipe_costing_count"] == 9
    # fmt: off
    assert recipe_costing_agree["recipe_costing_milk_cost_cents_per_100l_per_cheese_recipe"] == {
        'cheese-recipe-0': 40, 'cheese-recipe-1': 60, 'cheese-recipe-2': 80,
        'cheese-recipe-3': 100, 'cheese-recipe-4': 120, 'cheese-recipe-5': 140,
        'cheese-recipe-6': 160, 'cheese-recipe-7': 180, 'cheese-recipe-8': 200,
    }
    # fmt: on
    assert recipe_costing_agree["recipe_costing_milk_cost_cents_per_100l_total"] == 1080
    cycle_section = section(report, "cycle")
    assert cycle_section["cheese_recipe_period_count"] == 9
    assert cycle_section["make_parameter_period_count"] == 9
    assert cycle_section["recipe_costing_period_count"] == 6
    assert cycle_section["recipe_ingredient_period_count"] == 9
    assert cycle_section["recipe_trial_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["cheese_recipe_count"] == 9
    assert previous_section["cheese_recipe_count_delta"] == 0
    assert previous_section["cheese_recipe_target_yield_bp"] == 9900
    assert previous_section["make_parameter_count"] == 9
    assert previous_section["make_parameter_target_value"] == 450
    assert previous_section["period"] == "2026-05"
    assert previous_section["recipe_costing_count"] == 2
    assert previous_section["recipe_costing_milk_cost_cents_per_100l"] == 240
    assert previous_section["recipe_ingredient_count"] == 9
    assert previous_section["recipe_ingredient_grams_per_100l"] == 315
    assert previous_section["recipe_trial_count"] == 2
    assert previous_section["recipe_trial_milk_ml"] == 186720
    gaps_section = section(report, "gaps")
    assert gaps_section["trial_labour_minutes"] is None
    assert gaps_section["ingredient_price_cents"] is None
    assert gaps_section["sensory_panel_size"] is None
    assert gaps_section["energy_kwh"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'cheese_recipe', 'cohort', 'gaps', 'make_parameter', 'previous',
        'recipe_costing', 'recipe_costing_agreement', 'recipe_ingredient',
        'recipe_trial', 'recipe_trial_agreement',
    ]
    # fmt: on
