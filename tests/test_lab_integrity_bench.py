"""Lab integrity bench, calibration, retained, and edge cases."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, section
from test_lab_integrity import _cell, _dist, _lab_scenario

from creamline.domain_lab_integrity import lab_integrity_report


def test_lab_proficiency_and_instrument_agreement(seeded: SeedStore) -> None:
    _lab_scenario(seeded)
    report = lab_integrity_report(seeded, "2026-06")
    proficiency = section(report, "proficiency")
    assert proficiency["results"] == 4
    assert proficiency["schemes"] == ["CheeseCheck", "DairyLab"]
    assert _dist(proficiency["z_score_milli"]) == (4, 1000, 250, 0, -2500, 3500)
    assert _dist(proficiency["absolute_z_milli"]) == (4, 8000, 2000, 1750, 1000, 3500)
    assert _dist(proficiency["bias_milli"]) == (4, 100, 25, 0, -250, 350)
    assert proficiency["questionable_codes"] == ["p2"]
    assert proficiency["action_codes"] == ["p3"]
    assert proficiency["satisfactory_bp"] == 5000
    by_analyte = _cell(proficiency, "by_analyte")
    assert _dist(_cell(by_analyte, "moisture")["bias_milli"]) == (1, 100, 100, 100, 100, 100)
    assert _cell(by_analyte, "fat")["questionable"] == 1
    assert _cell(by_analyte, "salt")["action"] == 1
    assert _dist(_cell(by_analyte, "ph")["z_score_milli"]) == (1, -1000, -1000, -1000, -1000, -1000)
    instruments = section(report, "instruments")
    assert instruments["checks"] == 8
    assert instruments["failed"] == 4
    assert instruments["pass_bp"] == 5000
    assert instruments["failed_codes"] == ["i2", "i4", "i7", "i9"]
    assert _dist(instruments["deviation_milli"]) == (8, 470, 58, 75, -100, 300)
    assert instruments["instruments"] == ["ph-meter", "scale", "thermometer"]
    assert instruments["repeat_failure_instruments"] == ["scale"]
    by_instrument = _cell(instruments, "by_instrument")
    scale = _cell(by_instrument, "scale")
    assert scale["checks"] == 4
    assert scale["failed"] == 2
    assert scale["pass_bp"] == 5000
    assert _dist(scale["deviation_milli"]) == (4, 220, 55, 85, -100, 150)
    assert _dist(scale["tolerance_use_bp"]) == (4, 42000, 10500, 11000, 5000, 15000)
    assert scale["first_deviation_milli"] == 50
    assert scale["latest_deviation_milli"] == 150
    assert scale["drift_change_milli"] == 100
    assert scale["latest_checked_on"] == "2026-06-23"
    assert scale["checkers"] == ["Ada", "Mia", "Quinn"]
    ph_meter = _cell(by_instrument, "ph-meter")
    assert ph_meter["drift_change_milli"] == -150
    assert _dist(ph_meter["tolerance_use_bp"]) == (2, 30000, 15000, 15000, 10000, 20000)
    thermometer = _cell(by_instrument, "thermometer")
    assert thermometer["drift_change_milli"] == 400
    assert _dist(thermometer["deviation_milli"]) == (2, 200, 100, 100, -100, 300)


def test_lab_calibration_retained_cycle_and_previous(seeded: SeedStore) -> None:
    _lab_scenario(seeded)
    report = lab_integrity_report(seeded, "2026-06")
    calibration = section(report, "calibration")
    assert calibration["equipment"] == 5
    assert calibration["register_equipment"] == 4
    assert calibration["records"] == 3
    assert calibration["records_by_result"] == {"adjusted": 1, "fail": 1, "pass": 1}
    assert calibration["pass_bp"] == 3333
    assert _dist(calibration["interval_days"]) == (3, 380, 126, 183, 14, 183)
    assert calibration["providers"] == ["CalCo", "LabServe"]
    assert calibration["missing_certificates"] == ["cal-ph"]
    assert calibration["covered"] == 1
    assert calibration["cover_bp"] == 2500
    assert calibration["expired_equipment"] == ["eq-temp"]
    assert calibration["failed_equipment"] == ["eq-scale"]
    assert calibration["never_calibrated"] == ["eq-flow"]
    by_equipment = _cell(calibration, "by_equipment")
    ph_meter = _cell(by_equipment, "eq-ph")
    assert ph_meter["state"] == "covered"
    assert ph_meter["latest_result"] == "pass"
    assert ph_meter["days_left_at_period_end"] == 158
    assert ph_meter["records_in_period"] == 1
    probe = _cell(by_equipment, "eq-temp")
    assert probe["state"] == "expired"
    assert probe["days_left_at_period_end"] == -10
    scale = _cell(by_equipment, "eq-scale")
    assert scale["state"] == "failed"
    assert scale["days_left_at_period_end"] == 163
    flow = _cell(by_equipment, "eq-flow")
    assert flow["state"] == "never"
    assert flow["latest_on"] is None
    assert flow["days_left_at_period_end"] is None
    retained = section(report, "retained")
    assert retained["samples"] == 4
    assert retained["samples_by_status"] == {"disposed": 1, "stored": 2, "tested": 1}
    assert retained["quantity_grams"] == 1250
    assert retained["stored_at_period_end"] == 3
    assert retained["overdue_disposal"] == ["ret2", "ret5"]
    assert _dist(retained["retention_days"]) == (4, 138, 34, 31, 17, 58)
    assert retained["by_location"] == {"Cold room": 1, "Freezer A": 2, "Freezer B": 1}
    assert retained["lots"] == ["lot-a", "lot-b"]
    by_sample = _cell(retained, "by_sample")
    first = _cell(by_sample, "ret1")
    assert first["lot_grams"] == 25000
    assert first["lot_share_bp"] == 200
    assert first["retention_days"] == 43
    assert _cell(by_sample, "ret2")["lot_share_bp"] == 200
    assert _cell(by_sample, "ret3")["lot_share_bp"] == 100
    assert _cell(by_sample, "ret4")["lot_share_bp"] == 50
    cycle = section(report, "cycle")
    assert cycle["samples"] == 5
    assert cycle["result_pass_bp"] == 6667
    assert cycle["composition_within_bp"] == 6000
    assert cycle["micro_exceedances"] == 3
    assert cycle["proficiency_action_codes"] == ["p3"]
    assert cycle["instrument_failures"] == 4
    assert cycle["calibration_cover_bp"] == 2500
    assert cycle["failure_codes"] == ["c2", "c5", "m1", "m3", "m5", "r2", "r4"]
    previous = section(report, "previous")
    assert previous["period"] == "2026-05"
    assert previous["samples"] == 1
    assert previous["result_passes"] == 1
    assert previous["results"] == 1
    assert previous["composition_within"] == 1
    assert previous["composition_results"] == 1
    assert previous["micro_exceedances"] == 1
    assert previous["instrument_failures"] == 1
    assert previous["samples_delta"] == 4
    assert previous["micro_exceedance_delta"] == 2
    gaps = section(report, "gaps")
    assert gaps["method_uncertainty_milli"] is None
    assert gaps["analyst"] is None
    assert gaps["lab_cost_cents"] is None
    assert gaps["sample_temperature_mdeg"] is None
    basis = section(report, "basis")
    assert "latest recorded calibration" in str(basis["calibration"])
    assert "method uncertainty" in str(basis["gaps"])


def test_lab_integrity_clean_august(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    make("packaging_run", "run-aug", product_name="Edam", packed_on="2026-08-01",
         units=20, unit_weight_grams=250, shelf_life_days=60)  # fmt: skip
    make("finished_lot", "lot-aug", run="run-aug", product_name="Edam", units=20,
         unit_weight_grams=250, packed_on="2026-08-01", expires_on="2026-09-30",
         unit_price_cents=450)  # fmt: skip
    make("lab_sample", "sample-aug", source_type="lot", source_code="lot-aug",
         sampled_on="2026-08-02", sampler="Mia")  # fmt: skip
    move("lab_sample", "sample-aug", "testing")
    move("lab_sample", "sample-aug", "reported", actor=QA)
    make("lab_result", "result-aug", sample="sample-aug", analyte="moisture",
         result_value=400, limit_value=500, unit="units", passed=1)  # fmt: skip
    move("lab_result", "result-aug", "verified", actor=QA)
    make("composition_result", "comp-aug", sample_reference="ref-aug", test_type="fat",
         sampled_on="2026-08-02", result_milli=300, limit_milli=400, within_spec=1,
         lab_name="North Lab")  # fmt: skip
    make("micro_result", "micro-aug", sample_reference="ref-aug", organism="e_coli",
         sampled_on="2026-08-02", count_cfu=10, limit_cfu=100, lab_name="North Lab")  # fmt: skip
    make("allergen_swab", "swab-aug", location="filler", swabbed_on="2026-08-02",
         allergen="milk", result="pass")  # fmt: skip
    make("lab_proficiency", "prof-aug", scheme="DairyLab", round_on="2026-08-10",
         analyte="fat", assigned_milli=2000, measured_milli=2000, sd_milli=100,
         z_score_milli=0)  # fmt: skip
    make("instrument_check", "check-aug", instrument="scale", checked_on="2026-08-03",
         reference_milli=1000, reading_milli=1000, tolerance_milli=100,
         checked_by="Mia")  # fmt: skip
    make("equipment", "eq-aug", name="Scale", kind="other", location="lab",
         installed_on="2025-01-01", service_interval_days=90)  # fmt: skip
    make("calibration_record", "cal-aug", equipment="eq-aug", calibrated_on="2026-08-03",
         due_on="2027-02-03", result="pass", certificate_reference="A-1",
         provider="CalCo")  # fmt: skip
    make("retained_sample", "ret-aug", finished_lot="lot-aug", sampled_on="2026-08-02",
         quantity_grams=250, storage_location="Freezer A", retain_until="2026-10-01")  # fmt: skip
    report = lab_integrity_report(seeded, "2026-08")
    assert section(report, "samples")["pass_bp"] == 10000
    assert section(report, "samples")["verified_bp"] == 10000
    assert section(report, "composition")["within_bp"] == 10000
    assert section(report, "micro")["exceedances"] == 0
    assert section(report, "swabs")["fail_bp"] == 0
    assert section(report, "proficiency")["satisfactory_bp"] == 10000
    assert section(report, "instruments")["pass_bp"] == 10000
    calibration = section(report, "calibration")
    assert calibration["cover_bp"] == 10000
    assert _dist(calibration["interval_days"]) == (1, 184, 184, 184, 184, 184)
    assert _cell(_cell(calibration, "by_equipment"), "eq-aug")["days_left_at_period_end"] == 156
    retained = section(report, "retained")
    assert retained["overdue_disposal"] == []
    assert _cell(_cell(retained, "by_sample"), "ret-aug")["lot_share_bp"] == 500
    assert section(report, "cycle")["failure_codes"] == []
    assert section(report, "previous")["samples"] == 0


def test_lab_integrity_empty_period(seeded: SeedStore) -> None:
    report = lab_integrity_report(seeded, "2026-06")
    assert section(report, "samples")["samples"] == 0
    assert section(report, "samples")["pass_bp"] is None
    assert section(report, "composition")["within_bp"] is None
    assert section(report, "micro")["exceedance_bp"] is None
    assert section(report, "swabs")["fail_bp"] is None
    assert section(report, "proficiency")["satisfactory_bp"] is None
    assert section(report, "instruments")["pass_bp"] is None
    assert section(report, "calibration")["cover_bp"] is None
    assert section(report, "retained")["samples"] == 0
    assert section(report, "cycle")["failure_codes"] == []
    assert section(report, "gaps")["lab_cost_cents"] is None


def test_lab_integrity_cli(cli_admin: Cli) -> None:
    quality = cli_admin.group("quality")
    report = quality.json("lab-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["samples"]["samples"] == 0
    assert report["gaps"]["analyst"] is None
    text = quality.ok("lab-integrity", "2026-06").out
    assert "lab_cost_cents" in text
