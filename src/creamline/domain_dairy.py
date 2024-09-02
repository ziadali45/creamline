"""Dairy domain rules: separation balance, churn yield, yoghurt set.

Cream plus skim reconciles exactly with the separator input.
Butter mass is bounded by the fat actually in the cream plus a
quarter moisture allowance, in exact integer arithmetic. Yoghurt
sets only inside its final-pH band.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store

YOGHURT_PH_MIN_MILLI = 4200
YOGHURT_PH_MAX_MILLI = 4700


def _cream_validate(store: Store, values: Record, existing: Record | None) -> None:
    total = int(values.get("cream_ml") or 0) + int(values.get("skim_ml") or 0)
    drawn = int(values.get("input_ml") or 0)
    if total != drawn:
        raise ValidationError(
            "separation_balance",
            f"cream plus skim is {total} ml, separator input was {drawn} ml",
        )


def max_butter_grams(cream: Record) -> int:
    """Fat in the cream plus one quarter moisture, exact grams.

    Cream millilitres are treated as grams (density near water);
    the bound is a guard against impossible yields, not a recipe.
    """
    fat_grams = int(cream["cream_ml"] or 0) * int(cream["fat_bp"] or 0) // 10000
    return fat_grams * 5 // 4


def _churn_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    cream = store.find("cream_batch", str(values.get("cream_batch")))
    if cream is None:
        return
    if cream["status"] != "separated":
        raise conflict(
            "cream_not_available",
            f"cream batch {cream['code']!r} is {cream['status']}, not separated",
        )
    butter = int(values.get("butter_grams") or 0)
    ceiling = max_butter_grams(cream)
    if butter > ceiling:
        raise conflict(
            "churn_yield_impossible",
            f"{butter} g butter from {cream['cream_ml']} ml cream at "
            f"{cream['fat_bp']} bp fat exceeds the {ceiling} g ceiling",
        )


def _churn_after_create(store: Store, record: Record, actor: str) -> None:
    store.adjust(
        "cream_batch",
        str(record["cream_batch"]),
        {"status": "churned"},
        actor,
        action="churned",
        detail=str(record["code"]),
    )


def _yoghurt_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "set":
        return
    ph = record.get("final_ph_milli")
    if ph is None or not YOGHURT_PH_MIN_MILLI <= int(ph) <= YOGHURT_PH_MAX_MILLI:
        raise conflict(
            "yoghurt_ph_band",
            f"yoghurt {record['code']!r} final pH {ph} milli outside "
            f"{YOGHURT_PH_MIN_MILLI}-{YOGHURT_PH_MAX_MILLI}; discard, do not pack",
        )


def churn_yield(store: Store, code: str) -> dict[str, object]:
    churn = store.get("butter_churn", code)
    cream = store.get("cream_batch", str(churn["cream_batch"]))
    ceiling = max_butter_grams(cream)
    butter = int(churn["butter_grams"] or 0)
    return {
        "churn": code,
        "cream_batch": cream["code"],
        "cream_ml": cream["cream_ml"],
        "fat_bp": cream["fat_bp"],
        "butter_grams": butter,
        "ceiling_grams": ceiling,
        "recovery_bp": ratio_bp(butter, ceiling) if ceiling else 0,
    }


def dairy_summary(store: Store) -> dict[str, object]:
    churns = store.all_records("butter_churn")
    whey: dict[str, int] = {}
    for row in store.all_records("whey_batch"):
        if row["status"] == "disposed":
            continue
        key = str(row["disposition"])
        whey[key] = whey.get(key, 0) + int(row["volume_ml"] or 0)
    return merged_summary(
        store,
        {
            "butter_grams_total": sum(int(row["butter_grams"] or 0) for row in churns),
            "churns": len(churns),
            "whey_ml_by_disposition": whey,
        },
        cream="cream_batch",
        yoghurt="yoghurt_batch",
    )


register("cream_batch", Hooks(validate=_cream_validate))
register(
    "butter_churn",
    Hooks(validate=_churn_validate, after_create=_churn_after_create),
)
register("yoghurt_batch", Hooks(before_transition=_yoghurt_before_transition))
