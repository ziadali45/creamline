"""Hygiene analytics: exact swab, changeover, and pest figures."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, make, refuses, seed_equipment, seeder
from test_safety import seed_swab
from test_safety_actions import seed_pest

from creamline.domain_hygiene_analytics import hygiene_analytics_report

seed_changeover = seeder(
    "allergen_changeover",
    {"equipment": "filler-1", "from_product": "Nut Yoghurt",
     "to_product": "Plain Yoghurt", "allergen": "nut",
     "cleaned_on": "2026-09-04", "method": "wet_clean"},
    code="c1",
)  # fmt: skip

# code, equipment, surface, swabbed_on, rlu, limit, end status
_SWABS = (
    ("s0a", "past-1", "outlet", "2026-08-05", 20, 150, "recorded"),
    ("s0b", "filler-1", "nozzle", "2026-08-12", 90, 100, "recorded"),
    ("s1", "past-1", "outlet", "2026-09-02", 30, 150, "recorded"),
    ("s2", "past-1", "outlet", "2026-09-09", 135, 150, "recorded"),
    ("s3", "past-1", "gasket", "2026-09-16", 210, 150, "recorded"),
    ("s4", "filler-1", "nozzle", "2026-09-03", 45, 100, "recorded"),
    ("s5", "filler-1", "nozzle", "2026-09-10", 120, 100, "recorded"),
    ("s6", "filler-1", "nozzle", "2026-09-17", 130, 100, "recorded"),
    ("s7", "press-1", "bed", "2026-09-20", 80, 100, "recorded"),
    ("s8", "press-1", "bed", "2026-09-27", 10, 100, "recorded"),
    ("s9", "filler-1", "hopper", "2026-09-24", 500, 150, "void"),
)
# code, equipment, from, to, allergen, cleaned_on, method, end status
_CHANGEOVERS = (
    ("c0", "past-1", "Milk Drink", "Soy Drink", "soy", "2026-08-10", "flush", "verified"),
    ("c0b", "filler-1", "Nut Yoghurt", "Plain Yoghurt", "nut", "2026-08-20",
     "wet_clean", "recorded"),
    ("c1", "filler-1", "Nut Yoghurt", "Plain Yoghurt", "nut", "2026-09-04",
     "wet_clean", "verified"),
    ("c2", "filler-1", "Plain Yoghurt", "Nut Yoghurt", "nut", "2026-09-11",
     "wet_clean", "verified"),
    ("c3", "filler-1", "Nut Yoghurt", "Plain Yoghurt", "nut", "2026-09-18",
     "full_cip", "recorded"),
    ("c4", "past-1", "Milk Drink", "Soy Drink", "soy", "2026-09-06", "flush", "verified"),
    ("c5", "past-1", "Soy Drink", "Milk Drink", "milk", "2026-09-13",
     "dry_clean", "recorded"),
    ("c6", "press-1", "Egg Custard", "Plain Custard", "egg", "2026-09-21",
     "wet_clean", "verified"),
    ("c7", "press-1", "Plain Custard", "Egg Custard", "egg", "2026-09-28",
     "wet_clean", "recorded"),
    ("c8", "filler-1", "Nut Yoghurt", "Berry Yoghurt", "nut", "2026-09-25",
     "flush", "void"),
)  # fmt: skip
# code, area, visited_on, provider, total, checked, findings, next_due, end status
_PEST = (
    ("p0", "aging", "2026-08-03", "PestCo", 20, 16, 5, "2026-09-01", "recorded"),
    ("p0b", "stores", "2026-08-20", "PestCo", 6, 6, 1, "2026-09-20", "recorded"),
    ("p1", "aging", "2026-09-01", "PestCo", 20, 18, 2, "2026-10-01", "recorded"),
    ("p2", "packaging", "2026-09-05", "PestCo", 10, 10, 0, "2026-10-05", "recorded"),
    ("p3", "aging", "2026-09-15", "PestCo", 20, 20, 1, "2026-09-29", "recorded"),
    ("p4", "make room", "2026-09-08", "", 12, 9, 3, "2026-10-08", "recorded"),
    ("p5", "packaging", "2026-09-22", "OtherCo", 10, 7, 4, "2026-10-22", "recorded"),
    ("p6", "cold store", "2026-09-12", "PestCo", 8, 8, 0, "2026-10-12", "void"),
)


def seed_hygiene(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    make(seeded, "equipment", "filler-1", name="Filler 1", kind="packaging_line")
    make(seeded, "equipment", "press-1", name="Press 1", kind="press")
    make(seeded, "equipment", "churn-1", name="Churn 1", kind="other")
    for code, equipment, surface, on, rlu, limit, status in _SWABS:
        seed_swab(
            seeded, code, equipment=equipment, surface=surface, swabbed_on=on,
            rlu=rlu, limit_rlu=limit, passed=int(rlu <= limit),
            corrective_action="re-clean and re-swab" if rlu > limit else None,
        )  # fmt: skip
        if status != "recorded":
            seeded.move("atp_swab", code, status)
    for code, equipment, source, target, allergen, on, method, status in _CHANGEOVERS:
        seed_changeover(
            seeded, code, equipment=equipment, from_product=source,
            to_product=target, allergen=allergen, cleaned_on=on, method=method,
        )  # fmt: skip
        if status == "verified":
            seeded.move("allergen_changeover", code, "verified", actor=QA)
        elif status != "recorded":
            seeded.move("allergen_changeover", code, status)
    for code, area, on, provider, total, checked, findings, next_due, status in _PEST:
        seed_pest(
            seeded, code, area=area, visited_on=on, provider=provider,
            bait_stations_total=total, bait_stations_checked=checked,
            findings=findings, next_due_on=next_due,
        )  # fmt: skip
        if status != "recorded":
            seeded.move("pest_control_visit", code, status)


def _section(report: dict[str, object], name: str) -> dict[str, object]:
    found = report[name]
    assert isinstance(found, dict)
    return found


def test_swab_cohort_margin_and_repeat_failures(seeded: SeedStore) -> None:
    seed_hygiene(seeded)
    swabs = _section(hygiene_analytics_report(seeded, "2026-09"), "swabs")
    assert (swabs["count"], swabs["void"], swabs["passed"]) == (8, 1, 5)
    assert swabs["pass_bp"] == 6250
    assert swabs["by_equipment"] == {"filler-1": 3, "past-1": 3, "press-1": 2}
    assert swabs["by_surface"] == {"bed": 2, "gasket": 1, "nozzle": 3, "outlet": 2}
    cells = swabs["equipment_cells"]
    assert isinstance(cells, dict)
    assert cells["filler-1"] == {
        "swabs": 3, "passed": 1, "failures": 2, "pass_bp": 3333,
        "max_rlu": 130, "repeat_failure": True,
    }  # fmt: skip
    assert cells["past-1"] == {
        "swabs": 3, "passed": 2, "failures": 1, "pass_bp": 6667,
        "max_rlu": 210, "repeat_failure": False,
    }  # fmt: skip
    assert cells["press-1"] == {
        "swabs": 2, "passed": 2, "failures": 0, "pass_bp": 10000,
        "max_rlu": 80, "repeat_failure": False,
    }  # fmt: skip
    surfaces = swabs["surface_cells"]
    assert isinstance(surfaces, dict)
    assert surfaces["nozzle"] == {
        "swabs": 3, "passed": 1, "failures": 2, "pass_bp": 3333,
        "max_rlu": 130, "repeat_failure": True,
    }  # fmt: skip
    assert surfaces["outlet"]["max_rlu"] == 135  # type: ignore[index]
    assert surfaces["gasket"]["pass_bp"] == 0  # type: ignore[index]
    assert surfaces["bed"]["passed"] == 2  # type: ignore[index]
    assert swabs["repeat_failure_equipment"] == ["filler-1"]
    assert swabs["repeat_failure_surfaces"] == ["nozzle"]
    assert swabs["rlu"] == {
        "count": 8,
        "total": 760,
        "mean": 95,
        "median": 100,
        "min": 10,
        "max": 210,
    }
    assert swabs["margin_to_limit_bp"] == {
        "count": 8, "total": 63500, "mean": 7937, "median": 8500,
        "min": 1000, "max": 14000,
    }  # fmt: skip
    assert swabs["near_limit_passes"] == ["s2", "s7"]
    failures = swabs["failures"]
    assert isinstance(failures, list)
    assert [(row["code"], row["margin_bp"]) for row in failures] == [
        ("s3", 14000),
        ("s6", 13000),
        ("s5", 12000),
    ]
    assert failures[0] == {
        "code": "s3", "equipment": "past-1", "surface": "gasket",
        "swabbed_on": "2026-09-16", "rlu": 210, "limit_rlu": 150,
        "margin_bp": 14000,
    }  # fmt: skip
    assert swabs["failures_without_action"] == []
    assert swabs["equipment_without_swabs"] == ["churn-1"]
    assert swabs["swab_days"] == 8
    assert swabs["gap_days"] == {
        "count": 7,
        "total": 25,
        "mean": 3,
        "median": 3,
        "min": 1,
        "max": 7,
    }
    assert (swabs["previous_count"], swabs["previous_pass_bp"]) == (2, 10000)
    assert swabs["pass_bp_delta_bp"] == -3750


def test_changeover_verification_ageing_and_pairs(seeded: SeedStore) -> None:
    seed_hygiene(seeded)
    found = _section(hygiene_analytics_report(seeded, "2026-09"), "changeovers")
    assert (found["count"], found["void"], found["verified"]) == (7, 1, 4)
    assert found["verification_bp"] == 5714
    assert found["by_allergen"] == {"egg": 2, "milk": 1, "nut": 3, "soy": 1}
    assert found["allergens_not_seen"] == ["gluten", "sesame"]
    assert found["by_method"] == {
        "dry_clean": 1,
        "flush": 1,
        "full_cip": 1,
        "wet_clean": 4,
    }
    assert found["methods_not_seen"] == []
    assert found["by_equipment"] == {"filler-1": 3, "past-1": 2, "press-1": 2}
    equipment_cells = found["equipment_cells"]
    assert isinstance(equipment_cells, dict)
    assert equipment_cells["filler-1"] == {
        "changeovers": 3, "verified": 2, "unverified": 1,
        "verification_bp": 6667,
    }  # fmt: skip
    assert equipment_cells["past-1"]["verification_bp"] == 5000  # type: ignore[index]
    assert equipment_cells["press-1"]["unverified"] == 1  # type: ignore[index]
    allergen_cells = found["allergen_cells"]
    assert isinstance(allergen_cells, dict)
    assert allergen_cells["nut"] == {
        "changeovers": 3, "verified": 2, "unverified": 1,
        "verification_bp": 6667,
    }  # fmt: skip
    assert allergen_cells["milk"]["verification_bp"] == 0  # type: ignore[index]
    assert allergen_cells["soy"]["verified"] == 1  # type: ignore[index]
    assert allergen_cells["egg"]["changeovers"] == 2  # type: ignore[index]
    unverified = found["unverified"]
    assert isinstance(unverified, list)
    assert [(row["code"], row["age_days"]) for row in unverified] == [
        ("c5", 17),
        ("c3", 12),
        ("c7", 2),
    ]
    assert found["unverified_age_days"] == {
        "count": 3,
        "total": 31,
        "mean": 10,
        "median": 12,
        "min": 2,
        "max": 17,
    }
    assert unverified[0] == {
        "code": "c5", "equipment": "past-1", "allergen": "milk",
        "cleaned_on": "2026-09-13", "age_days": 17,
    }  # fmt: skip
    assert found["unverified_over_stale"] == 2
    assert found["verifiers"] == {QA: 4}
    assert found["top_verifier"] == {"name": QA, "verified": 4, "share_bp": 10000}
    assert found["verified_without_verifier"] == []
    assert found["self_verified"] == []
    assert found["repeat_pairs"] == {"Nut Yoghurt->Plain Yoghurt": 2}
    assert (found["previous_count"], found["previous_verification_bp"]) == (2, 5000)
    assert found["verification_bp_delta_bp"] == 1428


def test_pest_coverage_findings_and_lapse(seeded: SeedStore) -> None:
    seed_hygiene(seeded)
    pest = _section(hygiene_analytics_report(seeded, "2026-09"), "pest")
    assert (pest["count"], pest["void"]) == (5, 1)
    assert pest["by_area"] == {"aging": 2, "make room": 1, "packaging": 2}
    assert pest["by_provider"] == {"OtherCo": 1, "PestCo": 3, "unstated": 1}
    assert pest["top_provider"] == {"name": "PestCo", "visits": 3, "share_bp": 6000}
    area_cells = pest["area_cells"]
    assert isinstance(area_cells, dict)
    assert area_cells["aging"] == {
        "visits": 2, "findings": 3, "stations_checked": 38,
        "stations_installed": 40, "coverage_bp": 9500,
        "last_visited_on": "2026-09-15", "next_due_on": "2026-09-29",
    }  # fmt: skip
    assert area_cells["packaging"] == {
        "visits": 2, "findings": 4, "stations_checked": 17,
        "stations_installed": 20, "coverage_bp": 8500,
        "last_visited_on": "2026-09-22", "next_due_on": "2026-10-22",
    }  # fmt: skip
    assert area_cells["make room"]["coverage_bp"] == 7500  # type: ignore[index]
    assert pest["findings_by_area"] == {"aging": 3, "make room": 3, "packaging": 4}
    assert pest["findings_by_provider"] == {
        "OtherCo": 4,
        "PestCo": 3,
        "unstated": 3,
    }
    assert (pest["stations_installed"], pest["stations_checked"]) == (72, 64)
    assert pest["stations_unchecked"] == 8
    assert pest["coverage_bp"] == 8889
    assert pest["visit_coverage_bp"] == {
        "count": 5, "total": 43500, "mean": 8700, "median": 9000,
        "min": 7000, "max": 10000,
    }  # fmt: skip
    assert pest["full_coverage_visits"] == 2
    assert pest["partial_coverage"] == ["p1", "p4", "p5"]
    assert pest["findings"] == 10
    assert pest["findings_per_visit"] == {
        "count": 5,
        "total": 10,
        "mean": 2,
        "median": 2,
        "min": 0,
        "max": 4,
    }
    assert pest["visits_with_findings"] == 4
    assert pest["findings_per_100_checked"] == 15
    assert pest["interval_days"] == {
        "count": 5,
        "total": 134,
        "mean": 26,
        "median": 30,
        "min": 14,
        "max": 30,
    }
    lapsed = pest["lapsed_in_period"]
    assert isinstance(lapsed, list)
    assert [(row["code"], row["area"], row["days_lapsed"]) for row in lapsed] == [
        ("p3", "aging", 1),
    ]
    assert lapsed[0] == {
        "code": "p3", "area": "aging", "visited_on": "2026-09-15",
        "next_due_on": "2026-09-29", "days_lapsed": 1,
    }  # fmt: skip
    assert pest["areas_without_visit"] == ["stores"]
    assert (pest["previous_count"], pest["previous_findings"]) == (2, 6)
    assert pest["findings_delta"] == 4
    assert pest["previous_coverage_bp"] == 8462
    assert pest["coverage_bp_delta_bp"] == 504


def test_empty_period_gaps_and_invalid_period(seeded: SeedStore) -> None:
    report = hygiene_analytics_report(seeded, "2026-09")
    swabs = _section(report, "swabs")
    changeovers = _section(report, "changeovers")
    pest = _section(report, "pest")
    assert (swabs["count"], swabs["pass_bp"], swabs["previous_pass_bp"]) == (0, None, None)
    assert swabs["pass_bp_delta_bp"] is None
    assert swabs["equipment_without_swabs"] == []
    assert changeovers["verification_bp"] is None
    assert changeovers["allergens_not_seen"] == [
        "milk",
        "egg",
        "soy",
        "nut",
        "gluten",
        "sesame",
    ]
    assert changeovers["top_verifier"] is None
    assert (pest["count"], pest["coverage_bp"], pest["top_provider"]) == (0, None, None)
    assert pest["findings_per_100_checked"] is None
    gaps = _section(report, "gaps")
    assert set(gaps.values()) == {None}
    assert set(gaps) == {
        "swab_operator", "cleaning_duration_minutes", "changeover_downtime_minutes",
        "pest_species", "treatment_applied",
    }  # fmt: skip
    with refuses("invalid_period"):
        hygiene_analytics_report(seeded, "2026-13")


def test_august_period_reads_the_previous_cohort(seeded: SeedStore) -> None:
    seed_hygiene(seeded)
    report = hygiene_analytics_report(seeded, "2026-08")
    swabs = _section(report, "swabs")
    changeovers = _section(report, "changeovers")
    pest = _section(report, "pest")
    assert (swabs["count"], swabs["passed"], swabs["pass_bp"]) == (2, 2, 10000)
    assert swabs["by_equipment"] == {"filler-1": 1, "past-1": 1}
    assert swabs["equipment_without_swabs"] == ["churn-1", "press-1"]
    assert (swabs["previous_count"], swabs["previous_pass_bp"]) == (0, None)
    assert swabs["pass_bp_delta_bp"] is None
    assert (changeovers["count"], changeovers["verified"]) == (2, 1)
    assert changeovers["verification_bp"] == 5000
    unverified = changeovers["unverified"]
    assert isinstance(unverified, list)
    assert [(row["code"], row["age_days"]) for row in unverified] == [("c0b", 11)]
    assert (pest["count"], pest["findings"]) == (2, 6)
    assert pest["by_area"] == {"aging": 1, "stores": 1}
    assert pest["areas_without_visit"] == []
    assert pest["coverage_bp"] == 8462
    assert pest["previous_coverage_bp"] is None
    assert pest["coverage_bp_delta_bp"] is None
    lapsed = pest["lapsed_in_period"]
    assert isinstance(lapsed, list)
    assert lapsed == []


def test_report_envelope_basis_and_empty_distributions(seeded: SeedStore) -> None:
    report = hygiene_analytics_report(seeded, "2026-09")
    assert report["period"] == "2026-09"
    assert set(report) == {"period", "basis", "swabs", "changeovers", "pest", "gaps"}
    basis = _section(report, "basis")
    assert set(basis) == {"swabs", "changeovers", "pest", "gaps"}
    empty = {"count": 0, "total": 0, "mean": None, "median": None,
             "min": None, "max": None}  # fmt: skip
    swabs = _section(report, "swabs")
    assert swabs["rlu"] == empty
    assert swabs["margin_to_limit_bp"] == empty
    assert swabs["gap_days"] == empty
    assert swabs["equipment_cells"] == {}
    assert swabs["failures"] == []
    changeovers = _section(report, "changeovers")
    assert changeovers["unverified_age_days"] == empty
    assert changeovers["unverified"] == []
    assert changeovers["repeat_pairs"] == {}
    pest = _section(report, "pest")
    assert pest["visit_coverage_bp"] == empty
    assert pest["findings_per_visit"] == empty
    assert pest["interval_days"] == empty
    assert pest["area_cells"] == {}
    assert pest["lapsed_in_period"] == []


def test_hygiene_analytics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("safety").json("hygiene-analytics", "2026-09")
    assert result["period"] == "2026-09"
    assert result["swabs"]["count"] == 0
    assert result["pest"]["findings"] == 0
    cli_admin.group("operations").add(
        "equipment", "past-1", name="Pasteuriser 1", kind="pasteuriser"
    )
    safety = cli_admin.group("safety")
    safety.add(
        "atp-swab", "s1", equipment="past-1", swabbed_on="2026-09-02",
        surface="outlet", rlu=30, limit_rlu=150, passed=1,
    )  # fmt: skip
    safety.add(
        "allergen-changeover", "c1", equipment="past-1",
        from_product="Milk Drink", to_product="Soy Drink", allergen="soy",
        cleaned_on="2026-09-06", method="flush",
    )  # fmt: skip
    safety.add(
        "pest-control-visit", "p1", area="aging", visited_on="2026-09-01",
        provider="PestCo", bait_stations_total=20, bait_stations_checked=18,
        findings=2, next_due_on="2026-10-01",
    )  # fmt: skip
    result = safety.json("hygiene-analytics", "2026-09")
    assert result["swabs"]["count"] == 1
    assert result["swabs"]["pass_bp"] == 10000
    assert result["changeovers"]["count"] == 1
    assert result["changeovers"]["unverified"][0]["age_days"] == 24
    assert result["pest"]["count"] == 1
    assert result["pest"]["coverage_bp"] == 9000
    assert result["pest"]["findings"] == 2
