"""Recipe reports: trial evidence, swaps, bands, cost per kilogram.

Cost per kilogram is the number a costing exists for: total
cents per 100 litres divided by expected cheese mass at target
yield. Trial readiness needs repeated verified makes, not one
good vat, and the parameter sheet names what is still unstated.
"""

from __future__ import annotations

from datetime import date

from creamline.domain_recipes_depth import PARAMETERS
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import ratio_bp

COST_FIELDS = (
    "milk_cost_cents_per_100l",
    "ingredient_cost_cents_per_100l",
    "labour_cost_cents_per_100l",
    "packaging_cost_cents_per_100l",
)


def trial_report(store: Store, recipe_code: str) -> dict[str, object]:
    """Trial yields and scores against the recipe target."""
    recipe = store.get("cheese_recipe", recipe_code)
    target = int(recipe["target_yield_bp"] or 0)
    trials = [
        row
        for row in store.all_records("recipe_trial", filters={"recipe": recipe_code})
        if row["status"] != "void"
    ]
    rows = []
    for row in trials:
        actual = int(row["actual_yield_bp"] or 0)
        rows.append(
            {
                **pick(row, "code", "trial_on", "milk_ml", "sensory_score", "outcome", "status"),
                "actual_yield_bp": actual,
                "variance_bp": actual - target,
                "yield_ratio_bp": ratio_bp(actual, target) if target else 0,
            }
        )
    rows.sort(key=lambda row: str(row["trial_on"]))
    verified = [row for row in rows if row["status"] == "verified"]
    mean_yield = (
        sum(int(str(row["actual_yield_bp"])) for row in verified) // len(verified)
        if verified
        else 0
    )
    mean_score = (
        sum(int(str(row["sensory_score"])) for row in verified) // len(verified) if verified else 0
    )
    return {
        "recipe": recipe_code,
        "style": recipe["style"],
        "target_yield_bp": target,
        "trials": rows,
        "trial_count": len(rows),
        "verified_trials": len(verified),
        "adopted_trials": sum(1 for row in rows if row["outcome"] == "adopted"),
        "mean_verified_yield_bp": mean_yield,
        "mean_verified_score": mean_score,
        "best_score": max((int(str(r["sensory_score"])) for r in rows), default=0),
        "ready_to_adopt": len(verified) >= 3
        and mean_score >= 75
        and mean_yield * 100 >= target * 95,
    }


def substitution_register(store: Store) -> dict[str, object]:
    """Approved ingredient swaps with exact dose ratios."""
    rows = [
        {
            **pick(row, "code", "recipe", "original", "substitute", "reason"),
            "ratio_bp": int(row["ratio_bp"] or 0),
            "grams_per_100g_original": int(row["ratio_bp"] or 0) // 100,
        }
        for row in store.all_records("ingredient_substitution", filters={"status": "approved"})
    ]
    rows.sort(key=lambda row: (str(row["recipe"]), str(row["original"])))
    return {
        "substitutions": rows,
        "approved_substitutions": len(rows),
        "recipes_covered": len({str(row["recipe"]) for row in rows}),
        "proposed_awaiting": len(
            store.all_records("ingredient_substitution", filters={"status": "proposed"})
        ),
    }


def parameter_sheet(store: Store, recipe_code: str) -> dict[str, object]:
    """Stated make parameters and the gaps in the sheet."""
    recipe = store.get("cheese_recipe", recipe_code)
    stated = {
        str(row["parameter"]): row
        for row in store.all_records(
            "make_parameter",
            filters={"recipe": recipe_code, "status": "recorded"},
        )
    }
    rows = []
    for name in PARAMETERS:
        row = stated.get(name)
        if row is None:
            continue
        low = int(row["minimum_value"] or 0)
        high = int(row["maximum_value"] or 0)
        rows.append(
            {
                **pick(row, "code", "parameter", "target_value", "unit"),
                "minimum_value": low,
                "maximum_value": high,
                "band_width": high - low,
            }
        )
    return {
        "recipe": recipe_code,
        "style": recipe["style"],
        "status": recipe["status"],
        "parameters": rows,
        "stated_count": len(rows),
        "missing_parameters": [name for name in PARAMETERS if name not in stated],
        "complete": len(rows) == len(PARAMETERS),
    }


def costing_report(store: Store) -> dict[str, object]:
    """Published costings as exact cost per kilogram of cheese."""
    recipes = {str(r["code"]): r for r in store.all_records("cheese_recipe")}
    rows = []
    for costing in store.all_records("recipe_costing", filters={"status": "published"}):
        recipe = recipes.get(str(costing["recipe"]))
        if recipe is None:
            continue
        total = sum(int(costing[field] or 0) for field in COST_FIELDS)
        yield_bp = int(recipe["target_yield_bp"] or 0)
        expected_grams = yield_bp * 10  # 100l milk at 1g/ml, yield applied
        rows.append(
            {
                **pick(costing, "code", "recipe", "costed_on"),
                "style": recipe["style"],
                "target_yield_bp": yield_bp,
                "total_cents_per_100l": total,
                "milk_share_bp": ratio_bp(int(costing["milk_cost_cents_per_100l"] or 0), total)
                if total
                else 0,
                "expected_cheese_grams_per_100l": expected_grams,
                "cost_per_kg_cents": total * 1000 // expected_grams if expected_grams else None,
            }
        )
    rows.sort(key=lambda row: (str(row["style"]), str(row["recipe"])))
    priced = [row for row in rows if row["cost_per_kg_cents"] is not None]
    cheapest = min(priced, key=lambda row: int(str(row["cost_per_kg_cents"])), default=None)
    return {
        "costings": rows,
        "published_costings": len(rows),
        "styles_costed": len({str(row["style"]) for row in rows}),
        "cheapest_recipe": cheapest["recipe"] if cheapest else None,
        "cheapest_cost_per_kg_cents": (cheapest["cost_per_kg_cents"] if cheapest else None),
        "draft_costings": len(store.all_records("recipe_costing", filters={"status": "draft"})),
    }


def change_register(store: Store, today: date) -> dict[str, object]:
    """Recipe change requests by state, risk, and age."""
    requests = store.all_records("recipe_change_request")
    pending = []
    for row in requests:
        if row["status"] not in ("submitted", "approved"):
            continue
        requested = date.fromisoformat(str(row["requested_on"]))
        pending.append(
            {
                **pick(row, "code", "recipe", "requested_on", "change_summary", "risk", "status"),
                "age_days": (today - requested).days,
                "needs_trial": row["risk"] == "high"
                and not [
                    trial
                    for trial in store.all_records(
                        "recipe_trial",
                        filters={"recipe": row["recipe"], "status": "verified"},
                    )
                    if trial["outcome"] in ("adopted", "promising")
                ],
            }
        )
    pending.sort(key=lambda row: (str(row["requested_on"]), str(row["code"])))
    counts = {
        status: sum(1 for row in requests if row["status"] == status)
        for status in ("submitted", "approved", "declined", "implemented")
    }
    return {
        "as_of": today.isoformat(),
        "pending": pending,
        **counts,
        "high_risk_pending": sum(1 for row in pending if row["risk"] == "high"),
        "blocked_on_trial": sum(1 for row in pending if row["needs_trial"]),
        "oldest_age_days": max((int(str(row["age_days"])) for row in pending), default=0),
    }
