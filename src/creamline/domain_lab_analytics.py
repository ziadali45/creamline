"""Lab nonconformance: margins to limit, repeats, drift, bias.

Recorded rows dated in the period are each bench's cohort; voided rows
count apart, never in a denominator. Composition and micro are maximum
specifications: headroom is (limit-result) bp of the limit, floor-divided,
negative is excess, zero limits named apart. Proficiency action is |z|
beyond 3000 milli, questionable 2000. Gaps: no bench stores received or
resulted stamps -- only sampled, round, checked, swabbed dates -- so
turnaround is None, never estimated from sampling; only checks name
an analyst, so analyst rates exist for that bench alone.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_quality_lab import (
    Z_ACTION_MILLI,
    Z_QUESTIONABLE_MILLI,
    bench_cell,
    bench_cells,
    headroom_bp,
    repeat_rows,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distinct_of,
    distribution,
    grouped_by,
    latest_by,
    ordered_by,
    period_rows,
    ratio_bp_or_none,
)
from creamline.units import date_of, int_field, mean_of, period_bounds, previous_period

_LAB_BASIS = {
    "cohort": "recorded rows dated in period per bench; voided counted apart",
    "headroom_bp": "(limit-result)*10000//limit floor; near: comp 0..500, micro >=8000 of limit",
    "overall": "one opportunity per recorded result; zero-tolerance checks pass only at 0",
    "gaps_none": "turnaround (no received/resulted stamps), analyst rates off the check bench",
}


def _lab(row: Record) -> str:
    return str(row.get("lab_name") or "unstated")


def _known_heads(rows: list[Record]) -> list[tuple[str, int]]:
    pairs = (
        (str(r["code"]), headroom_bp(int_field(r, "result_milli"), int_field(r, "limit_milli")))
        for r in rows
    )
    return [(code, head) for code, head in pairs if head is not None]


def _composition(rows: list[Record]) -> dict[str, object]:
    def failed(row: Record) -> bool:
        return not row["within_spec"]

    heads = _known_heads(rows)
    by_type = bench_cells(rows, lambda row: str(row["test_type"]), failed)
    for name, group in grouped_by(rows, "test_type").items():
        known = [head for _, head in _known_heads(group)]
        by_type[name]["mean_headroom_bp"] = mean_of(known)
        by_type[name]["min_headroom_bp"] = min(known) if known else None
    per_sample = count_by(rows, "sample_reference")
    return {
        **bench_cell(rows, failed),
        "headroom_bp": distribution(head for _, head in heads),
        "zero_limit_results": len(rows) - len(heads),
        "near_limit_codes": [
            code for code, head in sorted(heads, key=lambda pair: pair[1]) if 0 <= head <= 500
        ],
        "by_test_type": by_type,
        "by_lab": bench_cells(rows, _lab, failed),
        "results_per_sample": distribution(per_sample.values()),
        "repeat_samples": repeat_rows(rows, "sample_reference", failed),
    }


def _micro(rows: list[Record]) -> dict[str, object]:
    def exceeded(row: Record) -> bool:
        return int_field(row, "count_cfu") > int_field(row, "limit_cfu")

    over = [row for row in rows if exceeded(row)]
    by_organism = bench_cells(rows, lambda row: str(row["organism"]), exceeded)
    for name, group in grouped_by(rows, "organism").items():
        counts = [int_field(row, "count_cfu") for row in group]
        by_organism[name]["max_count_cfu"] = max(counts)
        by_organism[name]["mean_count_cfu"] = sum(counts) // len(counts)
    return {
        **bench_cell(rows, exceeded),
        "excess_cfu": distribution(
            int_field(row, "count_cfu") - int_field(row, "limit_cfu") for row in over
        ),
        "utilisation_bp": distribution(
            int_field(row, "count_cfu") * 10000 // int_field(row, "limit_cfu")
            for row in rows
            if int_field(row, "limit_cfu") > 0
        ),
        "zero_limit_exceedance_codes": sorted(
            str(r["code"]) for r in over if not int_field(r, "limit_cfu")
        ),
        "pathogen_exceedance_codes": sorted(
            str(r["code"]) for r in over if r["organism"] in ("listeria", "salmonella")
        ),
        "near_limit_codes": sorted(
            str(r["code"])
            for r in rows
            if int_field(r, "limit_cfu") > 0
            and not exceeded(r)
            and int_field(r, "count_cfu") * 10000 // int_field(r, "limit_cfu") >= 8000
        ),
        "by_organism": by_organism,
        "by_lab": bench_cells(rows, _lab, exceeded),
        "repeat_samples": repeat_rows(rows, "sample_reference", exceeded),
    }


def _proficiency(rows: list[Record]) -> dict[str, object]:
    def action(row: Record) -> bool:
        return abs(int_field(row, "z_score_milli")) > Z_ACTION_MILLI

    by_analyte = bench_cells(rows, lambda row: str(row["analyte"]), action)
    for name, group in grouped_by(rows, "analyte").items():
        biases = [
            (int_field(r, "measured_milli") - int_field(r, "assigned_milli"))
            * 10000
            // int_field(r, "assigned_milli")
            for r in group
            if int_field(r, "assigned_milli") > 0
        ]
        by_analyte[name]["mean_z_milli"] = sum(int_field(r, "z_score_milli") for r in group) // len(
            group
        )
        by_analyte[name]["mean_relative_bias_bp"] = mean_of(biases)
    questionable = sum(
        1
        for r in rows
        if Z_QUESTIONABLE_MILLI < abs(int_field(r, "z_score_milli")) <= Z_ACTION_MILLI
    )
    return {
        **bench_cell(rows, action),
        "questionable": questionable,
        "z_milli": distribution(int_field(row, "z_score_milli") for row in rows),
        "abs_z_milli": distribution(abs(int_field(row, "z_score_milli")) for row in rows),
        "bias_signs": {
            "positive": sum(1 for r in rows if int_field(r, "z_score_milli") > 0),
            "negative": sum(1 for r in rows if int_field(r, "z_score_milli") < 0),
        },
        "by_analyte": by_analyte,
        "by_scheme": bench_cells(rows, lambda row: str(row["scheme"]), action),
    }


def _deviation(row: Record) -> int:
    return int_field(row, "reading_milli") - int_field(row, "reference_milli")


def _instruments(store: Store, rows: list[Record], end: date) -> dict[str, object]:
    def failed(row: Record) -> bool:
        return abs(_deviation(row)) > int_field(row, "tolerance_milli")

    per_instrument: dict[str, dict[str, object]] = {}
    for name, group in sorted(grouped_by(rows, "instrument").items()):
        ordered = ordered_by(group, "checked_on")
        deviations = [_deviation(row) for row in ordered]
        per_instrument[name] = {
            "checks": len(group),
            "failures": sum(1 for row in group if failed(row)),
            "mean_deviation_milli": sum(deviations) // len(deviations),
            "drift_change_milli": deviations[-1] - deviations[0],
            "max_abs_deviation_milli": max(abs(dev) for dev in deviations),
        }
    history = [
        r
        for r in store.all_records("instrument_check")
        if r["status"] == "recorded" and str(r["checked_on"]) <= end.isoformat()
    ]
    latest = latest_by(history, "instrument", "checked_on", "code")
    stale = [
        {
            "instrument": name,
            "last_checked_on": row["checked_on"],
            "days_since_check": (end - (date_of(row["checked_on"]) or end)).days,
        }
        for name, row in latest.items()
        if (end - (date_of(row["checked_on"]) or end)).days > 30
    ]
    checked = {str(row["instrument"]) for row in rows}
    return {
        **bench_cell(rows, failed),
        "deviation_milli": distribution(_deviation(row) for row in rows),
        "tolerance_utilisation_bp": distribution(
            abs(_deviation(row)) * 10000 // int_field(row, "tolerance_milli")
            for row in rows
            if int_field(row, "tolerance_milli") > 0
        ),
        "per_instrument": per_instrument,
        "by_checker": bench_cells(
            rows, lambda row: str(row.get("checked_by") or "unstated"), failed
        ),
        "unchecked_in_period": sorted(set(latest) - checked),
        "stale_over_30d": sorted(stale, key=lambda row: -int(str(row["days_since_check"]))),
    }


def _swabs(rows: list[Record]) -> dict[str, object]:
    def failed(row: Record) -> bool:
        return row["result"] == "fail"

    by_location = bench_cells(rows, lambda row: str(row["location"]), failed)
    for name, group in grouped_by(rows, "location").items():
        by_location[name]["allergens_tested"] = distinct_of(group, "allergen")
    latest = latest_by(rows, "location", "swabbed_on", "code")
    return {
        **bench_cell(rows, failed),
        "by_location": by_location,
        "by_allergen": bench_cells(rows, lambda row: str(row["allergen"]), failed),
        "repeat_fail_locations": [
            row
            for row in repeat_rows(rows, "location", failed)
            if int(str(row["nonconforming"])) >= 2
        ],
        "latest_result_failing_locations": sorted(n for n, r in latest.items() if failed(r)),
    }


_BENCHES = (
    ("composition_result", "sampled_on", lambda row: not row["within_spec"]),
    ("micro_result", "sampled_on", lambda r: int_field(r, "count_cfu") > int_field(r, "limit_cfu")),
    ("allergen_swab", "swabbed_on", lambda row: row["result"] == "fail"),
    (
        "instrument_check",
        "checked_on",
        lambda r: abs(_deviation(r)) > int_field(r, "tolerance_milli"),
    ),
    ("lab_proficiency", "round_on", lambda r: abs(int_field(r, "z_score_milli")) > Z_ACTION_MILLI),
)


def _overall(store: Store, period: str) -> dict[str, object]:
    per_bench = {
        entity: bench_cell(
            period_rows(store, entity, field, period, only_statuses=("recorded",)), bad
        )
        for entity, field, bad in _BENCHES
    }
    opportunities = sum(int(str(cell["results"])) for cell in per_bench.values())
    nonconforming = sum(int(str(cell["nonconforming"])) for cell in per_bench.values())
    return {
        "opportunities": opportunities,
        "nonconforming": nonconforming,
        "nonconforming_bp": ratio_bp_or_none(nonconforming, opportunities),
        "per_bench": per_bench,
    }


def lab_nonconformance_report(store: Store, period: str) -> dict[str, object]:
    """Margins, repeats, drift and bias across the five lab benches."""
    _, end = period_bounds(period)
    rows, voided = {}, {}
    for entity, field, _ in _BENCHES:
        rows[entity] = period_rows(store, entity, field, period, only_statuses=("recorded",))
        voided[entity] = len(period_rows(store, entity, field, period, only_statuses=("void",)))
    overall = _overall(store, period)
    previous = _overall(store, previous_period(period))
    now_bp, before_bp = overall["nonconforming_bp"], previous["nonconforming_bp"]
    lab_sections: dict[str, object] = {
        "voided_in_period": voided,
        "composition": _composition(rows["composition_result"]),
        "micro": _micro(rows["micro_result"]),
        "proficiency": _proficiency(rows["lab_proficiency"]),
        "instruments": _instruments(store, rows["instrument_check"], end),
        "swabs": _swabs(rows["allergen_swab"]),
        "overall": overall,
        "previous_period": previous_period(period),
        "previous_overall": previous,
        "nonconforming_bp_delta": (
            None if now_bp is None or before_bp is None else int(str(now_bp)) - int(str(before_bp))
        ),
        "turnaround_days": None,
    }
    return analytics_report(period, _LAB_BASIS, lab_sections)
