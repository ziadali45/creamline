"""Substitution economics: dose mass, break-even, coverage, gaps."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore
from test_recipes import seed_ingredient, seed_recipe
from test_recipes_depth import seed_costing, seed_swap

from creamline.domain_substitution_analytics import substitution_economics_report

_RECIPES = (
    ("cheddar-1", "Farmhouse Cheddar", "cheddar", 1050),
    ("gouda-1", "Young Gouda", "gouda", 1200),
    ("brie-1", "Soft Brie", "brie", 900),
    ("wensleydale-1", "Wensleydale", "wensleydale", 980),
)
_DOSES = (
    ("dose-ched-culture", "cheddar-1", "starter_culture", 12),
    ("dose-ched-rennet", "cheddar-1", "rennet", 30),
    ("dose-ched-salt", "cheddar-1", "salt", 2500),
    ("dose-gouda-culture", "gouda-1", "starter_culture", 20),
    ("dose-gouda-rennet", "gouda-1", "rennet", 25),
    ("dose-brie-salt", "brie-1", "salt", 100),
    ("dose-wens-rennet", "wensleydale-1", "rennet", 10),
)
_APPROVED = (
    ("swap-ched-rennet", "cheddar-1", "rennet", "microbial coagulant", 15_000),
    ("swap-ched-salt", "cheddar-1", "salt", "sea salt flakes", 9000),
    ("swap-gouda-rennet", "gouda-1", "rennet", "microbial coagulant", 12_000),
    ("swap-gouda-annatto", "gouda-1", "annatto", "natural colour", 8000),
    ("swap-wens-rennet", "wensleydale-1", "rennet", "vegetable coagulant", 10_000),
)


def _substitution_scenario(seeded: SeedStore) -> dict[str, object]:
    for code, name, style, target in _RECIPES:
        seed_recipe(seeded, code, name=name, style=style, target_yield_bp=target)
    for code, recipe, ingredient, grams in _DOSES:
        seed_ingredient(seeded, code, recipe=recipe, ingredient=ingredient, grams_per_100l=grams)
    for code, recipe, original, substitute, ratio in _APPROVED:
        seed_swap(
            seeded,
            code,
            recipe=recipe,
            original=original,
            substitute=substitute,
            ratio_bp=ratio,
            reason=f"{original} cover for {recipe}",
        )
        seeded.move("ingredient_substitution", code, "approved", actor=ADMIN)
    seed_swap(
        seeded,
        "swap-ched-culture",
        original="starter_culture",
        substitute="direct-set culture",
        ratio_bp=11_000,
        reason="culture delivery gap",
    )
    seed_swap(
        seeded,
        "swap-gouda-salt",
        recipe="gouda-1",
        original="salt",
        substitute="rock salt",
        ratio_bp=9500,
        reason="salt grade trial",
    )
    seeded.move("ingredient_substitution", "swap-gouda-salt", "declined", actor=ADMIN)
    seed_costing(seeded, "cost-ched", costed_on="2026-06-01")
    seeded.move("recipe_costing", "cost-ched", "published", actor=ADMIN)
    for code, _name, _style, _target in _RECIPES:
        seeded.move("cheese_recipe", code, "active")
    return substitution_economics_report(seeded)


def test_dose_mass_breakeven_and_cost_gap(seeded: SeedStore) -> None:
    report = _substitution_scenario(seeded)
    swaps = {row["code"]: row for row in report["swaps"]}  # type: ignore[union-attr]
    rennet = swaps["swap-ched-rennet"]
    assert rennet["direction"] == "heavier"
    assert rennet["dose_grams_per_100l"] == 30
    assert rennet["substitute_grams_x10000_per_100l"] == 450_000
    assert rennet["substitute_grams_per_100l"] == 45
    assert rennet["delta_grams_x10000_per_100l"] == 150_000
    assert rennet["delta_grams_x10000_per_1000l"] == 1_500_000
    assert rennet["original_share_of_dose_mass_bp"] == 118
    assert rennet["dose_mass_change_bp"] == 59
    assert rennet["breakeven_price_ratio_bp"] == 6666
    assert rennet["published_ingredient_cost_cents_per_100l"] == 300
    assert rennet["cost_delta_cents_per_100l"] is None
    salt = swaps["swap-ched-salt"]
    assert salt["direction"] == "lighter"
    assert salt["substitute_grams_per_100l"] == 2250
    assert salt["delta_grams_x10000_per_100l"] == -2_500_000
    assert salt["original_share_of_dose_mass_bp"] == 9835
    assert salt["dose_mass_change_bp"] == -983
    assert salt["breakeven_price_ratio_bp"] == 11_111
    annatto = swaps["swap-gouda-annatto"]
    assert annatto["dose_grams_per_100l"] is None
    assert annatto["substitute_grams_x10000_per_100l"] is None
    assert annatto["breakeven_price_ratio_bp"] == 12_500
    assert annatto["published_ingredient_cost_cents_per_100l"] is None
    assert swaps["swap-wens-rennet"]["direction"] == "equal"
    assert report["approved_swaps"] == 5
    assert report["by_status"] == {"approved": 5, "proposed": 1, "declined": 1}
    assert (report["heavier_swaps"], report["lighter_swaps"], report["equal_swaps"]) == (2, 2, 1)
    assert report["ratio_bp_distribution"] == {
        "count": 5,
        "total": 54_000,
        "mean": 10_800,
        "median": 10_000,
        "min": 8000,
        "max": 15_000,
    }
    assert report["median_breakeven_price_ratio_bp"] == 10_000
    assert report["highest_ratio_swap"] == {"code": "swap-ched-rennet", "ratio_bp": 15_000}
    assert report["lowest_ratio_swap"] == {"code": "swap-gouda-annatto", "ratio_bp": 8000}
    assert report["undosed_approved_swaps"] == ["swap-gouda-annatto"]
    assert "free text" in report["basis"]["cost_delta"]  # type: ignore[index]


def test_coverage_by_original_and_reuse(seeded: SeedStore) -> None:
    report = _substitution_scenario(seeded)
    coverage = {row["recipe"]: row for row in report["coverage"]}  # type: ignore[union-attr]
    cheddar = coverage["cheddar-1"]
    assert cheddar["stated_ingredients"] == ["rennet", "salt", "starter_culture"]
    assert cheddar["covered_ingredients"] == ["rennet", "salt"]
    assert cheddar["uncovered_ingredients"] == ["starter_culture"]
    assert cheddar["coverage_bp"] == 6667
    assert cheddar["total_dose_grams_per_100l"] == 2542
    assert cheddar["substituted_dose_grams_x10000_per_100l"] == 23_070_000
    assert cheddar["dose_mass_change_bp"] == -924
    gouda = coverage["gouda-1"]
    assert gouda["coverage_bp"] == 5000
    assert gouda["substituted_dose_grams_x10000_per_100l"] == 500_000
    assert gouda["dose_mass_change_bp"] == 1111
    assert gouda["undosed_approved_swaps"] == ["swap-gouda-annatto"]
    assert coverage["brie-1"]["coverage_bp"] == 0
    assert report["recipes_fully_covered"] == ["wensleydale-1"]
    assert report["active_recipes_without_coverage"] == ["brie-1"]
    by_original = {row["original"]: row for row in report["by_original"]}  # type: ignore[union-attr]
    assert by_original["rennet"]["approved"] == 3
    assert by_original["rennet"]["median_approved_ratio_bp"] == 12_000
    assert by_original["rennet"]["heavier"] == 2
    assert by_original["salt"]["declined"] == 1
    assert by_original["salt"]["median_approved_ratio_bp"] == 9000
    assert by_original["starter_culture"]["proposed"] == 1
    assert by_original["starter_culture"]["median_approved_ratio_bp"] is None
    assert report["reused_substitutes"] == [
        {
            "substitute": "microbial_coagulant",
            "approved_swaps": 2,
            "recipes": ["cheddar-1", "gouda-1"],
            "originals": ["rennet"],
        }
    ]


def test_empty_report(seeded: SeedStore) -> None:
    report = substitution_economics_report(seeded)
    assert report["swaps"] == []
    assert report["coverage"] == []
    assert report["median_breakeven_price_ratio_bp"] is None
    assert report["highest_ratio_swap"] is None


def test_recipe_analytics_cli_smoke(cli_admin: Cli) -> None:
    recipes = cli_admin.group("recipes")
    assert recipes.json("substitution-economics")["approved_swaps"] == 0
    variance = recipes.json("costing-variance", "2026-06")
    assert variance["period"] == "2026-06"
    assert variance["recipes_recosted"] == 0
