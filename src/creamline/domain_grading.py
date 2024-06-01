"""Grading domain rules: score bands, yield exactness, cut mass.

The grade is derived from the three scores, never chosen freely:
the recorded grade must equal the band the average falls in, and a
mismatch refusal names the expected grade. Yield records must
reconcile mass and, when a yield is stated, match the exact ratio.
Cuts cannot produce more saleable-plus-waste mass than the wheel
holds.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.units import ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store

GRADE_BANDS = ((85, "premium"), (70, "first"), (50, "second"))


def expected_grade(appearance: int, texture: int, flavour: int) -> tuple[str, int]:
    """Grade band and exact average (scores summed, compared x3)."""
    total = appearance + texture + flavour
    for threshold, grade in GRADE_BANDS:
        if total >= threshold * 3:
            return grade, total
    return "reject", total


def _assessment_validate(store: Store, values: Record, existing: Record | None) -> None:
    grade, total = expected_grade(
        int(values.get("appearance_score") or 0),
        int(values.get("texture_score") or 0),
        int(values.get("flavour_score") or 0),
    )
    if values.get("grade") != grade:
        raise ValidationError(
            "grade_band_mismatch",
            f"scores sum {total} (average {total / 3:.1f}) is grade {grade!r}, "
            f"not {values.get('grade')!r}",
        )


def _yield_validate(store: Store, values: Record, existing: Record | None) -> None:
    milk = int(values.get("milk_volume_ml") or 0)
    cheese = int(values.get("cheese_grams") or 0)
    whey = int(values.get("whey_ml") or 0)
    if cheese + whey > milk:
        raise ValidationError(
            "mass_balance",
            f"cheese {cheese} g plus whey {whey} ml exceeds milk in {milk} ml",
        )
    stated = int(values.get("yield_bp") or 0)
    if stated and milk:
        exact = ratio_bp(cheese, milk)
        if abs(stated - exact) > 1:
            raise ValidationError(
                "yield_mismatch",
                f"stated yield {stated} bp does not match exact {exact} bp "
                f"({cheese} g from {milk} ml)",
            )


def _cut_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    wheel = store.find("cheese_wheel", str(values.get("wheel")))
    if wheel is None:
        return
    held = int(wheel["current_weight_grams"] or 0) or int(wheel["weight_grams"] or 0)
    produced = int(values.get("total_grams") or 0) + int(values.get("waste_grams") or 0)
    if produced > held:
        raise conflict(
            "cut_exceeds_wheel",
            f"cut produces {produced} g from wheel {values.get('wheel')!r} holding {held} g",
        )


def grading_summary(store: Store) -> dict[str, object]:
    assessments = store.all_records("grade_assessment", filters={"status": "verified"})
    by_grade: dict[str, int] = {}
    for row in assessments:
        by_grade[str(row["grade"])] = by_grade.get(str(row["grade"]), 0) + 1
    yields = store.all_records("yield_record", filters={"status": "verified"})
    milk = sum(int(row["milk_volume_ml"] or 0) for row in yields)
    cheese = sum(int(row["cheese_grams"] or 0) for row in yields)
    tastings = store.all_records("sample_tasting")
    return {
        "verified_assessments": len(assessments),
        "by_grade": by_grade,
        "verified_yield_records": len(yields),
        "overall_yield_bp": ratio_bp(cheese, milk) if milk else 0,
        "tastings": len(tastings),
        "average_tasting_score_x100": (
            sum(int(row["score"] or 0) for row in tastings) * 100 // len(tastings)
            if tastings
            else 0
        ),
    }


register("grade_assessment", Hooks(validate=_assessment_validate))
register("yield_record", Hooks(validate=_yield_validate))
register("wheel_cut", Hooks(validate=_cut_validate))
