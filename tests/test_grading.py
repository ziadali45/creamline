"""Grading area: score bands, yield exactness, cut mass, CLI."""

from __future__ import annotations

import pytest
from conftest import MAKER, QA, Cli, make, move
from test_aging import seed_wheel

from creamline.domain_grading import expected_grade
from creamline.errors import ConflictError, TransitionError, ValidationError
from creamline.store import Store


def test_grade_bands_exact_boundaries() -> None:
    assert expected_grade(85, 85, 85)[0] == "premium"
    assert expected_grade(84, 85, 85)[0] == "first"
    assert expected_grade(70, 70, 70)[0] == "first"
    assert expected_grade(50, 50, 49)[0] == "reject"
    assert expected_grade(50, 50, 50)[0] == "second"


def test_assessment_grade_must_match_band(seeded: Store) -> None:
    seed_wheel(seeded)
    with pytest.raises(ValidationError) as caught:
        make(
            seeded,
            "grade_assessment",
            "ga-1",
            wheel="wheel-1",
            assessed_on="2026-09-01",
            appearance_score=90,
            texture_score=88,
            flavour_score=92,
            grade="first",
        )
    assert caught.value.code == "grade_band_mismatch"
    assert "premium" in str(caught.value)
    make(
        seeded,
        "grade_assessment",
        "ga-1",
        wheel="wheel-1",
        assessed_on="2026-09-01",
        appearance_score=90,
        texture_score=88,
        flavour_score=92,
        grade="premium",
    )
    with pytest.raises(TransitionError):
        move(seeded, "grade_assessment", "ga-1", "verified", MAKER)
    assert move(seeded, "grade_assessment", "ga-1", "verified", QA)["status"] == "verified"


def test_yield_record_exactness(seeded: Store) -> None:
    seed_wheel(seeded)
    with pytest.raises(ValidationError) as caught:
        make(
            seeded,
            "yield_record",
            "yr-1",
            batch="batch-1",
            recorded_on="2026-06-03",
            milk_volume_ml=4_000_000,
            cheese_grams=420_000,
            whey_ml=3_500_000,
            yield_bp=900,
        )
    assert caught.value.code == "yield_mismatch"
    make(
        seeded,
        "yield_record",
        "yr-1",
        batch="batch-1",
        recorded_on="2026-06-03",
        milk_volume_ml=4_000_000,
        cheese_grams=420_000,
        whey_ml=3_500_000,
        yield_bp=1050,
    )
    with pytest.raises(ValidationError) as caught:
        make(
            seeded,
            "yield_record",
            "yr-2",
            batch="batch-1",
            recorded_on="2026-06-03",
            milk_volume_ml=1000,
            cheese_grams=600,
            whey_ml=600,
        )
    assert caught.value.code == "mass_balance"


def test_cut_mass(seeded: Store) -> None:
    seed_wheel(seeded, current_weight_grams=9_400)
    with pytest.raises(ConflictError) as caught:
        make(
            seeded,
            "wheel_cut",
            "cut-1",
            wheel="wheel-1",
            cut_on="2026-09-02",
            pieces=20,
            total_grams=9_300,
            waste_grams=200,
        )
    assert caught.value.code == "cut_exceeds_wheel"
    make(
        seeded,
        "wheel_cut",
        "cut-1",
        wheel="wheel-1",
        cut_on="2026-09-02",
        pieces=20,
        total_grams=9_200,
        waste_grams=200,
    )


def test_grading_cli(cli_admin: Cli) -> None:
    result = cli_admin.ok(
        "grading",
        "expected-grade",
        "--appearance",
        "90",
        "--texture",
        "88",
        "--flavour",
        "92",
        json_output=True,
    ).json()
    assert result["grade"] == "premium" and result["score_sum"] == 270
    summary = cli_admin.ok("grading", "summary", json_output=True).json()
    assert summary["verified_assessments"] == 0
    assert summary["overall_yield_bp"] == 0
