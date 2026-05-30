"""Recipe costing variance: what moved, by how much, at what yield.

Per recipe, the latest struck costing in the period (published
or since superseded; drafts are proposals, reported apart) is
compared with the latest struck costing before the period.
Component deltas state their own movement (delta_bp against the
component) and their contribution to the total movement
(contribution_bp against the previous total), so a small line
doubling cannot masquerade as the driver of a flat total.

Gaps stated, not smoothed over: target_yield_bp has no history,
so previous and current cost per kilogram both divide by today's
target -- per-kilogram movement is cost-only. Achieved yield is
approached through verified trials dated on/before period end
(mean/median, current costing repriced at mean trial yield);
later trials are counted apart and no trial means None, never
the target dressed as evidence. A costing carries no milk
volume, so no money-weighted period impact is invented.
Staleness: published >180 days at period end (convention).
"""

from __future__ import annotations

from datetime import date
from typing import cast

from creamline.declarations import Record
from creamline.domain_recipes import COST_COMPONENTS, cost_per_kg_cents, costing_total
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    count_where,
    distribution,
    grouped_by,
    median_of,
    ordered_by,
    ratio_bp_or_none,
    records_by_code,
)
from creamline.units import period_bounds
from creamline.units import stored_int_field as _cents

STALE_AFTER_DAYS = 180
_STRUCK = ("published", "superseded")


_RECIPE_BASIS = {
    "cohort": "latest struck (published/superseded) costing per recipe "
    "costed in period vs latest struck before period; drafts apart",
    "per_kg": "previous and current both at today's target_yield_bp "
    "(no yield history on the recipe); movement is cost-only",
    "trial_yield": "verified trials dated on/before period end; "
    "None when a recipe has none, target never substituted",
    "volume": "costing carries no milk volume, so no money-weighted period impact is stated",
    "stale": f"published costing older than {STALE_AFTER_DAYS} days at period end",
}


