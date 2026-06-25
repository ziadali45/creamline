"""Grading outcomes: score margins, grade migration, cuts, yield.

Verified assessments dated in the period are the cohort; drafts and
voids apart. Score sums (0-300) carry every margin, band distance
exact: premium floors at 255, first 210, second 150. Migration pairs
each wheel's latest verified assessment before the period with its
latest inside it; cuts, tastings and yields are period activity on
their own dates. Gaps: no entity prices a grade (price realisation
None), assessments name no assessor (consistency None), current
wheel weight may postdate a cut (over-held gross flagged).
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    latest_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sorted_counts,
)
from creamline.units import date_of, period_bounds, ratio_bp

_ASPECTS = ("appearance_score", "texture_score", "flavour_score")
_FLOOR_SUM = {"premium": 255, "first": 210, "second": 150, "reject": 0}
_NEXT_SUM: dict[str, int | None] = {"premium": None, "first": 255, "second": 210, "reject": 150}
_RANK = {"reject": 0, "second": 1, "first": 2, "premium": 3}
_GRADING_BASIS = {
    "cohort": "verified grade_assessment rows assessed in period; draft/void apart",
    "score_sum": "appearance+texture+flavour, 0-300; band floors 255/210/150",
    "migration": "latest verified before period vs latest verified inside, per wheel",
    "cuts_tastings_yields": "recorded/verified rows dated in period, own dates",
    "gaps_none": "price realisation (no per-grade price) and assessor consistency (unnamed)",
}


def _score_sum(row: Record) -> int:
    return sum(int(row[aspect] or 0) for aspect in _ASPECTS)


def _weakest(row: Record) -> str:
    return min(_ASPECTS, key=lambda aspect: int(row[aspect] or 0)).removesuffix("_score")


def _style_cells(rows: list[Record], wheels: dict[str, Record]) -> dict[str, dict[str, object]]:
    def style_of(row: Record) -> str:
        wheel = wheels.get(str(row["wheel"]))
        return str(wheel["style"]) if wheel and wheel["style"] else "unstated"

    grading_cells: dict[str, dict[str, object]] = {}
    for style, group in sorted(grouped_by(rows, style_of).items()):
        grades = count_by(group, "grade")
        top = grades.get("premium", 0) + grades.get("first", 0)
        grading_cells[style] = {
            "assessments": len(group),
            "mean_score_sum": sum(_score_sum(row) for row in group) // len(group),
            "premium_or_first_bp": ratio_bp(top, len(group)),
            "reject_bp": ratio_bp_or_none(grades.get("reject", 0), len(group)),
        }
    return grading_cells


def _scores(rows: list[Record], wheels: dict[str, Record]) -> dict[str, object]:
    sums = [_score_sum(row) for row in rows]
    margins = [total - _FLOOR_SUM[str(row["grade"])] for row, total in zip(rows, sums, strict=True)]
    gaps = [
        int(_NEXT_SUM[str(row["grade"])] or 0) - total
        for row, total in zip(rows, sums, strict=True)
        if _NEXT_SUM[str(row["grade"])] is not None
    ]
    near = sorted(
        str(row["code"])
        for row, total in zip(rows, sums, strict=True)
        if _NEXT_SUM[str(row["grade"])] is not None
        and int(_NEXT_SUM[str(row["grade"])] or 0) - total <= 6
    )
    spreads = [
        max(int(row[a] or 0) for a in _ASPECTS) - min(int(row[a] or 0) for a in _ASPECTS)
        for row in rows
    ]
    ages: list[int] = []
    underage: list[str] = []
    for row in rows:
        wheel = wheels.get(str(row["wheel"]))
        assessed, made = date_of(row["assessed_on"]), date_of(wheel["made_on"]) if wheel else None
        if wheel is None or assessed is None or made is None:
            continue
        age = (assessed - made).days
        ages.append(age)
        if age < int(wheel["min_age_days"] or 0):
            underage.append(str(row["code"]))
    return {
        "score_sum": distribution(sums),
        "by_aspect": {
            aspect.removesuffix("_score"): distribution(int(row[aspect] or 0) for row in rows)
            for aspect in _ASPECTS
        },
        "aspect_spread": distribution(spreads),
        "weakest_aspect": dict(
            sorted(count_by([{"w": _weakest(row)} for row in rows], "w").items())
        ),
        "margin_above_band_floor": distribution(margins),
        "points_to_next_band": distribution(gaps),
        "near_next_band_within_6": near,
        "age_at_assessment_days": distribution(ages),
        "assessed_before_min_age": sorted(underage),
        "by_style": _style_cells(rows, wheels),
    }


def _migration(store: Store, period: str, rows: list[Record]) -> dict[str, object]:
    grading_start, _end = period_bounds(period)
    verified = [
        row
        for row in store.all_records("grade_assessment")
        if row["status"] == "verified" and str(row["assessed_on"]) < grading_start.isoformat()
    ]
    prior = latest_by(verified, "wheel", "assessed_on", "code")
    current = latest_by(rows, "wheel", "assessed_on", "code")
    pairs = [(prior[wheel], current[wheel]) for wheel in sorted(current) if wheel in prior]
    moves = {"improved": 0, "held": 0, "fell": 0}
    matrix: dict[str, int] = {}
    for before, after in pairs:
        step = _RANK[str(after["grade"])] - _RANK[str(before["grade"])]
        moves["improved" if step > 0 else "fell" if step < 0 else "held"] += 1
        key = f"{before['grade']}->{after['grade']}"
        matrix[key] = matrix.get(key, 0) + 1
    repeat = grouped_by(rows, "wheel")
    return {
        "wheels_reassessed": len(pairs),
        "moves": moves,
        "matrix": dict(sorted(matrix.items())),
        "score_sum_delta": distribution(_score_sum(a) - _score_sum(b) for b, a in pairs),
        "wheels_assessed_twice_in_period": sorted(
            wheel for wheel, group in repeat.items() if len(group) > 1
        ),
        "first_assessment_wheels": sorted(wheel for wheel in current if wheel not in prior),
    }


def _unassessed(store: Store, period: str) -> dict[str, object]:
    _grading_start, grading_end = period_bounds(period)
    graded = {
        str(row["wheel"])
        for row in store.all_records("grade_assessment")
        if row["status"] == "verified" and str(row["assessed_on"]) <= grading_end.isoformat()
    }
    waiting = []
    for wheel in store.all_records("cheese_wheel"):
        made = date_of(wheel["made_on"])
        if (
            wheel["status"] in ("aging", "ready")
            and made
            and made <= grading_end
            and str(wheel["code"]) not in graded
        ):
            waiting.append((str(wheel["code"]), (grading_end - made).days, str(wheel["status"])))
    waiting.sort(key=lambda item: (-item[1], item[0]))
    return {
        "count": len(waiting),
        "by_status": sorted_counts([{"s": w[2]} for w in waiting], "s"),
        "age_at_period_end_days": distribution(age for _code, age, _status in waiting),
        "oldest_first": [code for code, _age, _status in waiting],
    }


def _cuts(store: Store, period: str, wheels: dict[str, Record]) -> dict[str, object]:
    rows = period_rows(store, "wheel_cut", "cut_on", period, only_statuses=("recorded",))
    saleable = sum(int(row["total_grams"] or 0) for row in rows)
    waste = sum(int(row["waste_grams"] or 0) for row in rows)
    pieces = sum(int(row["pieces"] or 0) for row in rows)
    capture: list[int] = []
    over_held: list[str] = []
    for row in rows:
        wheel = wheels.get(str(row["wheel"]))
        held = (
            int(wheel["current_weight_grams"] or 0) or int(wheel["weight_grams"] or 0)
            if wheel
            else 0
        )
        gross = int(row["total_grams"] or 0) + int(row["waste_grams"] or 0)
        if held:
            capture.append(ratio_bp(gross, held))
            if gross > held:
                over_held.append(str(row["code"]))
    return {
        "cuts": len(rows),
        "wheels_cut": distinct_of(rows, "wheel"),
        "pieces": pieces,
        "saleable_grams": saleable,
        "waste_grams": waste,
        "waste_bp_of_gross": ratio_bp_or_none(waste, saleable + waste),
        "mean_piece_grams": saleable // pieces if pieces else None,
        "gross_capture_of_held_bp": distribution(capture),
        "gross_now_over_held": sorted(over_held),
    }


def _tastings(store: Store, period: str, rows: list[Record]) -> dict[str, object]:
    tastings = period_rows(
        store, "sample_tasting", "tasted_on", period, only_statuses=("recorded",)
    )
    by_taster = {
        taster: {
            "tastings": len(group),
            "mean_score": sum(int(row["score"] or 0) for row in group) // len(group),
            "min_score": min(int(row["score"] or 0) for row in group),
        }
        for taster, group in sorted(grouped_by(tastings, "taster").items())
    }
    latest_tasting = latest_by(tastings, "wheel", "tasted_on", "code")
    latest_grade = latest_by(rows, "wheel", "assessed_on", "code")
    gaps = [
        int(latest_tasting[wheel]["score"] or 0) * 3 - _score_sum(latest_grade[wheel])
        for wheel in sorted(latest_grade)
        if wheel in latest_tasting
    ]
    defects = sum(1 for row in tastings if row["defects"])
    return {
        "tastings": len(tastings),
        "score": distribution(int(row["score"] or 0) for row in tastings),
        "by_taster": by_taster,
        "defects_stated": defects,
        "defects_stated_bp": ratio_bp_or_none(defects, len(tastings)),
        "wheels_with_tasting_and_grade": len(gaps),
        "tasting_x3_minus_grade_sum": distribution(gaps),
    }


def _yields(store: Store, period: str) -> dict[str, object]:
    rows = period_rows(store, "yield_record", "recorded_on", period, only_statuses=("verified",))
    milk = sum(int(row["milk_volume_ml"] or 0) for row in rows)
    cheese = sum(int(row["cheese_grams"] or 0) for row in rows)
    whey = sum(int(row["whey_ml"] or 0) for row in rows)
    per_record = [
        (str(row["code"]), ratio_bp(int(row["cheese_grams"] or 0), int(row["milk_volume_ml"] or 1)))
        for row in rows
    ]
    stated = [
        int(row["yield_bp"] or 0) - exact
        for row, (_code, exact) in zip(rows, per_record, strict=True)
        if int(row["yield_bp"] or 0)
    ]
    batches = grouped_by(rows, "batch")
    return {
        "records": len(rows),
        "batches": len(batches),
        "batches_with_repeat_records": sorted(b for b, group in batches.items() if len(group) > 1),
        "milk_ml": milk,
        "cheese_grams": cheese,
        "whey_ml": whey,
        "weighted_yield_bp": ratio_bp_or_none(cheese, milk),
        "whey_share_bp": ratio_bp_or_none(whey, milk),
        "unaccounted_ml": milk - cheese - whey,
        "unaccounted_bp": ratio_bp_or_none(milk - cheese - whey, milk),
        "per_record_yield_bp": distribution(exact for _code, exact in per_record),
        "best_record": max(per_record, key=lambda item: item[1])[0] if per_record else None,
        "worst_record": min(per_record, key=lambda item: item[1])[0] if per_record else None,
        "stated_yield_records": len(stated),
        "unstated_yield_records": len(rows) - len(stated),
        "stated_minus_exact_bp": distribution(stated),
    }


def grading_outcomes_report(store: Store, period: str) -> dict[str, object]:
    """Grade mix, margins, migration, cuts, tastings and yield."""
    dated = period_rows(store, "grade_assessment", "assessed_on", period)
    rows = [row for row in dated if row["status"] == "verified"]
    wheels = records_by_code(store, "cheese_wheel")
    grades = count_by(rows, "grade")
    grading_sections: dict[str, object] = {
        "assessments": {
            "verified": len(rows),
            "draft_in_period": count_where(dated, "status", "draft"),
            "void_in_period": count_where(dated, "status", "void"),
            "wheels_graded": distinct_of(rows, "wheel"),
            "by_grade": {grade: grades.get(grade, 0) for grade in _RANK},
            "grade_mix_bp": {
                grade: ratio_bp_or_none(grades.get(grade, 0), len(rows)) for grade in _RANK
            },
        },
        "scores": _scores(rows, wheels),
        "migration": _migration(store, period, rows),
        "unassessed_at_period_end": _unassessed(store, period),
        "cuts": _cuts(store, period, wheels),
        "tastings": _tastings(store, period, rows),
        "yields": _yields(store, period),
        "price_realisation_cents": None,
        "assessor_consistency": None,
    }
    return analytics_report(period, _GRADING_BASIS, grading_sections)
