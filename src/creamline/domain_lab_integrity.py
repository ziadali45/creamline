"""Lab integrity: samples, bench results, instruments, and cover agreed.

Lab quality states proficiency bands and drift, calibration
analytics state cohort cover, and nonconformance states margins.
None agrees the whole period: whether samples produced verified
results, whether composition/micro/swab failures cluster, whether
proficiency bias matches instrument drift, and whether retained
samples and calibrated equipment still stand at period end.
Method uncertainty, analyst, and lab cost are not recorded.
"""

from __future__ import annotations

from typing import cast

from creamline.declarations import Record
from creamline.domain_lab_bench_sections import (
    calibration_cells,
    instrument_cells,
    proficiency_cells,
    retained_cells,
)
from creamline.domain_lab_sections import composition_cells, micro_cells, sample_cells, swab_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import int_field, period_bounds, previous_period

_LAB_BASIS = {
    "cohort": "samples, composition, micro, swabs, proficiency, instrument "
    "checks, and calibrations dated in the period; retained sampled in it",
    "samples": "live lab results for period samples; headroom under the limit",
    "composition": "recorded results, within-spec flag against the limit",
    "micro": "recorded counts against limits; zero-limit exceedances named",
    "proficiency": "z bands at two and three; bias measured minus assigned",
    "instruments": "deviation reading minus reference against tolerance; "
    "drift change latest minus first check in period",
    "calibration": "latest recorded calibration on/before period end per "
    "non-retired equipment decides covered, expired, failed, or never",
    "retained": "quantity against finished-lot grams; stored past retain-until overdue",
    "previous": "sample pass, composition within, micro exceedances, and "
    "instrument failures derived the same way over the previous period",
    "gaps": "method uncertainty, analyst, and lab cost unrecorded, None",
}

_LAB_GAPS = {
    "method_uncertainty_milli": None,
    "analyst": None,
    "lab_cost_cents": None,
    "sample_temperature_mdeg": None,
}


def _lab_headline(
    samples: list[Record],
    results: list[Record],
    composition: list[Record],
    micro: list[Record],
    checks: list[Record],
    period: str,
) -> dict[str, int]:
    period_samples = in_period(samples, "sampled_on", period)
    sample_codes = {str(row["code"]) for row in period_samples}
    live_results = [
        row for row in results if str(row["sample"]) in sample_codes and row["status"] != "void"
    ]
    period_composition = [
        row for row in in_period(composition, "sampled_on", period) if row["status"] == "recorded"
    ]
    period_micro = [
        row for row in in_period(micro, "sampled_on", period) if row["status"] == "recorded"
    ]
    period_checks = [
        row for row in in_period(checks, "checked_on", period) if row["status"] == "recorded"
    ]
    return {
        "samples": len(period_samples),
        "result_passes": sum(1 for row in live_results if int_field(row, "passed")),
        "results": len(live_results),
        "composition_within": sum(1 for row in period_composition
                                  if int_field(row, "within_spec")),
        "composition_results": len(period_composition),
        "micro_exceedances": sum(1 for row in period_micro
                                 if int_field(row, "count_cfu") > int_field(row, "limit_cfu")),
        "instrument_failures": sum(
            1 for row in period_checks
            if abs(int_field(row, "reading_milli") - int_field(row, "reference_milli"))
            > int_field(row, "tolerance_milli")),
    }  # fmt: skip


def lab_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Sample, bench, instrument, calibration, and retained agreement."""
    lab_start, lab_end = period_bounds(period)
    all_samples = store.all_records("lab_sample")
    samples = in_period(all_samples, "sampled_on", period)
    all_results = store.all_records("lab_result")
    composition = store.all_records("composition_result")
    micro = store.all_records("micro_result")
    swabs = store.all_records("allergen_swab")
    proficiency = store.all_records("lab_proficiency")
    checks = store.all_records("instrument_check")
    equipment = store.all_records("equipment")
    calibrations = store.all_records("calibration_record")
    retained = store.all_records("retained_sample")
    lots = {str(row["code"]): row for row in store.all_records("finished_lot")}
    headline = _lab_headline(all_samples, all_results, composition, micro, checks, period)
    previous = _lab_headline(
        all_samples, all_results, composition, micro, checks, previous_period(period)
    )
    sample_section = sample_cells(samples, all_results)
    composition_section = composition_cells(composition, lab_start, lab_end)
    micro_section = micro_cells(micro, lab_start, lab_end)
    proficiency_section = proficiency_cells(proficiency, lab_start, lab_end)
    instrument_section = instrument_cells(checks, lab_start, lab_end)
    calibration_section = calibration_cells(equipment, calibrations, lab_start, lab_end)
    lab_sections: dict[str, object] = {
        "samples": sample_section,
        "composition": composition_section,
        "micro": micro_section,
        "swabs": swab_cells(swabs, lab_start, lab_end),
        "proficiency": proficiency_section,
        "instruments": instrument_section,
        "calibration": calibration_section,
        "retained": retained_cells(retained, lots, lab_start, lab_end),
        "cycle": {
            "samples": headline["samples"],
            "result_pass_bp": sample_section["pass_bp"],
            "composition_within_bp": composition_section["within_bp"],
            "micro_exceedances": micro_section["exceedances"],
            "proficiency_action_codes": proficiency_section["action_codes"],
            "instrument_failures": instrument_section["failed"],
            "calibration_cover_bp": calibration_section["cover_bp"],
            "failure_codes": sorted(
                cast("list[str]", sample_section["failed_result_codes"])
                + cast("list[str]", composition_section["out_of_spec_codes"])
                + cast("list[str]", micro_section["exceedance_codes"])
            ),
        },
        "previous": previous_section(
            period,
            previous,
            samples_delta=headline["samples"] - previous["samples"],
            micro_exceedance_delta=headline["micro_exceedances"] - previous["micro_exceedances"],
        ),
    }
    return analytics_report(period, _LAB_BASIS, lab_sections, gaps=dict(_LAB_GAPS))
