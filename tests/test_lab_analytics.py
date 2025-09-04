"""Lab nonconformance analytics: margins, repeats, drift, bias."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_quality_depth import seed_composition
from test_quality_lab import seed_check, seed_micro, seed_proficiency, seed_swab

from creamline.domain_lab_analytics import lab_nonconformance_report

# code, sample, type, day, result, limit, within, lab (lab-1 is the seeder default)
_COMP = (
    ("lab-2", "S-100", "fat", "2026-06-11", 34000, 35000, 1, "County Lab"),
    ("lab-3", "S-200", "moisture", "2026-06-12", 39500, 39000, 0, "North Lab"),
    ("lab-4", "S-200", "salt", "2026-06-13", 1750, 1800, 1, "North Lab"),
    ("lab-5", "S-300", "ph", "2026-06-14", 5400, 5600, 1, None),
    ("lab-6", "S-300", "protein", "2026-06-15", 0, 0, 1, "County Lab"),
    ("lab-void", "S-400", "moisture", "2026-06-16", 38000, 39000, 1, "County Lab"),
    ("lab-may", "S-050", "moisture", "2026-05-10", 38000, 39000, 1, "County Lab"),
)
_COMP_FIELDS = (
    "sample_reference",
    "test_type",
    "sampled_on",
    "result_milli",
    "limit_milli",
    "within_spec",
    "lab_name",
)
# code, sample, organism, day, count, limit, lab (micro-1 is the default)
_MICRO = (
    ("micro-2", "lot-A", "listeria", "2026-06-13", 3, 0, "County Lab"),
    ("micro-3", "lot-A", "e_coli", "2026-06-14", 450, 500, "North Lab"),
    ("micro-4", "lot-B", "e_coli", "2026-06-15", 600, 500, "North Lab"),
    ("micro-5", "lot-B", "salmonella", "2026-06-16", 0, 0, None),
    ("micro-6", "lot-C", "yeast_mould", "2026-06-17", 80, 100, "County Lab"),
)
_MICRO_FIELDS = ("sample_reference", "organism", "sampled_on", "count_cfu", "limit_cfu", "lab_name")
# code, scheme, day, analyte, assigned, measured, sd, z (prof-fat is the default)
_PROF = (
    ("prof-salt", "DairyCheck", "2026-06-15", "salt", 1800, 2050, 100, 2500),
    ("prof-moisture", "DairyCheck", "2026-06-16", "moisture", 37000, 35400, 400, -4000),
    ("prof-fat-north", "NorthScheme", "2026-06-17", "fat", 35000, 34300, 350, -2000),
)
_PROF_FIELDS = (
    "scheme",
    "round_on",
    "analyte",
    "assigned_milli",
    "measured_milli",
    "sd_milli",
    "z_score_milli",
)
# code, instrument, day, reference, reading, tolerance, checker (check-1 default)
_CHECKS = (
    ("check-2", "fat-analyser-1", "2026-06-20", 35000, 35600, 300, "quinn"),
    ("check-3", "ph-meter-2", "2026-06-05", 5400, 5350, 100, "mia"),
    ("check-4", "ph-meter-2", "2026-06-25", 5400, 5480, 100, "mia"),
    ("check-5", "salt-meter", "2026-04-20", 1800, 1810, 50, "quinn"),
    ("check-6", "brine-meter", "2026-05-15", 20000, 19900, 200, "mia"),
)
_CHECK_FIELDS = (
    "instrument",
    "checked_on",
    "reference_milli",
    "reading_milli",
    "tolerance_milli",
    "checked_by",
)
# code, location, day, allergen, result, action (swab-1 is the default)
_SWABS = (
    ("swab-2", "vat-3 outlet", "2026-06-12", "milk", "fail", "re-cleaned and re-swabbed"),
    ("swab-3", "vat-3 outlet", "2026-06-18", "egg", "fail", "strip and sanitise"),
    ("swab-4", "filler head", "2026-06-12", "milk", "fail", "CIP rerun"),
    ("swab-5", "filler head", "2026-06-19", "milk", "pass", None),
    ("swab-6", "drain", "2026-06-20", "soy", "pass", None),
)
_SWAB_FIELDS = ("location", "swabbed_on", "allergen", "result", "corrective_action")


def _scenario(seeded: SeedStore) -> dict[str, object]:
    seed_composition(seeded)
    for code, *rest in _COMP:
        seed_composition(seeded, code, **dict(zip(_COMP_FIELDS, rest, strict=True)))
    seeded.move("composition_result", "lab-void", "void")
    seed_micro(seeded)
    for code, *rest in _MICRO:
        seed_micro(seeded, code, **dict(zip(_MICRO_FIELDS, rest, strict=True)))
    seed_proficiency(seeded)
    for code, *rest in _PROF:
        seed_proficiency(seeded, code, **dict(zip(_PROF_FIELDS, rest, strict=True)))
    seed_check(seeded)
    for code, *rest in _CHECKS:
        seed_check(seeded, code, **dict(zip(_CHECK_FIELDS, rest, strict=True)))
    seed_swab(seeded)
    for code, *rest in _SWABS:
        seed_swab(seeded, code, **dict(zip(_SWAB_FIELDS, rest, strict=True)))
    return lab_nonconformance_report(seeded, "2026-06")


def test_lab_nonconformance_exact_figures(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    comp = report["composition"]  # type: ignore[assignment]
    assert (comp["results"], comp["nonconforming"], comp["nonconforming_bp"]) == (6, 1, 1667)
    assert comp["headroom_bp"] == {
        "count": 5,
        "total": 918,
        "mean": 183,
        "median": 277,
        "min": -129,
        "max": 357,
    }
    assert comp["zero_limit_results"] == 1
    assert comp["near_limit_codes"] == ["lab-1", "lab-4", "lab-2", "lab-5"]
    assert comp["by_test_type"]["moisture"] == {
        "results": 2,
        "nonconforming": 1,
        "nonconforming_bp": 5000,
        "mean_headroom_bp": -1,
        "min_headroom_bp": -129,
    }
    assert comp["by_test_type"]["protein"]["mean_headroom_bp"] is None
    assert comp["by_lab"]["North Lab"]["nonconforming_bp"] == 5000
    assert comp["by_lab"]["unstated"]["results"] == 1
    assert comp["results_per_sample"]["mean"] == 2
    assert [row["sample_reference"] for row in comp["repeat_samples"]] == [
        "S-100",
        "S-200",
        "S-300",
    ]
    assert comp["repeat_samples"][1]["nonconforming"] == 1
    micro = report["micro"]  # type: ignore[assignment]
    assert (micro["results"], micro["nonconforming"], micro["nonconforming_bp"]) == (6, 2, 3333)
    assert micro["excess_cfu"]["mean"] == 51 and micro["excess_cfu"]["max"] == 100
    assert micro["utilisation_bp"]["median"] == 9000
    assert micro["zero_limit_exceedance_codes"] == ["micro-2"]
    assert micro["pathogen_exceedance_codes"] == ["micro-2"]
    assert micro["near_limit_codes"] == ["micro-3", "micro-6"]
    assert micro["by_organism"]["listeria"] == {
        "results": 2,
        "nonconforming": 1,
        "nonconforming_bp": 5000,
        "max_count_cfu": 3,
        "mean_count_cfu": 1,
    }
    assert micro["by_organism"]["e_coli"]["mean_count_cfu"] == 525
    assert [row["sample_reference"] for row in micro["repeat_samples"]] == ["lot-A", "lot-B"]
    prof = report["proficiency"]  # type: ignore[assignment]
    assert (
        prof["results"],
        prof["nonconforming"],
        prof["questionable"],
        prof["nonconforming_bp"],
    ) == (
        4,
        1,
        1,
        2500,
    )
    assert prof["z_milli"]["mean"] == -375 and prof["z_milli"]["median"] == 0
    assert prof["abs_z_milli"]["mean"] == 2625 and prof["abs_z_milli"]["median"] == 2250
    assert prof["bias_signs"] == {"positive": 2, "negative": 2}
    assert prof["by_analyte"]["fat"]["mean_z_milli"] == 0
    assert prof["by_analyte"]["fat"]["mean_relative_bias_bp"] == 14
    assert prof["by_analyte"]["moisture"]["mean_relative_bias_bp"] == -433
    assert prof["by_scheme"]["DairyCheck"]["nonconforming_bp"] == 3333
    inst = report["instruments"]  # type: ignore[assignment]
    assert (inst["results"], inst["nonconforming"], inst["nonconforming_bp"]) == (4, 1, 2500)
    assert inst["deviation_milli"]["mean"] == 220 and inst["deviation_milli"]["median"] == 165
    assert inst["tolerance_utilisation_bp"]["mean"] == 10333
    assert inst["tolerance_utilisation_bp"]["median"] == 8166
    assert inst["per_instrument"]["fat-analyser-1"] == {
        "checks": 2,
        "failures": 1,
        "mean_deviation_milli": 425,
        "drift_change_milli": 350,
        "max_abs_deviation_milli": 600,
    }
    assert inst["per_instrument"]["ph-meter-2"]["drift_change_milli"] == 130
    assert inst["by_checker"]["quinn"]["nonconforming_bp"] == 5000
    assert inst["unchecked_in_period"] == ["brine-meter", "salt-meter"]
    assert [(r["instrument"], r["days_since_check"]) for r in inst["stale_over_30d"]] == [
        ("salt-meter", 71),
        ("brine-meter", 46),
    ]
    swabs = report["swabs"]  # type: ignore[assignment]
    assert (swabs["results"], swabs["nonconforming"], swabs["nonconforming_bp"]) == (6, 3, 5000)
    assert swabs["by_location"]["vat-3 outlet"]["nonconforming_bp"] == 6667
    assert swabs["by_location"]["vat-3 outlet"]["allergens_tested"] == 2
    assert swabs["by_allergen"]["milk"] == {
        "results": 4,
        "nonconforming": 2,
        "nonconforming_bp": 5000,
    }
    assert [r["location"] for r in swabs["repeat_fail_locations"]] == ["vat-3 outlet"]
    assert swabs["latest_result_failing_locations"] == ["vat-3 outlet"]
    overall = report["overall"]  # type: ignore[assignment]
    assert (overall["opportunities"], overall["nonconforming"]) == (26, 8)
    assert overall["nonconforming_bp"] == 3077
    assert report["previous_period"] == "2026-05"
    assert report["previous_overall"]["opportunities"] == 2  # type: ignore[index]
    assert report["previous_overall"]["nonconforming_bp"] == 0  # type: ignore[index]
    assert report["nonconforming_bp_delta"] == 3077
    assert report["voided_in_period"]["composition_result"] == 1  # type: ignore[index]
    assert report["turnaround_days"] is None


def test_lab_nonconformance_empty_and_refusal(seeded: SeedStore) -> None:
    empty = lab_nonconformance_report(seeded, "2026-06")
    assert empty["overall"]["nonconforming_bp"] is None  # type: ignore[index]
    assert empty["nonconforming_bp_delta"] is None
    assert empty["composition"]["headroom_bp"]["mean"] is None  # type: ignore[index]
    with refuses("invalid_period"):
        lab_nonconformance_report(seeded, "2026-13")


def test_lab_nonconformance_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("quality").json("lab-nonconformance", "2026-06")
    assert result["period"] == "2026-06" and result["overall"]["opportunities"] == 0
