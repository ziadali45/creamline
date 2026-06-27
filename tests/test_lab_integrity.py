"""Lab integrity: samples, bench results, instruments, and cover."""

from __future__ import annotations

from conftest import ADMIN, QA, SeedStore, section

from creamline.domain_lab_integrity import lab_integrity_report


def _cell(parent: dict[str, object], name: str) -> dict[str, object]:
    found = parent[name]
    assert isinstance(found, dict)
    return found


def _dist(value: object) -> tuple[object, ...]:
    assert isinstance(value, dict)
    return tuple(value[key] for key in ("count", "total", "mean", "median", "min", "max"))


def _lab_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    make("packaging_run", "run-may", product_name="Gouda", packed_on="2026-05-01",
         units=140, unit_weight_grams=250, shelf_life_days=90)  # fmt: skip
    make("finished_lot", "lot-a", run="run-may", product_name="Gouda", units=100,
         unit_weight_grams=250, packed_on="2026-05-01", expires_on="2026-07-30",
         unit_price_cents=500)  # fmt: skip
    make("finished_lot", "lot-b", run="run-may", product_name="Gouda", units=40,
         unit_weight_grams=500, packed_on="2026-05-01", expires_on="2026-07-30",
         unit_price_cents=900)  # fmt: skip
    samples = (
        ("s0", "intake", "load-may", "2026-05-20", "Mia", "reported"),
        ("s1", "intake", "load-1", "2026-06-02", "Mia", "reported"),
        ("s2", "silo", "silo-1", "2026-06-03", "Quinn", "testing"),
        ("s3", "lot", "lot-a", "2026-06-04", "Mia", "received"),
        ("s4", "wheel", "wheel-9", "2026-06-05", "Ada", "reported"),
        ("s5", "environment", "drain", "2026-06-06", "Quinn", "void"),
    )
    for code, source_type, source_code, sampled_on, sampler, status in samples:
        make("lab_sample", code, source_type=source_type, source_code=source_code,
             sampled_on=sampled_on, sampler=sampler)  # fmt: skip
        if status in ("testing", "reported"):
            move("lab_sample", code, "testing")
        if status == "reported":
            move("lab_sample", code, "reported", actor=QA)
        if status == "void":
            move("lab_sample", code, "void", actor=QA)
    results = (
        ("r0", "s0", "fat", 450, 500, 1, "verified"),
        ("r1", "s1", "moisture", 400, 500, 1, "verified"),
        ("r2", "s1", "fat", 600, 500, 0, "verified"),
        ("r3", "s2", "bacterial", 80, 100, 1, "recorded"),
        ("r4", "s2", "somatic_cell", 120, 100, 0, "recorded"),
        ("r5", "s4", "moisture", 250, 500, 1, "recorded"),
        ("r6", "s4", "antibiotic", 0, 0, 1, "recorded"),
        ("r7", "s1", "moisture", 100, 500, 1, "void"),
    )
    for code, sample, analyte, value, limit, passed, status in results:
        make("lab_result", code, sample=sample, analyte=analyte, result_value=value,
             limit_value=limit, unit="units", passed=passed)  # fmt: skip
        if status != "recorded":
            move("lab_result", code, status, actor=QA)
    composition = (
        ("c1", "ref-a", "moisture", "2026-06-02", 400, 500, 1, "North Lab", "recorded"),
        ("c2", "ref-b", "moisture", "2026-06-03", 600, 500, 0, "North Lab", "recorded"),
        ("c3", "ref-a", "fat", "2026-06-04", 300, 400, 1, "South Lab", "recorded"),
        ("c4", "ref-c", "salt", "2026-06-05", 250, 250, 1, "South Lab", "recorded"),
        ("c5", "ref-d", "ph", "2026-06-06", 700, 650, 0, None, "recorded"),
        ("c6", "ref-may", "protein", "2026-05-20", 900, 1000, 1, "North Lab", "recorded"),
        ("c7", "ref-e", "calcium", "2026-06-07", 100, 200, 1, "North Lab", "void"),
    )
    for code, reference, test_type, sampled_on, value, limit, within, lab, status in composition:
        make("composition_result", code, sample_reference=reference, test_type=test_type,
             sampled_on=sampled_on, result_milli=value, limit_milli=limit,
             within_spec=within, lab_name=lab)  # fmt: skip
        if status == "void":
            move("composition_result", code, "void", actor=QA)
    micro = (
        ("m1", "ref-a", "listeria", "2026-06-02", 1, 0, "North Lab", "recorded"),
        ("m2", "ref-b", "salmonella", "2026-06-03", 0, 0, "North Lab", "recorded"),
        ("m3", "ref-a", "e_coli", "2026-06-04", 150, 100, "South Lab", "recorded"),
        ("m4", "ref-c", "e_coli", "2026-06-05", 50, 100, "South Lab", "recorded"),
        ("m5", "ref-d", "staph", "2026-06-06", 200, 100, "South Lab", "recorded"),
        ("m6", "ref-may", "yeast_mould", "2026-05-20", 300, 100, "North Lab", "recorded"),
        ("m7", "ref-e", "staph", "2026-06-07", 500, 100, "North Lab", "void"),
    )
    for code, reference, organism, sampled_on, count, limit, lab, status in micro:
        make("micro_result", code, sample_reference=reference, organism=organism,
             sampled_on=sampled_on, count_cfu=count, limit_cfu=limit, lab_name=lab)  # fmt: skip
        if status == "void":
            move("micro_result", code, "void", actor=QA)
    swabs = (
        ("w1", "filler", "2026-06-02", "milk", "pass", None, "recorded"),
        ("w2", "filler", "2026-06-03", "egg", "fail", "reclean", "recorded"),
        ("w3", "packer", "2026-06-04", "milk", "fail", "sanitise", "recorded"),
        ("w4", "packer", "2026-06-05", "nut", "pass", None, "recorded"),
        ("w5", "filler", "2026-06-06", "gluten", "fail", "flush", "recorded"),
        ("w6", "packer", "2026-06-07", "soy", "fail", "reclean", "void"),
    )
    for code, location, swabbed_on, allergen, result, action, status in swabs:
        make("allergen_swab", code, location=location, swabbed_on=swabbed_on,
             allergen=allergen, result=result, corrective_action=action)  # fmt: skip
        if status == "void":
            move("allergen_swab", code, "void", actor=QA)
    proficiency = (
        ("p1", "DairyLab", "2026-06-10", "moisture", 1000, 1100, 100, 1000),
        ("p2", "DairyLab", "2026-06-10", "fat", 2000, 1750, 100, -2500),
        ("p3", "DairyLab", "2026-06-11", "salt", 500, 850, 100, 3500),
        ("p4", "CheeseCheck", "2026-06-12", "ph", 6500, 6400, 100, -1000),
        ("p5", "DairyLab", "2026-05-12", "protein", 1000, 1000, 100, 0),
    )
    for code, scheme, round_on, analyte, assigned, measured, sd, z_score in proficiency:
        make("lab_proficiency", code, scheme=scheme, round_on=round_on, analyte=analyte,
             assigned_milli=assigned, measured_milli=measured, sd_milli=sd,
             z_score_milli=z_score)  # fmt: skip
    checks = (
        ("i1", "scale", "2026-06-02", 1000, 1050, 100, "Mia"),
        ("i2", "scale", "2026-06-09", 1000, 1120, 100, "Quinn"),
        ("i3", "scale", "2026-06-16", 1000, 900, 100, "Mia"),
        ("i9", "scale", "2026-06-23", 1000, 1150, 100, "Ada"),
        ("i4", "ph-meter", "2026-06-03", 6500, 6600, 50, "Ada"),
        ("i5", "ph-meter", "2026-06-10", 6500, 6450, 50, "Quinn"),
        ("i6", "thermometer", "2026-06-04", 4000, 3900, 200, "Mia"),
        ("i7", "thermometer", "2026-06-11", 4000, 4300, 200, "Ada"),
        ("i8", "scale", "2026-05-25", 1000, 1300, 100, "Mia"),
    )
    for code, instrument, checked_on, reference, reading, tolerance, checker in checks:
        make("instrument_check", code, instrument=instrument, checked_on=checked_on,
             reference_milli=reference, reading_milli=reading,
             tolerance_milli=tolerance, checked_by=checker)  # fmt: skip
    equipment = (
        ("eq-scale", "Scale", "other", "lab", "active"),
        ("eq-ph", "pH meter", "other", "lab", "active"),
        ("eq-temp", "Cold store probe", "refrigeration", "cold store", "active"),
        ("eq-flow", "Flow meter", "other", "intake", "active"),
        ("eq-old", "Old boiler", "boiler", "plant room", "retired"),
    )
    for code, name, kind, location, status in equipment:
        make("equipment", code, name=name, kind=kind, location=location,
             installed_on="2025-01-01", service_interval_days=90)  # fmt: skip
        if status == "retired":
            move("equipment", code, "retired", actor=ADMIN)
    calibrations = (
        ("cal-scale-old", "eq-scale", "2026-05-10", "2026-11-10", "pass", "S-1", "CalCo"),
        ("cal-ph", "eq-ph", "2026-06-05", "2026-12-05", "pass", None, "LabServe"),
        ("cal-temp", "eq-temp", "2026-06-06", "2026-06-20", "adjusted", "T-1", "CalCo"),
        ("cal-scale", "eq-scale", "2026-06-10", "2026-12-10", "fail", "S-2", "CalCo"),
    )
    for code, item, calibrated_on, due_on, result, certificate, provider in calibrations:
        make("calibration_record", code, equipment=item, calibrated_on=calibrated_on,
             due_on=due_on, result=result, certificate_reference=certificate,
             provider=provider)  # fmt: skip
    retained = (
        ("ret1", "lot-a", "2026-06-02", 500, "Freezer A", "2026-07-15", "stored"),
        ("ret2", "lot-b", "2026-06-03", 400, "Freezer B", "2026-06-20", "stored"),
        ("ret3", "lot-a", "2026-06-04", 250, "Freezer A", "2026-08-01", "tested"),
        ("ret4", "lot-b", "2026-06-05", 100, "Cold room", "2026-06-25", "disposed"),
        ("ret5", "lot-a", "2026-05-20", 300, "Freezer A", "2026-06-10", "stored"),
    )
    for code, lot, sampled_on, quantity, location, retain_until, status in retained:
        make("retained_sample", code, finished_lot=lot, sampled_on=sampled_on,
             quantity_grams=quantity, storage_location=location,
             retain_until=retain_until)  # fmt: skip
        if status != "stored":
            move("retained_sample", code, status, actor=QA)


