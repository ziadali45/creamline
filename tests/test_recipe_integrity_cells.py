"""Recipe integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_recipe_integrity import _recipe_scenario

from creamline.domain_recipe_integrity import recipe_integrity_report


def test_recipe_integrity_cells(seeded: SeedStore) -> None:
    _recipe_scenario(seeded)
    report = recipe_integrity_report(seeded, "2026-06")
    cheese_recipe_cells = section(report, "cheese_recipe")["by_style"]
    assert isinstance(cheese_recipe_cells, dict)
    # fmt: off
    assert cheese_recipe_cells["style 0"] == {
        'crecipe_by_status': {'draft': 1}, 'crecipe_codes': ['cheese-recipe-0'],
        'crecipe_count': 1, 'crecipe_live': 1, 'crecipe_min_age_days_total': 3,
        'crecipe_share_bp': 1111, 'crecipe_target_yield_bp_mean': 1000,
        'crecipe_target_yield_bp_total': 1000,
    }
    # fmt: on
    # fmt: off
    assert section(report, "cheese_recipe")["crecipe_status_matrix"] == {
        'style 0|draft': 1, 'style 1|retired': 1, 'style 2|active': 1,
        'style 3|draft': 1, 'style 4|active': 1, 'style 5|retired': 1,
        'style 6|draft': 1, 'style 7|retired': 1, 'style 8|active': 1,
    }
    # fmt: on
    recipe_ingredient_cells = section(report, "recipe_ingredient")["by_ingredient"]
    assert isinstance(recipe_ingredient_cells, dict)
    # fmt: off
    assert recipe_ingredient_cells["annatto"] == {
        'ringredient_by_status': {'void': 1},
        'ringredient_codes': ['recipe-ingredient-4'], 'ringredient_count': 1,
        'ringredient_grams_per_100l_mean': 35, 'ringredient_grams_per_100l_total': 35,
        'ringredient_live': 0, 'ringredient_own_count': 1, 'ringredient_share_bp': 1111,
    }
    # fmt: on
    # fmt: off
    assert section(report, "recipe_ingredient")["ringredient_status_matrix"] == {
        'annatto|void': 1, 'calcium_chloride|recorded': 1, 'lipase|void': 1,
        'mould_culture|recorded': 1, 'other|void': 1, 'rennet|void': 1, 'salt|void': 1,
        'starter_culture|recorded': 1, 'starter_culture|void': 1,
    }
    # fmt: on
    recipe_trial_cells = section(report, "recipe_trial")["by_outcome"]
    assert isinstance(recipe_trial_cells, dict)
    # fmt: off
    assert recipe_trial_cells["adopted"] == {
        'rtrial_actual_yield_bp_total': 3642, 'rtrial_by_status': {'void': 2},
        'rtrial_codes': ['recipe-trial-1', 'recipe-trial-5'], 'rtrial_count': 2,
        'rtrial_live': 0, 'rtrial_milk_ml_mean': 80020, 'rtrial_milk_ml_total': 160040,
        'rtrial_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert section(report, "recipe_trial")["rtrial_status_matrix"] == {
        'adopted|void': 2, 'promising|verified': 1, 'rejected|verified': 1,
        'repeat|recorded': 1, 'repeat|void': 1,
    }
    # fmt: on
    make_parameter_cells = section(report, "make_parameter")["by_parameter"]
    assert isinstance(make_parameter_cells, dict)
    # fmt: off
    assert make_parameter_cells["brine_hours"] == {
        'mparameter_by_status': {'void': 1}, 'mparameter_codes': ['make-parameter-5'],
        'mparameter_count': 1, 'mparameter_live': 0,
        'mparameter_minimum_value_total': 10, 'mparameter_share_bp': 1111,
        'mparameter_target_value_mean': 50, 'mparameter_target_value_total': 50,
    }
    # fmt: on
    # fmt: off
    assert section(report, "make_parameter")["mparameter_status_matrix"] == {
        'brine_hours|void': 1, 'cook_temperature|recorded': 1,
        'cook_temperature|void': 1, 'cut_size|void': 2, 'drain_ph|void': 1,
        'press_minutes|void': 1, 'press_weight|recorded': 1,
        'stretch_temperature|recorded': 1,
    }
    # fmt: on
    recipe_costing_cells = section(report, "recipe_costing")["by_recipe"]
    assert isinstance(recipe_costing_cells, dict)
    # fmt: off
    assert recipe_costing_cells["cheese-recipe-1"] == {
        'rcosting_by_status': {'superseded': 1}, 'rcosting_codes': ['recipe-costing-1'],
        'rcosting_count': 1, 'rcosting_ingredient_cost_cents_per_100l_total': 60,
        'rcosting_live': 0, 'rcosting_milk_cost_cents_per_100l_mean': 60,
        'rcosting_milk_cost_cents_per_100l_total': 60, 'rcosting_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "recipe_costing")["rcosting_status_matrix"] == {
        'cheese-recipe-1|superseded': 1, 'cheese-recipe-2|published': 1,
        'cheese-recipe-3|draft': 1, 'cheese-recipe-4|published': 1,
        'cheese-recipe-5|superseded': 1, 'cheese-recipe-7|superseded': 1,
    }
    # fmt: on


def test_recipe_integrity_empty(seeded: SeedStore) -> None:
    report = recipe_integrity_report(seeded, "2027-01")
    assert section(report, "recipe_trial")["rtrial_period_count"] == 0
    assert section(report, "recipe_trial")["rtrial_live_bp"] is None
    assert section(report, "recipe_costing")["rcosting_period_count"] == 0
    assert section(report, "recipe_costing")["rcosting_live_bp"] is None
    assert section(report, "gaps")["trial_labour_minutes"] is None
    assert section(report, "gaps")["ingredient_price_cents"] is None
    assert section(report, "gaps")["sensory_panel_size"] is None
    assert section(report, "gaps")["energy_kwh"] is None


def test_recipe_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("recipes")
    report = group.json("recipe-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["trial_labour_minutes"] is None
    text = group.ok("recipe-integrity", "2026-06").out
    assert "trial_labour_minutes" in text