def _component_rows(
    current: Record, previous: Record | None, current_total: int, previous_total: int | None
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for name, field in COST_COMPONENTS:
        now = _cents(current, field)
        before = _cents(previous, field) if previous is not None else None
        delta = now - before if before is not None else None
        rows.append(
            {
                "component": name,
                "current_cents": now,
                "previous_cents": before,
                "delta_cents": delta,
                "delta_bp": ratio_bp_or_none(delta, before or 0) if delta is not None else None,
                "contribution_bp": (
                    ratio_bp_or_none(delta, previous_total or 0) if delta is not None else None
                ),
                "current_share_bp": ratio_bp_or_none(now, current_total),
                "previous_share_bp": (
                    ratio_bp_or_none(before, previous_total or 0) if before is not None else None
                ),
            }
        )
    return rows


def _trial_yield(trials: list[Record], recipe_end: date) -> tuple[list[int], int]:
    """Verified trial yields up to period end, plus later count."""
    verified = [row for row in trials if row["status"] == "verified"]
    yields = [
        int(row["actual_yield_bp"] or 0)
        for row in verified
        if str(row["trial_on"]) <= recipe_end.isoformat()
    ]
    return yields, len(verified) - len(yields)


def _recipe_row(
    recipe: Record,
    current: Record,
    previous: Record | None,
    struck_in_period: int,
    trials: list[Record],
    recipe_end: date,
) -> dict[str, object]:
    target = int(recipe["target_yield_bp"] or 0)
    total = costing_total(current)
    previous_total = costing_total(previous) if previous is not None else None
    delta = total - previous_total if previous_total is not None else None
    components = _component_rows(current, previous, total, previous_total)
    movers = [row for row in components if row["delta_cents"] is not None]
    largest = max(movers, key=lambda row: abs(int(str(row["delta_cents"]))), default=None)
    per_kg = cost_per_kg_cents(total, target)
    previous_per_kg = (
        cost_per_kg_cents(previous_total, target) if previous_total is not None else None
    )
    yields, later = _trial_yield(trials, recipe_end)
    mean_yield = sum(yields) // len(yields) if yields else None
    at_trial = cost_per_kg_cents(total, mean_yield) if mean_yield else None
    return {
        "recipe": recipe["code"],
        "style": recipe["style"],
        "recipe_status": recipe["status"],
        "costing": current["code"],
        "costed_on": current["costed_on"],
        "costing_status": current["status"],
        "struck_in_period": struck_in_period,
        "previous_costing": previous["code"] if previous is not None else None,
        "previous_costed_on": previous["costed_on"] if previous is not None else None,
        "days_since_previous": (
            (
                date.fromisoformat(str(current["costed_on"]))
                - date.fromisoformat(str(previous["costed_on"]))
            ).days
            if previous is not None
            else None
        ),
        "components": components,
        "total_cents_per_100l": total,
        "previous_total_cents_per_100l": previous_total,
        "delta_cents_per_100l": delta,
        "delta_bp": ratio_bp_or_none(delta, previous_total or 0) if delta is not None else None,
        "direction": (
            "first" if delta is None else "up" if delta > 0 else "down" if delta < 0 else "flat"
        ),
        "largest_mover": largest["component"] if largest is not None else None,
        "largest_mover_delta_cents": largest["delta_cents"] if largest is not None else None,
        "target_yield_bp": target,
        "cost_per_kg_cents": per_kg,
        "previous_cost_per_kg_cents": previous_per_kg,
        "cost_per_kg_delta_cents": (
            per_kg - previous_per_kg if per_kg is not None and previous_per_kg is not None else None
        ),
        "verified_trials_to_period_end": len(yields),
        "verified_trials_after_period": later,
        "mean_trial_yield_bp": mean_yield,
        "median_trial_yield_bp": median_of(yields),
        "trial_yield_vs_target_bp": mean_yield - target if mean_yield is not None else None,
        "cost_per_kg_at_mean_trial_yield_cents": at_trial,
        "trial_yield_cost_gap_cents": (
            at_trial - per_kg if at_trial is not None and per_kg is not None else None
        ),
    }


def _draft_row(draft: Record, published: Record | None) -> dict[str, object]:
    total = costing_total(draft)
    base = costing_total(published) if published is not None else None
    delta = total - base if base is not None else None
    return {
        "code": draft["code"],
        "recipe": draft["recipe"],
        "costed_on": draft["costed_on"],
        "total_cents_per_100l": total,
        "published_total_cents_per_100l": base,
        "proposed_delta_cents": delta,
        "proposed_delta_bp": ratio_bp_or_none(delta, base or 0) if delta is not None else None,
    }


def _style_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    by_style = grouped_by(rows, "style")  # type: ignore[arg-type]
    styles: list[dict[str, object]] = []
    for style in sorted(by_style):
        group = by_style[style]
        per_kg = [
            int(str(r["cost_per_kg_cents"])) for r in group if r["cost_per_kg_cents"] is not None
        ]
        deltas = [int(str(row["delta_bp"])) for row in group if row["delta_bp"] is not None]
        styles.append(
            {
                "style": style,
                "recipes_recosted": len(group),
                "median_cost_per_kg_cents": median_of(per_kg),
                "median_delta_bp": median_of(deltas),
                "increases": count_where(group, "direction", "up"),
                "decreases": count_where(group, "direction", "down"),
            }
        )
    return styles


def costing_variance_report(store: Store, period: str) -> dict[str, object]:
    """Costing movement in a period, component by component."""
    recipe_start, recipe_end = period_bounds(period)
    recipes = records_by_code(store, "cheese_recipe")
    costings = store.all_records("recipe_costing")
    struck = ordered_by((row for row in costings if row["status"] in _STRUCK), "costed_on")
    struck_by_recipe = grouped_by(struck, "recipe")
    trials_by_recipe = grouped_by(store.all_records("recipe_trial"), "recipe")
    rows: list[dict[str, object]] = []
    for code in sorted(struck_by_recipe):
        history = struck_by_recipe[code]
        in_period = [
            row
            for row in history
            if recipe_start.isoformat() <= str(row["costed_on"]) <= recipe_end.isoformat()
        ]
        if not in_period or code not in recipes:
            continue
        before = [row for row in history if str(row["costed_on"]) < recipe_start.isoformat()]
        rows.append(
            _recipe_row(
                recipes[code],
                in_period[-1],
                before[-1] if before else None,
                len(in_period),
                trials_by_recipe.get(code, []),
                recipe_end,
            )
        )
    comparable = [row for row in rows if row["delta_bp"] is not None]
    previous_totals = sum(int(str(row["previous_total_cents_per_100l"])) for row in comparable)

    def _component_delta(name: str) -> int:
        total = 0
        for row in comparable:
            for comp in cast("list[dict[str, object]]", row["components"]):
                if comp["component"] == name:
                    total += int(str(comp["delta_cents"]))
        return total

    component_totals = [
        {
            "component": name,
            "delta_cents": _component_delta(name),
            "contribution_bp": ratio_bp_or_none(_component_delta(name), previous_totals),
        }
        for name, _field in COST_COMPONENTS
    ]
    published = [row for row in costings if row["status"] == "published"]
    published_by_recipe = {str(row["recipe"]): row for row in published}
    drafts = [
        _draft_row(row, published_by_recipe.get(str(row["recipe"])))
        for row in sorted(costings, key=lambda row: str(row["code"]))
        if row["status"] == "draft"
        and recipe_start.isoformat() <= str(row["costed_on"]) <= recipe_end.isoformat()
    ]
    stale = [
        {
            "code": row["code"],
            "recipe": row["recipe"],
            "costed_on": row["costed_on"],
            "age_days_at_period_end": (recipe_end - date.fromisoformat(str(row["costed_on"]))).days,
            "total_cents_per_100l": costing_total(row),
        }
        for row in sorted(published, key=lambda row: str(row["costed_on"]))
        if (recipe_end - date.fromisoformat(str(row["costed_on"]))).days > STALE_AFTER_DAYS
    ]
    unpriced_active = sorted(
        code
        for code, recipe in recipes.items()
        if recipe["status"] == "active" and code not in published_by_recipe
    )
    ranked = sorted(comparable, key=lambda row: int(str(row["delta_bp"])))
    recipe_sections: dict[str, object] = {
        "recipes": rows,
        "recipes_recosted": len(rows),
        "comparable_recipes": len(comparable),
        "first_costings": count_where(rows, "direction", "first"),
        "increases": count_where(rows, "direction", "up"),
        "decreases": count_where(rows, "direction", "down"),
        "flat": count_where(rows, "direction", "flat"),
        "delta_bp_distribution": distribution(int(str(row["delta_bp"])) for row in comparable),
        "component_totals": component_totals,
        "previous_totals_cents_per_100l": previous_totals,
        "biggest_increase": (
            {"recipe": ranked[-1]["recipe"], "delta_bp": ranked[-1]["delta_bp"]} if ranked else None
        ),
        "biggest_decrease": (
            {"recipe": ranked[0]["recipe"], "delta_bp": ranked[0]["delta_bp"]} if ranked else None
        ),
        "by_style": _style_rows(rows),
        "draft_costings_in_period": drafts,
        "stale_published_costings": stale,
        "stale_after_days": STALE_AFTER_DAYS,
        "active_recipes_without_published_costing": unpriced_active,
    }
    return analytics_report(period, _RECIPE_BASIS, recipe_sections)
