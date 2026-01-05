"""Grading area: score bands, yield exactness, cut mass, CLI."""

from __future__ import annotations

from conftest import MAKER, QA, Cli, refuses, refuses_segregation, seed_yield_record
from test_aging import seed_wheel

from creamline.domain_grading import expected_grade
from creamline.store import Store


def test_grade_bands_exact_boundaries() -> None:
    assert expected_grade(85, 85, 85)[0] == "premium"
    assert expected_grade(84, 85, 85)[0] == "first"
    assert expected_grade(70, 70, 70)[0] == "first"
    assert expected_grade(50, 50, 49)[0] == "reject"
    assert expected_grade(50, 50, 50)[0] == "second"


def test_assessment_grade_must_match_band(seeded: Store) -> None:
    seed_wheel(seeded)
    scores = {
        "wheel": "wheel-1",
        "assessed_on": "2026-09-01",
        "appearance_score": 90,
        "texture_score": 88,
        "flavour_score": 92,
    }
    with refuses("grade_band_mismatch") as caught:
        seeded.make("grade_assessment", "ga-1", **scores, grade="first")
    assert "premium" in str(caught.value)
    seeded.make("grade_assessment", "ga-1", **scores, grade="premium")
    refuses_segregation(lambda: seeded.move("grade_assessment", "ga-1", "verified", MAKER))
    assert seeded.move("grade_assessment", "ga-1", "verified", QA)["status"] == "verified"


def test_yield_record_exactness(seeded: Store) -> None:
    seed_wheel(seeded)
    with refuses("yield_mismatch"):
        seed_yield_record(seeded, "yr-1", whey_ml=3_500_000, yield_bp=900)
    seed_yield_record(seeded, "yr-1", whey_ml=3_500_000, yield_bp=1050)
    with refuses("mass_balance"):
        seed_yield_record(seeded, "yr-2", milk_volume_ml=1000, cheese_grams=600, whey_ml=600)


def test_cut_mass(seeded: Store) -> None:
    seed_wheel(seeded, current_weight_grams=9_400)
    cut = {"wheel": "wheel-1", "cut_on": "2026-09-02", "pieces": 20, "waste_grams": 200}
    with refuses("cut_exceeds_wheel"):
        seeded.make("wheel_cut", "cut-1", **cut, total_grams=9_300)
    seeded.make("wheel_cut", "cut-1", **cut, total_grams=9_200)


def test_grading_cli(cli_admin: Cli) -> None:
    result = cli_admin.json(
        "grading", "expected-grade", appearance="90", texture="88", flavour="92"
    )
    assert result["grade"] == "premium" and result["score_sum"] == 270
    summary = cli_admin.json("grading", "summary")
    assert summary["verified_assessments"] == 0
    assert summary["overall_yield_bp"] == 0
