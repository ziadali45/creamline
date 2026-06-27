"""Sample, composition, micro, and swab cells for lab integrity."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_quality_lab import headroom_bp
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of, int_field


def lab_day(row: Record, field: str) -> date:
    parsed = date_of(row.get(field))
    if parsed is None:
        raise ValueError(f"{row.get('code')!r} has no {field} date")
    return parsed


def sample_cells(samples: list[Record], results: list[Record]) -> dict[str, object]:
    sample_codes = {str(row["code"]) for row in samples}
    own_results = [row for row in results if str(row["sample"]) in sample_codes]
    live_results = [row for row in own_results if row["status"] != "void"]
    passed = [row for row in live_results if int_field(row, "passed")]
    verified = [row for row in live_results if row["status"] == "verified"]
    results_by_sample = grouped_by(live_results, "sample")
    by_analyte: dict[str, object] = {}
    for analyte, rows in sorted(grouped_by(live_results, "analyte").items()):
        analyte_passed = sum(1 for row in rows if int_field(row, "passed"))
        by_analyte[analyte] = {
            "results": len(rows), "passed": analyte_passed,
            "pass_bp": ratio_bp_or_none(analyte_passed, len(rows)),
            "headroom_bp": distribution(
                value for row in rows
                if (value := headroom_bp(int_field(row, "result_value"),
                                         int_field(row, "limit_value"))) is not None),
            "verified": sum(1 for row in rows if row["status"] == "verified"),
        }  # fmt: skip
    sample_rows: dict[str, object] = {}
    for row in sorted(samples, key=lambda item: str(item["code"])):
        own = results_by_sample.get(str(row["code"]), [])
        sample_rows[str(row["code"])] = {
            "source_type": str(row["source_type"]), "source_code": str(row["source_code"]),
            "sampled_on": str(row["sampled_on"]), "status": str(row["status"]),
            "sampler": row.get("sampler"), "results": len(own),
            "passed": sum(1 for item in own if int_field(item, "passed")),
            "failed": sum(1 for item in own if not int_field(item, "passed")),
            "verified": sum(1 for item in own if item["status"] == "verified"),
            "analytes": sorted({str(item["analyte"]) for item in own}),
        }  # fmt: skip
    return {
        "samples": len(samples), "samples_by_status": count_by(samples, "status"),
        "samples_by_source": count_by(samples, "source_type"),
        "samplers": sorted({str(row["sampler"]) for row in samples if row.get("sampler")}),
        "results": len(live_results), "results_by_status": count_by(live_results, "status"),
        "passed": len(passed), "failed": len(live_results) - len(passed),
        "pass_bp": ratio_bp_or_none(len(passed), len(live_results)),
        "verified": len(verified),
        "verified_bp": ratio_bp_or_none(len(verified), len(live_results)),
        "headroom_bp": distribution(
            value for row in live_results
            if (value := headroom_bp(int_field(row, "result_value"),
                                     int_field(row, "limit_value"))) is not None),
        "samples_without_results": sorted(
            code for code in sample_codes if code not in results_by_sample),
        "reported_without_verified": sorted(
            str(row["code"]) for row in samples if row["status"] == "reported"
            and not any(item["status"] == "verified"
                        for item in results_by_sample.get(str(row["code"]), []))),
        "failed_result_codes": sorted(str(row["code"]) for row in live_results
                                      if not int_field(row, "passed")),
        "by_analyte": by_analyte, "by_sample": sample_rows,
    }  # fmt: skip


def composition_cells(results: list[Record], start: date, end: date) -> dict[str, object]:
    period_results = [
        row
        for row in results
        if row["status"] == "recorded" and start <= lab_day(row, "sampled_on") <= end
    ]
    within = [row for row in period_results if int_field(row, "within_spec")]
    by_test: dict[str, object] = {}
    for test_type, rows in sorted(grouped_by(period_results, "test_type").items()):
        test_within = sum(1 for row in rows if int_field(row, "within_spec"))
        by_test[test_type] = {
            "results": len(rows), "within_spec": test_within,
            "within_bp": ratio_bp_or_none(test_within, len(rows)),
            "headroom_bp": distribution(
                value for row in rows
                if (value := headroom_bp(int_field(row, "result_milli"),
                                         int_field(row, "limit_milli"))) is not None),
            "labs": sorted({str(row["lab_name"]) for row in rows if row.get("lab_name")}),
        }  # fmt: skip
    return {
        "results": len(period_results), "within_spec": len(within),
        "out_of_spec": len(period_results) - len(within),
        "within_bp": ratio_bp_or_none(len(within), len(period_results)),
        "headroom_bp": distribution(
            value for row in period_results
            if (value := headroom_bp(int_field(row, "result_milli"),
                                     int_field(row, "limit_milli"))) is not None),
        "out_of_spec_codes": sorted(str(row["code"]) for row in period_results
                                    if not int_field(row, "within_spec")),
        "sample_references": len({str(row["sample_reference"]) for row in period_results}),
        "labs": sorted({str(row["lab_name"]) for row in period_results if row.get("lab_name")}),
        "by_test_type": by_test,
    }  # fmt: skip


def micro_cells(results: list[Record], start: date, end: date) -> dict[str, object]:
    period_results = [
        row
        for row in results
        if row["status"] == "recorded" and start <= lab_day(row, "sampled_on") <= end
    ]
    exceedances = [
        row for row in period_results if int_field(row, "count_cfu") > int_field(row, "limit_cfu")
    ]
    by_organism: dict[str, object] = {}
    for organism, rows in sorted(grouped_by(period_results, "organism").items()):
        organism_exceedances = [
            row for row in rows if int_field(row, "count_cfu") > int_field(row, "limit_cfu")
        ]
        by_organism[organism] = {
            "results": len(rows), "exceedances": len(organism_exceedances),
            "exceedance_bp": ratio_bp_or_none(len(organism_exceedances), len(rows)),
            "count_cfu": distribution(int_field(row, "count_cfu") for row in rows),
            "excess_cfu": sum(int_field(row, "count_cfu") - int_field(row, "limit_cfu")
                              for row in organism_exceedances),
        }  # fmt: skip
    return {
        "results": len(period_results), "exceedances": len(exceedances),
        "exceedance_bp": ratio_bp_or_none(len(exceedances), len(period_results)),
        "exceedance_codes": sorted(str(row["code"]) for row in exceedances),
        "zero_limit_exceedances": sorted(
            str(row["code"]) for row in exceedances if int_field(row, "limit_cfu") == 0),
        "sample_references": len({str(row["sample_reference"]) for row in period_results}),
        "labs": sorted({str(row["lab_name"]) for row in period_results if row.get("lab_name")}),
        "by_organism": by_organism,
    }  # fmt: skip


def swab_cells(swabs: list[Record], start: date, end: date) -> dict[str, object]:
    period_swabs = [
        row
        for row in swabs
        if row["status"] == "recorded" and start <= lab_day(row, "swabbed_on") <= end
    ]
    failed = [row for row in period_swabs if row["result"] == "fail"]
    by_location: dict[str, object] = {}
    for location, rows in sorted(grouped_by(period_swabs, "location").items()):
        location_failed = sum(1 for row in rows if row["result"] == "fail")
        by_location[location] = {
            "swabs": len(rows), "failed": location_failed,
            "fail_bp": ratio_bp_or_none(location_failed, len(rows)),
            "allergens": sorted({str(row["allergen"]) for row in rows}),
        }  # fmt: skip
    return {
        "swabs": len(period_swabs), "failed": len(failed),
        "fail_bp": ratio_bp_or_none(len(failed), len(period_swabs)),
        "failed_codes": sorted(str(row["code"]) for row in failed),
        "failed_with_action": sorted(str(row["code"]) for row in failed
                                     if str(row.get("corrective_action") or "").strip()),
        "by_allergen": count_by(period_swabs, "allergen"),
        "failed_by_allergen": count_by(failed, "allergen"),
        "by_location": by_location,
    }  # fmt: skip