def test_lab_sample_and_result_agreement(seeded: SeedStore) -> None:
    _lab_scenario(seeded)
    report = lab_integrity_report(seeded, "2026-06")
    samples = section(report, "samples")
    assert report["period"] == "2026-06"
    assert samples["samples"] == 5
    assert samples["samples_by_status"] == {"received": 1, "reported": 2, "testing": 1, "void": 1}
    assert samples["samples_by_source"] == {
        "environment": 1,
        "intake": 1,
        "lot": 1,
        "silo": 1,
        "wheel": 1,
    }
    assert samples["samplers"] == ["Ada", "Mia", "Quinn"]
    assert samples["results"] == 6
    assert samples["results_by_status"] == {"recorded": 4, "verified": 2}
    assert samples["passed"] == 4
    assert samples["failed"] == 2
    assert samples["pass_bp"] == 6667
    assert samples["verified"] == 2
    assert samples["verified_bp"] == 3333
    assert _dist(samples["headroom_bp"]) == (5, 5000, 1000, 2000, -2000, 5000)
    assert samples["samples_without_results"] == ["s3", "s5"]
    assert samples["reported_without_verified"] == ["s4"]
    assert samples["failed_result_codes"] == ["r2", "r4"]
    by_analyte = _cell(samples, "by_analyte")
    moisture = _cell(by_analyte, "moisture")
    assert moisture["results"] == 2
    assert moisture["passed"] == 2
    assert moisture["pass_bp"] == 10000
    assert _dist(moisture["headroom_bp"]) == (2, 7000, 3500, 3500, 2000, 5000)
    assert moisture["verified"] == 1
    fat = _cell(by_analyte, "fat")
    assert fat["pass_bp"] == 0
    assert fat["verified"] == 1
    antibiotic = _cell(by_analyte, "antibiotic")
    assert _dist(antibiotic["headroom_bp"]) == (0, 0, None, None, None, None)
    by_sample = _cell(samples, "by_sample")
    first = _cell(by_sample, "s1")
    assert first["source_type"] == "intake"
    assert first["source_code"] == "load-1"
    assert first["status"] == "reported"
    assert first["results"] == 2
    assert first["passed"] == 1
    assert first["failed"] == 1
    assert first["verified"] == 2
    assert first["analytes"] == ["fat", "moisture"]
    fourth = _cell(by_sample, "s4")
    assert fourth["results"] == 2
    assert fourth["passed"] == 2
    assert fourth["verified"] == 0
    assert fourth["analytes"] == ["antibiotic", "moisture"]


