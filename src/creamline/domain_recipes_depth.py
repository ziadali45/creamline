"""Trial gates, approved swaps, parameter bands, controlled changes.

A formulation changes through evidence: trials scored against
target yield, substitutions approved one per ingredient, make
parameters stated with tolerance bands, costings published one
at a time, and high-risk changes to an active recipe blocked
until a verified trial backs them.
"""

from __future__ import annotations

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store

PARAMETERS = (
    "cook_temperature",
    "cut_size",
    "drain_ph",
    "press_weight",
    "press_minutes",
    "brine_hours",
    "stretch_temperature",
)


def _live_recipe(store: Store, values: dict[str, Value]) -> Record:
    recipe = store.get("cheese_recipe", str(values.get("recipe")))
    if recipe["status"] == "retired":
        raise conflict(
            "recipe_retired",
            f"recipe {recipe['code']!r} is retired; its record is closed",
        )
    return recipe


def _trial_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    _live_recipe(store, values)
    if values.get("outcome") == "adopted" and int(values.get("sensory_score") or 0) < 70:
        raise ValidationError(
            "trial_adoption_score",
            "an adopted trial needs a sensory score of at least 70; "
            f"this panel gave {values.get('sensory_score')}",
        )


def _substitution_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    _live_recipe(store, values)
    substitute = str(values.get("substitute") or "").strip().lower().replace(" ", "_")
    if substitute == str(values.get("original")):
        raise ValidationError(
            "substitution_same_ingredient",
            "the substitute is the original ingredient; nothing is swapped",
        )
    if values.get("status") != "approved":
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "ingredient_substitution",
            filters={
                "recipe": values.get("recipe"),
                "original": values.get("original"),
                "status": "approved",
            },
        )
        if str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "substitution_already_approved",
            f"{rivals[0]['code']!r} already approves a swap for "
            f"{values.get('original')} in {values.get('recipe')}",
        )


def _substitution_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "approved":
        _substitution_validate(store, {**record, "status": "approved"}, record)


def _parameter_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    recipe = _live_recipe(store, values)
    require_status(recipe, "draft", "recipe_not_draft", "parameters change only while draft")
    low = int(values.get("minimum_value") or 0)
    target = int(values.get("target_value") or 0)
    high = int(values.get("maximum_value") or 0)
    if low >= high:
        raise ValidationError(
            "parameter_band_empty",
            f"parameter band {low}..{high} has no width",
        )
    if not low <= target <= high:
        raise ValidationError(
            "parameter_target_outside_band",
            f"target {target} sits outside its own band {low}..{high}",
        )
    if values.get("status") not in (None, "recorded"):
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "make_parameter",
            filters={
                "recipe": values.get("recipe"),
                "parameter": values.get("parameter"),
                "status": "recorded",
            },
        )
        if str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "parameter_already_stated",
            f"{values.get('recipe')} already states {values.get('parameter')} "
            f"as {rivals[0]['code']!r}; void it to revise",
        )


def _costing_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    _live_recipe(store, values)
    total = sum(
        int(values.get(field) or 0)
        for field in (
            "milk_cost_cents_per_100l",
            "ingredient_cost_cents_per_100l",
            "labour_cost_cents_per_100l",
            "packaging_cost_cents_per_100l",
        )
    )
    if total <= 0:
        raise ValidationError(
            "costing_total_zero",
            "a costing whose every line is zero prices cheese at nothing",
        )
    if values.get("status") != "published":
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "recipe_costing",
            filters={"recipe": values.get("recipe"), "status": "published"},
        )
        if str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "costing_already_published",
            f"costing {rivals[0]['code']!r} is already published for "
            f"{values.get('recipe')}; supersede it first",
        )


def _costing_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "published":
        _costing_validate(store, {**record, "status": "published"}, record)


def _change_validate_create(store: Store, values: dict[str, Value]) -> None:
    recipe = store.get("cheese_recipe", str(values.get("recipe")))
    require_status(
        recipe,
        "active",
        "change_recipe_not_active",
        "change requests govern active formulations; draft recipes just edit",
    )


def _change_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "implemented" or record["risk"] != "high":
        return
    verified = store.all_records(
        "recipe_trial",
        filters={"recipe": record["recipe"], "status": "verified"},
    )
    backing = [row for row in verified if row["outcome"] in ("adopted", "promising")]
    if not backing:
        raise conflict(
            "change_needs_verified_trial",
            f"high-risk change {record['code']!r} has no verified "
            "promising or adopted trial behind it",
        )


register("recipe_trial", validate=_trial_validate)
register(
    "ingredient_substitution",
    validate=_substitution_validate,
    before_transition=_substitution_transition,
)
register("make_parameter", validate=_parameter_validate)
register(
    "recipe_costing",
    validate=_costing_validate,
    before_transition=_costing_transition,
)
register(
    "recipe_change_request",
    validate_create=_change_validate_create,
    before_transition=_change_transition,
)
