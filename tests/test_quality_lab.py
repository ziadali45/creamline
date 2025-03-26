"""Laboratory quality: proficiency z-scores, drift, swabs, proofs."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, Cli, SeedStore, refuses, seeder

from creamline.domain_quality_lab import (
    expected_z_milli,
    lab_quality_report,
    label_proof_report,
)

seed_proficiency = seeder(
    "lab_proficiency",
    {
        "scheme": "DairyCheck",
        "round_on": "2026-06-15",
        "analyte": "fat",
        "assigned_milli": 35000,
        "measured_milli": 35800,
        "sd_milli": 400,
        "z_score_milli": 2000,
    },
    code="prof-fat",
)
seed_check = seeder(
    "instrument_check",
    {
        "instrument": "fat-analyser-1",
        "checked_on": "2026-06-10",
        "reference_milli": 35000,
        "reading_milli": 35250,
        "tolerance_milli": 300,
        "checked_by": "quinn",
    },
    code="check-1",
)
seed_swab = seeder(
    "allergen_swab",
    {
        "location": "vat-3 outlet",
        "swabbed_on": "2026-06-11",
        "allergen": "milk",
        "result": "pass",
    },
    code="swab-1",
)
seed_proof = seeder(
    "label_proof",
    {
        "product_name": "cheddar 250g",
        "label_version": 3,
        "proofed_on": "2026-06-12",
        "proofed_by": "mia",
        "allergens_declared": 1,
        "nutrition_declared": 1,
    },
    code="proof-cheddar-v3",
)
seed_micro = seeder(
    "micro_result",
    {
        "sample_reference": "lot-2026-06-01",
        "organism": "listeria",
        "sampled_on": "2026-06-12",
        "count_cfu": 0,
        "limit_cfu": 0,
        "lab_name": "County Lab",
    },
    code="micro-1",
)


def test_z_score_arithmetic_rounds_half_away_from_zero() -> None:
    assert expected_z_milli(35000, 35800, 400) == 2000
    assert expected_z_milli(35000, 34200, 400) == -2000
    assert expected_z_milli(1000, 1001, 3) == 333
    assert expected_z_milli(1000, 999, 3) == -333
    assert expected_z_milli(1000, 1005, 4) == 1250
    assert expected_z_milli(1000, 1000, 4) == 0


def test_proficiency_z_must_agree_and_bands_named(seeded: SeedStore) -> None:
    with refuses("lab_proficiency_z_mismatch"):
        seed_proficiency(seeded, z_score_milli=1500)
    seed_proficiency(seeded)
    with refuses("lab_proficiency_duplicate"):
        seed_proficiency(seeded, "prof-fat-dupe")
    seed_proficiency(
        seeded,
        "prof-salt",
        analyte="salt",
        assigned_milli=1800,
        measured_milli=2050,
        sd_milli=100,
        z_score_milli=2500,
    )
    seed_proficiency(
        seeded,
        "prof-moisture",
        analyte="moisture",
        assigned_milli=37000,
        measured_milli=35400,
        sd_milli=400,
        z_score_milli=-4000,
    )
    report = lab_quality_report(seeded, "2026-06")
    assert report["proficiency_results"] == 3
    assert [row["analyte"] for row in report["proficiency_questionable"]] == ["salt"]
    assert [row["analyte"] for row in report["proficiency_action"]] == ["moisture"]
    assert lab_quality_report(seeded, "2026-07")["proficiency_results"] == 0


def test_instrument_drift_and_tolerance(seeded: SeedStore) -> None:
    seed_check(seeded)
    with refuses("instrument_check_duplicate"):
        seed_check(seeded, "check-dupe")
    seed_check(
        seeded,
        "check-2",
        checked_on="2026-06-20",
        reading_milli=35600,
    )
    seed_check(
        seeded,
        "check-ph",
        instrument="ph-meter-2",
        checked_on="2026-06-20",
        reference_milli=7000,
        reading_milli=6950,
        tolerance_milli=100,
    )
    report = lab_quality_report(seeded, "2026-06")
    assert report["instrument_checks"] == 3
    assert report["instrument_failures"] == 1
    assert report["instrument_pass_bp"] == 6667
    assert report["latest_drift_milli"] == {"fat-analyser-1": 600, "ph-meter-2": -50}


def test_failed_swab_states_corrective_action(seeded: SeedStore) -> None:
    with refuses("allergen_swab_fail_no_action"):
        seed_swab(seeded, result="fail")
    seed_swab(seeded)
    seed_swab(
        seeded,
        "swab-2",
        location="filler head",
        swabbed_on="2026-06-12",
        result="fail",
        corrective_action="re-cleaned and re-swabbed",
    )
    seed_swab(
        seeded,
        "swab-3",
        location="filler head",
        swabbed_on="2026-06-13",
        allergen="egg",
        result="fail",
        corrective_action="gasket replaced",
    )
    report = lab_quality_report(seeded, "2026-06")
    assert report["swabs"] == 3
    assert report["swab_failures"] == 2
    assert report["swab_fail_bp"] == 6667
    assert report["swab_failures_by_location"] == {"filler head": 2}


def test_micro_exceedances_named_including_zero_limits(seeded: SeedStore) -> None:
    seed_micro(seeded)
    seed_micro(
        seeded,
        "micro-2",
        organism="e_coli",
        sampled_on="2026-06-13",
        count_cfu=450,
        limit_cfu=100,
    )
    seed_micro(
        seeded,
        "micro-3",
        organism="yeast_mould",
        sampled_on="2026-06-14",
        count_cfu=80,
        limit_cfu=100,
    )
    seed_micro(
        seeded,
        "micro-4",
        organism="salmonella",
        sampled_on="2026-06-15",
        count_cfu=1,
        limit_cfu=0,
    )
    report = lab_quality_report(seeded, "2026-06")
    assert report["micro_results"] == 4
    assert [row["organism"] for row in report["micro_exceedances"]] == [
        "e_coli",
        "salmonella",
    ]


def test_label_proof_approval_needs_panels_and_segregation(
    seeded: SeedStore,
) -> None:
    seed_proof(seeded)
    with refuses("label_proof_duplicate_version"):
        seed_proof(seeded, "proof-dupe")
    with refuses("segregation_of_duties"):
        seeded.move("label_proof", "proof-cheddar-v3", "approved")
    seeded.move("label_proof", "proof-cheddar-v3", "approved", actor=ADMIN)
    seed_proof(
        seeded,
        "proof-brie-v1",
        product_name="brie 200g",
        label_version=1,
        allergens_declared=0,
    )
    with refuses("label_proof_panels_missing"):
        seeded.move("label_proof", "proof-brie-v1", "approved", actor=ADMIN)
    seed_proof(seeded, "proof-cheddar-v4", label_version=4)
    report = label_proof_report(seeded, date(2026, 6, 20))
    assert report["products"] == 2
    assert report["without_approved"] == 1
    assert report["drafts_waiting"] == 2
    cheddar = next(row for row in report["register"] if row["product_name"] == "cheddar 250g")
    assert cheddar["approved_version"] == 3
    assert cheddar["draft_versions"] == [4]


def test_quality_lab_cli(cli_admin: Cli) -> None:
    quality = cli_admin.group("quality")
    quality.add(
        "lab-proficiency",
        "prof-fat",
        scheme="DairyCheck",
        round_on="2026-06-15",
        analyte="fat",
        assigned_milli=35000,
        measured_milli=35800,
        sd_milli=400,
        z_score_milli=2000,
    )
    quality.add(
        "allergen-swab",
        "swab-1",
        location="vat-3 outlet",
        swabbed_on="2026-06-11",
        allergen="milk",
        result="pass",
    )
    report = quality.json("lab", "2026-06")
    assert report["proficiency_results"] == 1
    assert report["swabs"] == 1
    assert report["swab_failures"] == 0
    proofs = quality.json("label-proofs", on="2026-06-20")
    assert proofs["products"] == 0


def test_voided_lab_records_leave_the_report(seeded: SeedStore) -> None:
    seed_proficiency(seeded)
    seed_check(seeded)
    seed_swab(
        seeded,
        "swab-fail",
        result="fail",
        corrective_action="re-cleaned and re-swabbed",
    )
    seeded.move("lab_proficiency", "prof-fat", "void")
    seeded.move("instrument_check", "check-1", "void")
    seeded.move("allergen_swab", "swab-fail", "void")
    report = lab_quality_report(seeded, "2026-06")
    assert report["proficiency_results"] == 0
    assert report["instrument_checks"] == 0
    assert report["swabs"] == 0
    assert report["swab_failures"] == 0
    # A voided round frees the scheme slot for the corrected result.
    seed_proficiency(seeded, "prof-fat-corrected", measured_milli=35400, z_score_milli=1000)
    corrected = lab_quality_report(seeded, "2026-06")
    assert corrected["proficiency_results"] == 1
    assert corrected["proficiency_questionable"] == []
    assert corrected["proficiency_action"] == []
