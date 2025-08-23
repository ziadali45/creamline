"""Grading outcomes analytics: margins, migration, cuts, yield."""

from __future__ import annotations

from conftest import QA, Cli, make, seed_yield_record
from test_aging import seed_wheel

from creamline.domain_grading_analytics import grading_outcomes_report
from creamline.store import Store

_WHEELS = (
    ("wheel-a", "cheddar", "2026-03-01", 60, 10_000, 9_400),
    ("wheel-b", "cheddar", "2026-04-15", 60, 8_000, 0),
    ("wheel-c", "brie", "2026-05-20", 30, 5_000, 0),
    ("wheel-d", "brie", "2026-02-01", 60, 6_000, 0),
    ("wheel-e", "gouda", "2026-06-10", 60, 4_000, 0),
)
# code, wheel, assessed_on, scores, grade, final status
_ASSESSMENTS = (
    ("ga-a0", "wheel-a", "2026-05-01", (75, 74, 76), "first", "verified"),
    ("ga-c0", "wheel-c", "2026-05-25", (88, 86, 90), "premium", "verified"),
    ("ga-a", "wheel-a", "2026-06-05", (90, 88, 92), "premium", "verified"),
    ("ga-b", "wheel-b", "2026-06-06", (84, 82, 83), "first", "verified"),
    ("ga-c", "wheel-c", "2026-06-07", (55, 48, 52), "second", "verified"),
    ("ga-c2", "wheel-c", "2026-06-20", (80, 78, 82), "first", "verified"),
    ("ga-e", "wheel-e", "2026-06-25", (40, 45, 38), "reject", "verified"),
    ("ga-draft", "wheel-d", "2026-06-08", (70, 70, 70), "first", "draft"),
    ("ga-void", "wheel-a", "2026-06-09", (60, 60, 60), "second", "void"),
)
_CUTS = (
    ("cut-a", "wheel-a", 20, 9_200, 200),
    ("cut-c", "wheel-c", 10, 4_000, 500),
)
_TASTINGS = (
    ("t-a", "wheel-a", "2026-06-06", "Mia", 88, ""),
    ("t-a2", "wheel-a", "2026-06-12", "Noah", 84, "bitter"),
    ("t-c", "wheel-c", "2026-06-21", "Mia", 70, "soft"),
)
_YIELDS = (
    ("yr-1", "2026-06-03", 4_000_000, 420_000, 3_500_000, 1050),
    ("yr-2", "2026-06-17", 2_000_000, 190_000, 1_750_000, 0),
)


def _scenario(seeded: Store) -> dict[str, object]:
    room = {
        "name": "Big Cave",
        "capacity_wheels": 50,
        "temperature_mdeg": 12000,
        "humidity_bp": 9000,
    }
    make(seeded, "aging_room", "cave-big", **room)
    for code, style, made, min_age, weight, current in _WHEELS:
        seed_wheel(
            seeded,
            code,
            room="cave-big",
            style=style,
            made_on=made,
            min_age_days=min_age,
            weight_grams=weight,
            current_weight_grams=current,
        )
    for code, wheel, on, scores, grade, status in _ASSESSMENTS:
        seeded.make(
            "grade_assessment",
            code,
            wheel=wheel,
            assessed_on=on,
            appearance_score=scores[0],
            texture_score=scores[1],
            flavour_score=scores[2],
            grade=grade,
        )
        if status != "draft":
            seeded.move("grade_assessment", code, status, QA)
    for code, wheel, pieces, total, waste in _CUTS:
        seeded.make(
            "wheel_cut",
            code,
            wheel=wheel,
            cut_on="2026-06-15",
            pieces=pieces,
            total_grams=total,
            waste_grams=waste,
        )
    for code, wheel, on, taster, score, defects in _TASTINGS:
        seeded.make(
            "sample_tasting",
            code,
            wheel=wheel,
            tasted_on=on,
            taster=taster,
            score=score,
            defects=defects,
        )
    for code, on, milk, cheese, whey, stated in _YIELDS:
        seed_yield_record(
            seeded,
            code,
            recorded_on=on,
            milk_volume_ml=milk,
            cheese_grams=cheese,
            whey_ml=whey,
            yield_bp=stated,
        )
        seeded.move("yield_record", code, "verified", QA)
    return grading_outcomes_report(seeded, "2026-06")


