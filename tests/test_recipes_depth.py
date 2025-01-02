"""Recipes depth: trials, swaps, bands, costings, controlled change."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seeder
from test_recipes import seed_recipe

from creamline.domain_recipes_reports import (
    change_register,
    costing_report,
    parameter_sheet,
    substitution_register,
    trial_report,
)

seed_trial = seeder(
    "recipe_trial",
    {
        "recipe": "cheddar-1",
        "trial_on": "2026-06-02",
        "milk_ml": 200_000,
        "actual_yield_bp": 1000,
        "sensory_score": 80,
        "outcome": "promising",
        "notes": "clean acid, slightly open texture",
    },
    code="trial-1",
)
seed_swap = seeder(
    "ingredient_substitution",
    {
        "recipe": "cheddar-1",
        "original": "rennet",
        "substitute": "microbial coagulant",
        "ratio_bp": 15_000,
        "reason": "calf rennet shortage cover",
    },
    code="swap-1",
)
seed_parameter = seeder(
    "make_parameter",
    {
        "recipe": "cheddar-1",
        "parameter": "cook_temperature",
        "target_value": 38_500,
        "minimum_value": 38_000,
        "maximum_value": 39_000,
        "unit": "milli-degrees C",
    },
    code="param-cook",
)
seed_costing = seeder(
    "recipe_costing",
    {
        "recipe": "cheddar-1",
        "costed_on": "2026-06-01",
        "milk_cost_cents_per_100l": 4200,
        "ingredient_cost_cents_per_100l": 300,
        "labour_cost_cents_per_100l": 900,
        "packaging_cost_cents_per_100l": 600,
    },
    code="cost-1",
)
seed_change = seeder(
    "recipe_change_request",
    {
        "recipe": "cheddar-1",
        "requested_on": "2026-06-05",
        "change_summary": "raise cook temperature by half a degree",
        "rationale": "three trials drained wet at the current band",
        "risk": "high",
    },
    code="change-1",
)


def test_trials_measure_yield_and_gate_adoption(seeded: SeedStore) -> None:
    seed_recipe(seeded)  # target yield 1050 bp
    with refuses("trial_adoption_score"):
        seed_trial(seeded, "trial-weak", outcome="adopted", sensory_score=62)
    seed_trial(seeded)
    seed_trial(seeded, "trial-2", trial_on="2026-06-09", actual_yield_bp=1050, sensory_score=85)
    seed_trial(
        seeded,
        "trial-3",
        trial_on="2026-06-16",
        actual_yield_bp=1100,
        sensory_score=90,
        outcome="adopted",
    )
    for code in ("trial-1", "trial-2", "trial-3"):
        seeded.move("recipe_trial", code, "verified", actor=ADMIN)
    report = trial_report(seeded, "cheddar-1")
    assert report["target_yield_bp"] == 1050
    assert report["verified_trials"] == 3
    assert report["mean_verified_yield_bp"] == 1050
    assert report["mean_verified_score"] == 85
    assert report["best_score"] == 90
    assert report["adopted_trials"] == 1
    assert report["ready_to_adopt"] is True
    variances = [row["variance_bp"] for row in report["trials"]]  # type: ignore[union-attr]
    assert variances == [-50, 0, 50]
    seed_trial(
        seeded,
        "trial-void",
        trial_on="2026-06-20",
        actual_yield_bp=700,
        sensory_score=40,
        outcome="rejected",
    )
    seeded.move("recipe_trial", "trial-void", "void")
    assert trial_report(seeded, "cheddar-1")["trial_count"] == 3


def test_substitution_one_approved_per_ingredient(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    with refuses("substitution_same_ingredient"):
        seed_swap(seeded, "swap-same", substitute="rennet")
    seed_swap(seeded)
    seeded.move("ingredient_substitution", "swap-1", "approved", actor=ADMIN)
    seed_swap(seeded, "swap-2", substitute="vegetable coagulant", ratio_bp=12_000)
    with refuses("substitution_already_approved"):
        seeded.move("ingredient_substitution", "swap-2", "approved", actor=ADMIN)
    register = substitution_register(seeded)
    assert register["approved_substitutions"] == 1
    assert register["proposed_awaiting"] == 1
    row = register["substitutions"][0]  # type: ignore[index]
    assert row["grams_per_100g_original"] == 150
    seeded.move("ingredient_substitution", "swap-1", "retired")
    seeded.move("ingredient_substitution", "swap-2", "approved", actor=ADMIN)
    assert substitution_register(seeded)["substitutions"][0]["code"] == "swap-2"  # type: ignore[index]


def test_parameter_bands_and_sheet_gaps(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    with refuses("parameter_target_outside_band"):
        seed_parameter(seeded, "param-hot", target_value=39_500)
    with refuses("parameter_band_empty"):
        seed_parameter(
            seeded, "param-flat", minimum_value=39_000, maximum_value=39_000, target_value=39_000
        )
    seed_parameter(seeded)
    with refuses("parameter_already_stated"):
        seed_parameter(seeded, "param-cook-2", target_value=38_700)
    seed_parameter(
        seeded,
        "param-ph",
        parameter="drain_ph",
        target_value=630,
        minimum_value=610,
        maximum_value=650,
        unit="pH x100",
    )
    sheet = parameter_sheet(seeded, "cheddar-1")
    assert sheet["stated_count"] == 2
    assert sheet["complete"] is False
    assert "cut_size" in sheet["missing_parameters"]  # type: ignore[operator]
    assert "cook_temperature" not in sheet["missing_parameters"]  # type: ignore[operator]
    cook = sheet["parameters"][0]  # type: ignore[index]
    assert cook["band_width"] == 1000
    seeded.move("cheese_recipe", "cheddar-1", "active")
    with refuses("recipe_not_draft"):
        seed_parameter(
            seeded,
            "param-press",
            parameter="press_weight",
            target_value=500,
            minimum_value=400,
            maximum_value=600,
            unit="grams per cm2",
        )


def test_costing_published_once_and_priced_per_kg(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    with refuses("costing_total_zero"):
        seed_costing(
            seeded,
            "cost-zero",
            milk_cost_cents_per_100l=0,
            ingredient_cost_cents_per_100l=0,
            labour_cost_cents_per_100l=0,
            packaging_cost_cents_per_100l=0,
        )
    seed_costing(seeded)
    seeded.move("recipe_costing", "cost-1", "published", actor=ADMIN)
    seed_costing(seeded, "cost-2", costed_on="2026-07-01", milk_cost_cents_per_100l=4500)
    with refuses("costing_already_published"):
        seeded.move("recipe_costing", "cost-2", "published", actor=ADMIN)
    report = costing_report(seeded)
    assert report["published_costings"] == 1
    assert report["draft_costings"] == 1
    row = report["costings"][0]  # type: ignore[index]
    assert row["total_cents_per_100l"] == 6000
    assert row["expected_cheese_grams_per_100l"] == 10_500
    assert row["cost_per_kg_cents"] == 571  # 6000c over 10.5kg, floored
    assert row["milk_share_bp"] == 7000
    assert report["cheapest_recipe"] == "cheddar-1"
    seeded.move("recipe_costing", "cost-1", "superseded")
    seeded.move("recipe_costing", "cost-2", "published", actor=ADMIN)
    repriced = costing_report(seeded)
    assert repriced["costings"][0]["total_cents_per_100l"] == 6300  # type: ignore[index]
    assert repriced["costings"][0]["cost_per_kg_cents"] == 600  # type: ignore[index]


def test_high_risk_change_needs_verified_trial(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    with refuses("change_recipe_not_active"):
        seed_change(seeded)
    seeded.move("cheese_recipe", "cheddar-1", "active")
    seed_change(seeded)
    seed_change(
        seeded,
        "change-low",
        risk="low",
        change_summary="note the brine supplier on the sheet",
        rationale="traceability audit finding",
    )
    register = change_register(seeded, date(2026, 6, 20))
    assert register["submitted"] == 2
    assert register["high_risk_pending"] == 1
    assert register["blocked_on_trial"] == 1
    assert register["oldest_age_days"] == 15
    seeded.move("recipe_change_request", "change-1", "approved", actor=ADMIN)
    with refuses("change_needs_verified_trial"):
        seeded.move("recipe_change_request", "change-1", "implemented", actor=ADMIN)
    seed_trial(seeded)
    seeded.move("recipe_trial", "trial-1", "verified", actor=ADMIN)
    assert change_register(seeded, date(2026, 6, 20))["blocked_on_trial"] == 0
    seeded.move("recipe_change_request", "change-1", "implemented", actor=ADMIN)
    seeded.move("recipe_change_request", "change-low", "approved", actor=ADMIN)
    seeded.move("recipe_change_request", "change-low", "implemented", actor=ADMIN)
    final = change_register(seeded, date(2026, 6, 20))
    assert final["implemented"] == 2
    assert final["pending"] == []


def test_recipes_depth_cli(cli_admin: Cli) -> None:
    recipes = cli_admin.group("recipes")
    recipes.ok(
        "cheese-recipe",
        "add",
        "--code",
        "cheddar-1",
        "--name",
        "Farmhouse Cheddar",
        "--style",
        "cheddar",
        "--target-yield-bp",
        "1050",
        actor=MAKER,
    )
    recipes.ok(
        "make-parameter",
        "add",
        "--code",
        "param-cook",
        "--recipe",
        "cheddar-1",
        "--parameter",
        "cook_temperature",
        "--target-value",
        "38500",
        "--minimum-value",
        "38000",
        "--maximum-value",
        "39000",
        "--unit",
        "milli-degrees C",
    )
    sheet = recipes.json("parameter-sheet", "cheddar-1")
    assert sheet["stated_count"] == 1
    assert sheet["complete"] is False
    recipes.ok(
        "recipe-trial",
        "add",
        "--code",
        "trial-1",
        "--recipe",
        "cheddar-1",
        "--trial-on",
        "2026-06-02",
        "--milk-ml",
        "200000",
        "--actual-yield-bp",
        "1040",
        "--sensory-score",
        "82",
        "--outcome",
        "promising",
        actor=MAKER,
    )
    recipes.ok("recipe-trial", "transition", "trial-1", "verified")
    report = recipes.json("trial-report", "cheddar-1")
    assert report["verified_trials"] == 1
    assert report["trials"][0]["variance_bp"] == -10
    assert recipes.json("substitutions")["approved_substitutions"] == 0
    assert recipes.json("costing-report")["published_costings"] == 0
    assert recipes.json("change-register", "--on", "2026-06-20")["submitted"] == 0
