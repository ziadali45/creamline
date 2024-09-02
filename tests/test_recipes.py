"""Recipes area: controlled formulations and exact scaling."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_recipes import scale_recipe

seed_recipe = seeder(
    "cheese_recipe",
    {"name": "Farmhouse Cheddar", "style": "cheddar", "target_yield_bp": 1050, "min_age_days": 90},
    code="cheddar-1",
)

seed_ingredient = seeder(
    "recipe_ingredient",
    {"recipe": "cheddar-1", "ingredient": "starter_culture", "grams_per_100l": 12},
)


def test_ingredients_only_on_draft_and_once(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    seed_ingredient(seeded, "ing-culture")
    with refuses("ingredient_already_stated"):
        seed_ingredient(seeded, "ing-culture-2", grams_per_100l=15)
    seeded.move("recipe_ingredient", "ing-culture", "void")
    seed_ingredient(seeded, "ing-culture-2", grams_per_100l=15)
    seeded.move("cheese_recipe", "cheddar-1", "active")
    with refuses("recipe_not_draft"):
        seed_ingredient(seeded, "ing-rennet", ingredient="rennet", grams_per_100l=30)


def test_scale_recipe_exact_arithmetic(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    seed_ingredient(seeded, "ing-culture")  # 12 g per 100 l
    seed_ingredient(seeded, "ing-rennet", ingredient="rennet", grams_per_100l=30)
    seed_ingredient(seeded, "ing-salt", ingredient="salt", grams_per_100l=2500)
    scaled = scale_recipe(seeded, "cheddar-1", 450_000)  # 450 litres
    by_name = {row["ingredient"]: row for row in scaled["ingredients"]}  # type: ignore[union-attr]
    assert by_name["starter_culture"]["grams"] == 54
    assert by_name["rennet"]["grams"] == 135
    assert by_name["salt"]["grams"] == 11250
    assert scaled["expected_cheese_grams"] == 450_000 * 1050 // 10_000
    odd = scale_recipe(seeded, "cheddar-1", 333_333)
    culture = {r["ingredient"]: r for r in odd["ingredients"]}["starter_culture"]  # type: ignore[union-attr]
    assert culture["grams"] == 12 * 333_333 // 100_000
    assert culture["remainder_numerator"] == (12 * 333_333) % 100_000
    with refuses("invalid_volume"):
        scale_recipe(seeded, "cheddar-1", 0)


def test_recipes_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "recipes",
        "cheese-recipe",
        "cheddar-1",
        name="Farmhouse Cheddar",
        style="cheddar",
        target_yield_bp=1050,
        min_age_days=90,
    )
    cli_admin.add(
        "recipes",
        "recipe-ingredient",
        "ing-salt",
        recipe="cheddar-1",
        ingredient="salt",
        grams_per_100l=2500,
    )
    scaled = cli_admin.json("recipes", "scale", "cheddar-1", "--milk-ml", "450000")
    assert scaled["ingredients"][0]["grams"] == 11250
    assert scaled["expected_cheese_grams"] == 47250
    summary = cli_admin.json("recipes", "summary")
    assert summary["recipes_by_status"]["draft"] == 1