def test_grading_outcomes_exact_figures(seeded: Store) -> None:
    report = _scenario(seeded)
    head = report["assessments"]  # type: ignore[assignment]
    assert (head["verified"], head["draft_in_period"], head["void_in_period"]) == (5, 1, 1)
    assert head["wheels_graded"] == 4
    assert head["by_grade"] == {"reject": 1, "second": 1, "first": 2, "premium": 1}
    assert head["grade_mix_bp"] == {"reject": 2000, "second": 2000, "first": 4000, "premium": 2000}
    scores = report["scores"]  # type: ignore[assignment]
    assert scores["score_sum"] == {
        "count": 5,
        "total": 1037,
        "mean": 207,
        "median": 240,
        "min": 123,
        "max": 270,
    }
    assert scores["by_aspect"]["appearance"]["mean"] == 69
    assert scores["by_aspect"]["texture"]["median"] == 78
    assert scores["by_aspect"]["flavour"]["total"] == 347
    assert scores["aspect_spread"]["mean"] == 4 and scores["aspect_spread"]["median"] == 4
    assert scores["weakest_aspect"] == {"flavour": 1, "texture": 4}
    assert scores["margin_above_band_floor"]["mean"] == 42
    assert scores["margin_above_band_floor"]["median"] == 30
    assert scores["points_to_next_band"]["mean"] == 25
    assert scores["points_to_next_band"]["median"] == 21
    assert scores["near_next_band_within_6"] == ["ga-b"]
    assert scores["age_at_assessment_days"]["mean"] == 42
    assert scores["age_at_assessment_days"]["median"] == 31
    assert scores["assessed_before_min_age"] == ["ga-b", "ga-c", "ga-e"]
    assert scores["by_style"]["cheddar"] == {
        "assessments": 2,
        "mean_score_sum": 259,
        "premium_or_first_bp": 10000,
        "reject_bp": 0,
    }
    assert scores["by_style"]["brie"]["mean_score_sum"] == 197
    assert scores["by_style"]["brie"]["premium_or_first_bp"] == 5000
    assert scores["by_style"]["gouda"]["reject_bp"] == 10000
    migration = report["migration"]  # type: ignore[assignment]
    assert migration["wheels_reassessed"] == 2
    assert migration["moves"] == {"improved": 1, "held": 0, "fell": 1}
    assert migration["matrix"] == {"first->premium": 1, "premium->first": 1}
    assert migration["score_sum_delta"]["mean"] == 10
    assert migration["wheels_assessed_twice_in_period"] == ["wheel-c"]
    assert migration["first_assessment_wheels"] == ["wheel-b", "wheel-e"]
    waiting = report["unassessed_at_period_end"]  # type: ignore[assignment]
    assert waiting["count"] == 1 and waiting["oldest_first"] == ["wheel-d"]
    assert waiting["age_at_period_end_days"]["max"] == 149
    cuts = report["cuts"]  # type: ignore[assignment]
    assert (cuts["cuts"], cuts["pieces"], cuts["saleable_grams"]) == (2, 30, 13_200)
    assert cuts["waste_bp_of_gross"] == 504 and cuts["mean_piece_grams"] == 440
    assert cuts["gross_capture_of_held_bp"]["mean"] == 9500
    assert cuts["gross_now_over_held"] == []
    tastings = report["tastings"]  # type: ignore[assignment]
    assert tastings["score"]["mean"] == 80 and tastings["score"]["median"] == 84
    assert tastings["by_taster"]["Mia"] == {"tastings": 2, "mean_score": 79, "min_score": 70}
    assert tastings["defects_stated_bp"] == 6667
    assert tastings["wheels_with_tasting_and_grade"] == 2
    assert tastings["tasting_x3_minus_grade_sum"]["mean"] == -24
    yields = report["yields"]  # type: ignore[assignment]
    assert (yields["records"], yields["milk_ml"], yields["cheese_grams"]) == (2, 6_000_000, 610_000)
    assert yields["weighted_yield_bp"] == 1017 and yields["whey_share_bp"] == 8750
    assert yields["unaccounted_ml"] == 140_000 and yields["unaccounted_bp"] == 233
    assert yields["per_record_yield_bp"]["mean"] == 1000
    assert (yields["best_record"], yields["worst_record"]) == ("yr-1", "yr-2")
    assert yields["batches_with_repeat_records"] == ["batch-1"]
    assert (yields["stated_yield_records"], yields["unstated_yield_records"]) == (1, 1)
    assert yields["stated_minus_exact_bp"]["mean"] == 0
    assert report["price_realisation_cents"] is None
    assert report["assessor_consistency"] is None


def test_grading_outcomes_empty_period(seeded: Store) -> None:
    empty = grading_outcomes_report(seeded, "2026-06")
    assert empty["assessments"]["verified"] == 0  # type: ignore[index]
    assert empty["scores"]["score_sum"]["mean"] is None  # type: ignore[index]
    assert empty["yields"]["weighted_yield_bp"] is None  # type: ignore[index]


def test_grading_outcomes_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("grading").json("outcomes", "2026-06")
    assert result["period"] == "2026-06" and result["assessments"]["verified"] == 0