def test_lab_composition_micro_and_swab_agreement(seeded: SeedStore) -> None:
    _lab_scenario(seeded)
    report = lab_integrity_report(seeded, "2026-06")
    composition = section(report, "composition")
    assert composition["results"] == 5
    assert composition["within_spec"] == 3
    assert composition["out_of_spec"] == 2
    assert composition["within_bp"] == 6000
    assert _dist(composition["headroom_bp"]) == (5, 1730, 346, 0, -2000, 2500)
    assert composition["out_of_spec_codes"] == ["c2", "c5"]
    assert composition["sample_references"] == 4
    assert composition["labs"] == ["North Lab", "South Lab"]
    by_test = _cell(composition, "by_test_type")
    moisture = _cell(by_test, "moisture")
    assert moisture["results"] == 2
    assert moisture["within_bp"] == 5000
    assert _dist(moisture["headroom_bp"]) == (2, 0, 0, 0, -2000, 2000)
    assert moisture["labs"] == ["North Lab"]
    assert _cell(by_test, "fat")["within_bp"] == 10000
    assert _dist(_cell(by_test, "salt")["headroom_bp"]) == (1, 0, 0, 0, 0, 0)
    assert _dist(_cell(by_test, "ph")["headroom_bp"]) == (1, -770, -770, -770, -770, -770)
    micro = section(report, "micro")
    assert micro["results"] == 5
    assert micro["exceedances"] == 3
    assert micro["exceedance_bp"] == 6000
    assert micro["exceedance_codes"] == ["m1", "m3", "m5"]
    assert micro["zero_limit_exceedances"] == ["m1"]
    assert micro["sample_references"] == 4
    assert micro["labs"] == ["North Lab", "South Lab"]
    by_organism = _cell(micro, "by_organism")
    e_coli = _cell(by_organism, "e_coli")
    assert e_coli["results"] == 2
    assert e_coli["exceedances"] == 1
    assert e_coli["exceedance_bp"] == 5000
    assert _dist(e_coli["count_cfu"]) == (2, 200, 100, 100, 50, 150)
    assert e_coli["excess_cfu"] == 50
    assert _cell(by_organism, "listeria")["excess_cfu"] == 1
    assert _cell(by_organism, "staph")["excess_cfu"] == 100
    swabs = section(report, "swabs")
    assert swabs["swabs"] == 5
    assert swabs["failed"] == 3
    assert swabs["fail_bp"] == 6000
    assert swabs["failed_codes"] == ["w2", "w3", "w5"]
    assert swabs["failed_with_action"] == ["w2", "w3", "w5"]
    assert swabs["by_allergen"] == {"egg": 1, "gluten": 1, "milk": 2, "nut": 1}
    assert swabs["failed_by_allergen"] == {"egg": 1, "gluten": 1, "milk": 1}
    by_location = _cell(swabs, "by_location")
    filler = _cell(by_location, "filler")
    assert filler["swabs"] == 3
    assert filler["failed"] == 2
    assert filler["fail_bp"] == 6667
    assert filler["allergens"] == ["egg", "gluten", "milk"]
    packer = _cell(by_location, "packer")
    assert packer["fail_bp"] == 5000
    assert packer["allergens"] == ["milk", "nut"]
