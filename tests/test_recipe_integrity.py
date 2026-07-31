"""Recipe integrity: recipes, ingredients, trials, parameters, and costings agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_recipe_integrity import recipe_integrity_report


def _recipe_scenario(seeded: SeedStore) -> None:
    recipe_cheese_recipe_fields = ("name", "style", "target_yield_bp", "min_age_days")
    # fmt: off
    recipe_cheese_recipe_rows = (
        ('cheese-recipe-0', 'name 0', 'style 0', 1000, 3),
        ('cheese-recipe-1', 'name 1', 'style 1', 1100, 11),
        ('cheese-recipe-2', 'name 2', 'style 2', 1200, None),
        ('cheese-recipe-3', 'name 3', 'style 3', 1000, 27),
        ('cheese-recipe-4', 'name 4', 'style 4', 1100, 35),
        ('cheese-recipe-5', 'name 5', 'style 5', 1200, None),
        ('cheese-recipe-6', 'name 6', 'style 6', 1000, 51),
        ('cheese-recipe-7', 'name 7', 'style 7', 1100, 59),
        ('cheese-recipe-8', 'name 8', 'style 8', 1200, None),
    )
    # fmt: on
    for crecipe_row in recipe_cheese_recipe_rows:
        crecipe_vals = {
            k: v
            for k, v in zip(recipe_cheese_recipe_fields, crecipe_row[1:], strict=True)
            if v is not None
        }
        seeded.make("cheese_recipe", crecipe_row[0], **crecipe_vals)
    recipe_recipe_ingredient_fields = ("recipe", "ingredient", "grams_per_100l")
    # fmt: off
    recipe_recipe_ingredient_rows = (
        ('recipe-ingredient-0', 'cheese-recipe-0', 'starter_culture', 3),
        ('recipe-ingredient-1', 'cheese-recipe-1', 'rennet', 11),
        ('recipe-ingredient-2', 'cheese-recipe-2', 'salt', 19),
        ('recipe-ingredient-3', 'cheese-recipe-3', 'calcium_chloride', 27),
        ('recipe-ingredient-4', 'cheese-recipe-4', 'annatto', 35),
        ('recipe-ingredient-5', 'cheese-recipe-5', 'lipase', 43),
        ('recipe-ingredient-6', 'cheese-recipe-6', 'mould_culture', 51),
        ('recipe-ingredient-7', 'cheese-recipe-7', 'other', 59),
        ('recipe-ingredient-8', 'cheese-recipe-8', 'starter_culture', 67),
    )
    # fmt: on
    for ringredient_row in recipe_recipe_ingredient_rows:
        ringredient_vals = {
            k: v
            for k, v in zip(recipe_recipe_ingredient_fields, ringredient_row[1:], strict=True)
            if v is not None
        }
        seeded.make("recipe_ingredient", ringredient_row[0], **ringredient_vals)
    recipe_recipe_trial_fields = (
        "recipe",
        "trial_on",
        "milk_ml",
        "actual_yield_bp",
        "sensory_score",
        "outcome",
        "notes",
    )
    # fmt: off
    recipe_recipe_trial_rows = (
        ('recipe-trial-0', 'cheese-recipe-0', '2026-05-06', 40000, 900, 70, 'promising',
            'notes 0'),
        ('recipe-trial-1', 'cheese-recipe-1', '2026-06-02', 53340, 1207, 75, 'adopted',
            'notes 1'),
        ('recipe-trial-2', 'cheese-recipe-2', '2026-06-09', 66680, 1514, 80, 'rejected', None),
        ('recipe-trial-3', 'cheese-recipe-3', '2026-06-16', 80020, 1821, 85, 'repeat',
            'notes 3'),
        ('recipe-trial-4', 'cheese-recipe-4', '2026-06-23', 93360, 2128, 90, 'promising',
            'notes 4'),
        ('recipe-trial-5', 'cheese-recipe-5', '2026-06-27', 106700, 2435, 70, 'adopted', None),
        ('recipe-trial-6', 'cheese-recipe-6', '2026-07-04', 120040, 2742, 75, 'rejected',
            'notes 6'),
        ('recipe-trial-7', 'cheese-recipe-7', '2026-06-12', 133380, 3049, 80, 'repeat',
            'notes 7'),
        ('recipe-trial-8', 'cheese-recipe-8', '2026-05-20', 146720, 3356, 85, 'promising',
            None),
    )
    # fmt: on
    for rtrial_row in recipe_recipe_trial_rows:
        rtrial_vals = {
            k: v
            for k, v in zip(recipe_recipe_trial_fields, rtrial_row[1:], strict=True)
            if v is not None
        }
        seeded.make("recipe_trial", rtrial_row[0], **rtrial_vals)
    recipe_make_parameter_fields = (
        "recipe",
        "parameter",
        "target_value",
        "minimum_value",
        "maximum_value",
        "unit",
    )
    # fmt: off
    recipe_make_parameter_rows = (
        ('make-parameter-0', 'cheese-recipe-0', 'cook_temperature', 50, 10, 90, 'unit 0'),
        ('make-parameter-1', 'cheese-recipe-1', 'cut_size', 50, 10, 90, 'unit 1'),
        ('make-parameter-2', 'cheese-recipe-2', 'drain_ph', 50, 10, 90, 'unit 2'),
        ('make-parameter-3', 'cheese-recipe-3', 'press_weight', 50, 10, 90, 'unit 3'),
        ('make-parameter-4', 'cheese-recipe-4', 'press_minutes', 50, 10, 90, 'unit 4'),
        ('make-parameter-5', 'cheese-recipe-5', 'brine_hours', 50, 10, 90, 'unit 5'),
        ('make-parameter-6', 'cheese-recipe-6', 'stretch_temperature', 50, 10, 90, 'unit 6'),
        ('make-parameter-7', 'cheese-recipe-7', 'cook_temperature', 50, 10, 90, 'unit 7'),
        ('make-parameter-8', 'cheese-recipe-8', 'cut_size', 50, 10, 90, 'unit 8'),
    )
    # fmt: on
    for mparameter_row in recipe_make_parameter_rows:
        mparameter_vals = {
            k: v
            for k, v in zip(recipe_make_parameter_fields, mparameter_row[1:], strict=True)
            if v is not None
        }
        seeded.make("make_parameter", mparameter_row[0], **mparameter_vals)
    recipe_recipe_costing_fields = (
        "recipe",
        "costed_on",
        "milk_cost_cents_per_100l",
        "ingredient_cost_cents_per_100l",
        "labour_cost_cents_per_100l",
    )
    # fmt: off
    recipe_recipe_costing_rows = (
        ('recipe-costing-0', 'cheese-recipe-0', '2026-05-06', 40, 40, 40),
        ('recipe-costing-1', 'cheese-recipe-1', '2026-06-02', 60, 60, 60),
        ('recipe-costing-2', 'cheese-recipe-2', '2026-06-09', 80, None, None),
        ('recipe-costing-3', 'cheese-recipe-3', '2026-06-16', 100, 100, 100),
        ('recipe-costing-4', 'cheese-recipe-4', '2026-06-23', 120, 120, 120),
        ('recipe-costing-5', 'cheese-recipe-5', '2026-06-27', 140, None, None),
        ('recipe-costing-6', 'cheese-recipe-6', '2026-07-04', 160, 160, 160),
        ('recipe-costing-7', 'cheese-recipe-7', '2026-06-12', 180, 180, 180),
        ('recipe-costing-8', 'cheese-recipe-8', '2026-05-20', 200, None, None),
    )
    # fmt: on
    for rcosting_row in recipe_recipe_costing_rows:
        rcosting_vals = {
            k: v
            for k, v in zip(recipe_recipe_costing_fields, rcosting_row[1:], strict=True)
            if v is not None
        }
        seeded.make("recipe_costing", rcosting_row[0], **rcosting_vals)
    for cheese_recipe_code, cheese_recipe_target in [
        ("cheese-recipe-1", "retired"),
        ("cheese-recipe-2", "active"),
        ("cheese-recipe-4", "active"),
        ("cheese-recipe-5", "retired"),
        ("cheese-recipe-7", "retired"),
        ("cheese-recipe-8", "active"),
    ]:
        seeded.move("cheese_recipe", cheese_recipe_code, cheese_recipe_target, actor=QA)
    for recipe_ingredient_code, recipe_ingredient_target in [
        ("recipe-ingredient-1", "void"),
        ("recipe-ingredient-2", "void"),
        ("recipe-ingredient-4", "void"),
        ("recipe-ingredient-5", "void"),
        ("recipe-ingredient-7", "void"),
        ("recipe-ingredient-8", "void"),
    ]:
        seeded.move("recipe_ingredient", recipe_ingredient_code, recipe_ingredient_target, actor=QA)
    for recipe_trial_code, recipe_trial_target in [
        ("recipe-trial-1", "void"),
        ("recipe-trial-2", "verified"),
        ("recipe-trial-4", "verified"),
        ("recipe-trial-5", "void"),
        ("recipe-trial-7", "void"),
        ("recipe-trial-8", "verified"),
    ]:
        seeded.move("recipe_trial", recipe_trial_code, recipe_trial_target, actor=QA)
    for make_parameter_code, make_parameter_target in [
        ("make-parameter-1", "void"),
        ("make-parameter-2", "void"),
        ("make-parameter-4", "void"),
        ("make-parameter-5", "void"),
        ("make-parameter-7", "void"),
        ("make-parameter-8", "void"),
    ]:
        seeded.move("make_parameter", make_parameter_code, make_parameter_target, actor=QA)
    for recipe_costing_code, recipe_costing_target in [
        ("recipe-costing-1", "superseded"),
        ("recipe-costing-2", "published"),
        ("recipe-costing-4", "published"),
        ("recipe-costing-5", "superseded"),
        ("recipe-costing-7", "superseded"),
        ("recipe-costing-8", "published"),
    ]:
        seeded.move("recipe_costing", recipe_costing_code, recipe_costing_target, actor=QA)


def test_recipe_integrity_previous_month(seeded: SeedStore) -> None:
    _recipe_scenario(seeded)
    may_report = recipe_integrity_report(seeded, "2026-05")
    assert section(may_report, "cheese_recipe")["crecipe_period_count"] == 9
    assert section(may_report, "cheese_recipe")["crecipe_live_count"] == 6
    assert section(may_report, "recipe_ingredient")["ringredient_period_count"] == 9
    assert section(may_report, "recipe_ingredient")["ringredient_live_count"] == 3
    assert section(may_report, "recipe_trial")["rtrial_period_count"] == 2
    assert section(may_report, "recipe_trial")["rtrial_live_count"] == 1
    assert section(may_report, "make_parameter")["mparameter_period_count"] == 9
    assert section(may_report, "make_parameter")["mparameter_live_count"] == 3
    assert section(may_report, "recipe_costing")["rcosting_period_count"] == 2
    assert section(may_report, "recipe_costing")["rcosting_live_count"] == 2
