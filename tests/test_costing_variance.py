"""Costing variance: component movement, trial-yield repricing, gaps."""

from __future__ import annotations

from conftest import ADMIN, SeedStore, refuses_period
from test_recipes import seed_recipe
from test_recipes_depth import seed_costing, seed_trial

from creamline.domain_recipe_analytics import costing_variance_report


def _published(seeded: SeedStore, code: str, **fields: object) -> None:
    seed_costing(seeded, code, **fields)
    seeded.move("recipe_costing", code, "published", actor=ADMIN)


def _recosted_cheddar(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    _published(seeded, "cost-may", costed_on="2026-05-01")
    seed_costing(
        seeded,
        "cost-june",
        costed_on="2026-06-10",
        milk_cost_cents_per_100l=4620,
        ingredient_cost_cents_per_100l=330,
        packaging_cost_cents_per_100l=540,
    )
    seeded.move("recipe_costing", "cost-may", "superseded")
    seeded.move("recipe_costing", "cost-june", "published", actor=ADMIN)
    seed_costing(
        seeded,
        "cost-draft-july",
        costed_on="2026-06-20",
        milk_cost_cents_per_100l=5000,
        ingredient_cost_cents_per_100l=330,
        labour_cost_cents_per_100l=950,
        packaging_cost_cents_per_100l=540,
    )
    for code, on, actual in (
        ("trial-may", "2026-05-20", 1000),
        ("trial-june", "2026-06-05", 1020),
        ("trial-july", "2026-07-02", 1100),
    ):
        seed_trial(seeded, code, trial_on=on, actual_yield_bp=actual, sensory_score=84)
        seeded.move("recipe_trial", code, "verified", actor=ADMIN)
    seed_trial(seeded, "trial-open", trial_on="2026-06-01", actual_yield_bp=900)
    seeded.move("cheese_recipe", "cheddar-1", "active")


def _costing_variance_scenario(seeded: SeedStore) -> dict[str, object]:
    _recosted_cheddar(seeded)
    seed_recipe(seeded, "gouda-1", name="Young Gouda", style="gouda", target_yield_bp=1200)
    _published(
        seeded,
        "cost-gouda",
        recipe="gouda-1",
        costed_on="2026-06-03",
        milk_cost_cents_per_100l=3800,
        ingredient_cost_cents_per_100l=500,
        labour_cost_cents_per_100l=700,
        packaging_cost_cents_per_100l=500,
    )
    seeded.move("cheese_recipe", "gouda-1", "active")
    seed_recipe(
        seeded, "lancashire-1", name="Crumbly Lancashire", style="lancashire", target_yield_bp=1000
    )
    _published(
        seeded,
        "cost-lanc-apr",
        recipe="lancashire-1",
        costed_on="2026-04-15",
        milk_cost_cents_per_100l=4000,
        ingredient_cost_cents_per_100l=200,
        labour_cost_cents_per_100l=1000,
        packaging_cost_cents_per_100l=800,
    )
    seed_costing(
        seeded,
        "cost-lanc-june",
        recipe="lancashire-1",
        costed_on="2026-06-15",
        milk_cost_cents_per_100l=3800,
        ingredient_cost_cents_per_100l=200,
        labour_cost_cents_per_100l=900,
        packaging_cost_cents_per_100l=800,
    )
    seeded.move("recipe_costing", "cost-lanc-apr", "superseded")
    seeded.move("recipe_costing", "cost-lanc-june", "published", actor=ADMIN)
    seeded.move("cheese_recipe", "lancashire-1", "active")
    seed_recipe(seeded, "brie-1", name="Soft Brie", style="brie", target_yield_bp=900)
    _published(
        seeded,
        "cost-brie-old",
        recipe="brie-1",
        costed_on="2025-11-01",
        milk_cost_cents_per_100l=3000,
        ingredient_cost_cents_per_100l=400,
        labour_cost_cents_per_100l=800,
        packaging_cost_cents_per_100l=400,
    )
    seeded.move("cheese_recipe", "brie-1", "active")
    seed_recipe(seeded, "stilton-1", name="Blue Stilton", style="stilton", target_yield_bp=950)
    seeded.move("cheese_recipe", "stilton-1", "active")
    return costing_variance_report(seeded, "2026-06")


def test_component_movement_and_contributions(seeded: SeedStore) -> None:
    report = _costing_variance_scenario(seeded)
    rows = {row["recipe"]: row for row in report["recipes"]}  # type: ignore[union-attr]
    cheddar = rows["cheddar-1"]
    assert cheddar["total_cents_per_100l"] == 6390
    assert cheddar["previous_total_cents_per_100l"] == 6000
    assert cheddar["delta_cents_per_100l"] == 390
    assert cheddar["delta_bp"] == 650
    assert cheddar["direction"] == "up"
    assert cheddar["days_since_previous"] == 40
    assert cheddar["largest_mover"] == "milk"
    assert cheddar["largest_mover_delta_cents"] == 420
    parts = {part["component"]: part for part in cheddar["components"]}
    assert parts["milk"]["delta_bp"] == 1000
    assert parts["milk"]["contribution_bp"] == 700
    assert parts["milk"]["current_share_bp"] == 7230
    assert parts["milk"]["previous_share_bp"] == 7000
    assert parts["ingredient"]["delta_cents"] == 30
    assert parts["ingredient"]["contribution_bp"] == 50
    assert parts["labour"]["delta_cents"] == 0
    assert parts["packaging"]["delta_bp"] == -1000
    assert parts["packaging"]["contribution_bp"] == -100
    assert cheddar["cost_per_kg_cents"] == 608
    assert cheddar["previous_cost_per_kg_cents"] == 571
    assert cheddar["cost_per_kg_delta_cents"] == 37
    lancashire = rows["lancashire-1"]
    assert lancashire["delta_cents_per_100l"] == -300
    assert lancashire["delta_bp"] == -500
    assert lancashire["cost_per_kg_cents"] == 570
    assert lancashire["previous_cost_per_kg_cents"] == 600
    assert report["recipes_recosted"] == 3
    assert report["comparable_recipes"] == 2
    assert report["first_costings"] == 1
    assert (report["increases"], report["decreases"], report["flat"]) == (1, 1, 0)
    assert report["delta_bp_distribution"] == {
        "count": 2,
        "total": 150,
        "mean": 75,
        "median": 75,
        "min": -500,
        "max": 650,
    }
    assert report["previous_totals_cents_per_100l"] == 12_000
    totals = {row["component"]: row for row in report["component_totals"]}  # type: ignore[union-attr]
    assert totals["milk"] == {"component": "milk", "delta_cents": 220, "contribution_bp": 183}
    assert totals["ingredient"]["contribution_bp"] == 25
    assert totals["labour"]["delta_cents"] == -100
    assert totals["labour"]["contribution_bp"] == -83
    assert totals["packaging"]["contribution_bp"] == -50
    assert report["biggest_increase"] == {"recipe": "cheddar-1", "delta_bp": 650}
    assert report["biggest_decrease"] == {"recipe": "lancashire-1", "delta_bp": -500}
    styles = {row["style"]: row for row in report["by_style"]}  # type: ignore[union-attr]
    assert styles["gouda"]["median_cost_per_kg_cents"] == 458
    assert styles["gouda"]["median_delta_bp"] is None
    assert styles["cheddar"]["increases"] == 1


def test_first_costing_trial_yield_and_gaps(seeded: SeedStore) -> None:
    report = _costing_variance_scenario(seeded)
    rows = {row["recipe"]: row for row in report["recipes"]}  # type: ignore[union-attr]
    gouda = rows["gouda-1"]
    assert gouda["direction"] == "first"
    assert gouda["previous_costing"] is None
    assert gouda["delta_bp"] is None
    assert gouda["largest_mover"] is None
    assert gouda["mean_trial_yield_bp"] is None
    assert gouda["cost_per_kg_at_mean_trial_yield_cents"] is None
    assert gouda["components"][0]["previous_cents"] is None
    assert gouda["components"][0]["current_share_bp"] == 6909  # 3800/5500
    cheddar = rows["cheddar-1"]
    assert cheddar["verified_trials_to_period_end"] == 2
    assert cheddar["verified_trials_after_period"] == 1
    assert cheddar["mean_trial_yield_bp"] == 1010
    assert cheddar["median_trial_yield_bp"] == 1010
    assert cheddar["trial_yield_vs_target_bp"] == -40
    assert cheddar["cost_per_kg_at_mean_trial_yield_cents"] == 632
    assert cheddar["trial_yield_cost_gap_cents"] == 24
    drafts = report["draft_costings_in_period"]
    assert drafts == [
        {
            "code": "cost-draft-july",
            "recipe": "cheddar-1",
            "costed_on": "2026-06-20",
            "total_cents_per_100l": 6820,
            "published_total_cents_per_100l": 6390,
            "proposed_delta_cents": 430,
            "proposed_delta_bp": 673,
        }
    ]
    assert report["stale_published_costings"] == [
        {
            "code": "cost-brie-old",
            "recipe": "brie-1",
            "costed_on": "2025-11-01",
            "age_days_at_period_end": 241,
            "total_cents_per_100l": 4600,
        }
    ]
    assert report["active_recipes_without_published_costing"] == ["stilton-1"]
    assert "no milk volume" in report["basis"]["volume"]  # type: ignore[index]


def test_empty_period_and_invalid_period_refused(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    seeded.move("cheese_recipe", "cheddar-1", "active")
    report = costing_variance_report(seeded, "2026-06")
    assert report["recipes"] == []
    assert report["recipes_recosted"] == 0
    assert report["biggest_increase"] is None
    assert report["delta_bp_distribution"]["median"] is None  # type: ignore[index]
    assert report["active_recipes_without_published_costing"] == ["cheddar-1"]
    refuses_period(lambda: costing_variance_report(seeded, "2026-13"))
