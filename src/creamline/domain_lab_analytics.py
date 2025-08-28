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
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
)
from creamline.units import date_of, period_bounds

_BASIS = {
    "cohort": "recorded rows dated in period per bench; voided counted apart",
    "headroom_bp": "(limit-result)*10000//limit floor; near: comp 0..500, micro >=8000 of limit",
    "overall": "one opportunity per recorded result; proficiency action |z|>3000 milli",
    "gaps_none": "turnaround (no received/resulted stamps), analyst rates off the check bench",
}


def _num(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _lab(row: Record) -> str:
    return str(row.get("lab_name") or "unstated")


def _previous(period: str) -> str:
    year, month = int(period[:4]), int(period[5:7])
    return f"{year - (month == 1):04d}-{month - 1 or 12:02d}"


def _known_heads(rows: list[Record]) -> list[tuple[str, int]]:
    pairs = (
        (str(r["code"]), headroom_bp(_num(r, "result_milli"), _num(r, "limit_milli"))) for r in rows
    )
    return [(code, head) for code, head in pairs if head is not None]


def _composition(rows: list[Record]) -> dict[str, object]:
    def failed(row: Record) -> bool:
        return not row["within_spec"]

    heads = _known_heads(rows)
    by_type = bench_cells(rows, lambda row: str(row["test_type"]), failed)
    for name, group in grouped_by(rows, "test_type").items():
        known = [head for _, head in _known_heads(group)]
        by_type[name]["mean_headroom_bp"] = sum(known) // len(known) if known else None
        by_type[name]["min_headroom_bp"] = min(known) if known else None
    per_sample = count_by(rows, "sample_reference")
    return {
        "results": len(rows),
        "failures": sum(1 for row in rows if failed(row)),
        "failure_bp": ratio_bp_or_none(sum(1 for row in rows if failed(row)), len(rows)),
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
        return _num(row, "count_cfu") > _num(row, "limit_cfu")

    over = [row for row in rows if exceeded(row)]
    by_organism = bench_cells(rows, lambda row: str(row["organism"]), exceeded)
    for name, group in grouped_by(rows, "organism").items():
        counts = [_num(row, "count_cfu") for row in group]
        by_organism[name]["max_count_cfu"] = max(counts)
        by_organism[name]["mean_count_cfu"] = sum(counts) // len(counts)
    return {
        "results": len(rows),
        "exceedances": len(over),
        "exceedance_bp": ratio_bp_or_none(len(over), len(rows)),
        "excess_cfu": distribution(_num(row, "count_cfu") - _num(row, "limit_cfu") for row in over),
        "utilisation_bp": distribution(
            _num(row, "count_cfu") * 10000 // _num(row, "limit_cfu")
            for row in rows
            if _num(row, "limit_cfu") > 0
        ),
        "zero_limit_exceedance_codes": sorted(
            str(r["code"]) for r in over if not _num(r, "limit_cfu")
        ),
        "pathogen_exceedance_codes": sorted(
            str(r["code"]) for r in over if r["organism"] in ("listeria", "salmonella")
        ),
        "near_limit_codes": sorted(
            str(r["code"])
            for r in rows
            if _num(r, "limit_cfu") > 0
            and not exceeded(r)
            and _num(r, "count_cfu") * 10000 // _num(r, "limit_cfu") >= 8000
        ),
        "by_organism": by_organism,
        "by_lab": bench_cells(rows, _lab, exceeded),
        "repeat_samples": repeat_rows(rows, "sample_reference", exceeded),
    }


def _proficiency(rows: list[Record]) -> dict[str, object]:
    def action(row: Record) -> bool:
        return abs(_num(row, "z_score_milli")) > Z_ACTION_MILLI

    by_analyte = bench_cells(rows, lambda row: str(row["analyte"]), action)
    for name, group in grouped_by(rows, "analyte").items():
        biases = [
            (_num(r, "measured_milli") - _num(r, "assigned_milli"))
            * 10000
            // _num(r, "assigned_milli")
            for r in group
            if _num(r, "assigned_milli") > 0
        ]
        by_analyte[name]["mean_z_milli"] = sum(_num(r, "z_score_milli") for r in group) // len(
            group
        )
        by_analyte[name]["mean_relative_bias_bp"] = sum(biases) // len(biases) if biases else None
    questionable = sum(
        1 for r in rows if Z_QUESTIONABLE_MILLI < abs(_num(r, "z_score_milli")) <= Z_ACTION_MILLI
    )
    return {
        "results": len(rows),
        "action": sum(1 for row in rows if action(row)),
        "questionable": questionable,
        "action_bp": ratio_bp_or_none(sum(1 for row in rows if action(row)), len(rows)),
        "z_milli": distribution(_num(row, "z_score_milli") for row in rows),
        "abs_z_milli": distribution(abs(_num(row, "z_score_milli")) for row in rows),
        "bias_signs": {
            "positive": sum(1 for r in rows if _num(r, "z_score_milli") > 0),
            "negative": sum(1 for r in rows if _num(r, "z_score_milli") < 0),
        },
        "by_analyte": by_analyte,
        "by_scheme": bench_cells(rows, lambda row: str(row["scheme"]), action),
    }


def _deviation(row: Record) -> int:
    return _num(row, "reading_milli") - _num(row, "reference_milli")


def _instruments(store: Store, rows: list[Record], end: date) -> dict[str, object]:
    def failed(row: Record) -> bool:
        return abs(_deviation(row)) > _num(row, "tolerance_milli")

    per_instrument: dict[str, dict[str, object]] = {}
    for name, group in sorted(grouped_by(rows, "instrument").items()):
        ordered = sorted(group, key=lambda row: (str(row["checked_on"]), str(row["code"])))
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
        "checks": len(rows),
        "failures": sum(1 for row in rows if failed(row)),
        "failure_bp": ratio_bp_or_none(sum(1 for row in rows if failed(row)), len(rows)),
        "deviation_milli": distribution(_deviation(row) for row in rows),
        "tolerance_utilisation_bp": distribution(
            abs(_deviation(row)) * 10000 // _num(row, "tolerance_milli")
            for row in rows
            if _num(row, "tolerance_milli") > 0
        ),
        "zero_tolerance_checks": sum(1 for row in rows if _num(row, "tolerance_milli") == 0),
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
        by_location[name]["allergens_tested"] = len({str(row["allergen"]) for row in group})
    latest = latest_by(rows, "location", "swabbed_on", "code")
    return {
        "swabs": len(rows),
        "failures": sum(1 for row in rows if failed(row)),
        "failure_bp": ratio_bp_or_none(sum(1 for row in rows if failed(row)), len(rows)),
        "by_location": by_location,
        "by_allergen": bench_cells(rows, lambda row: str(row["allergen"]), failed),
        "repeat_fail_locations": [
            row
            for row in repeat_rows(rows, "location", failed)
            if int(str(row["nonconforming"])) >= 2
        ],
        "latest_result_failing_locations": sorted(n for n, r in latest.items() if failed(r)),
        "locations_never_passed": sorted(
            n for n, c in by_location.items() if c["nonconforming"] == c["results"]
        ),
    }


_BENCHES = (
    ("composition_result", "sampled_on", lambda row: not row["within_spec"]),
    ("micro_result", "sampled_on", lambda r: _num(r, "count_cfu") > _num(r, "limit_cfu")),
    ("allergen_swab", "swabbed_on", lambda row: row["result"] == "fail"),
    ("instrument_check", "checked_on", lambda r: abs(_deviation(r)) > _num(r, "tolerance_milli")),
    ("lab_proficiency", "round_on", lambda r: abs(_num(r, "z_score_milli")) > Z_ACTION_MILLI),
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
    previous = _overall(store, _previous(period))
    now_bp, before_bp = overall["nonconforming_bp"], previous["nonconforming_bp"]
    return period_report(
        period,
        basis=_BASIS,
        voided_in_period=voided,
        composition=_composition(rows["composition_result"]),
        micro=_micro(rows["micro_result"]),
        proficiency=_proficiency(rows["lab_proficiency"]),
        instruments=_instruments(store, rows["instrument_check"], end),
        swabs=_swabs(rows["allergen_swab"]),
        overall=overall,
        previous_period=_previous(period),
        previous_overall=previous,
        nonconforming_bp_delta=(
            None if now_bp is None or before_bp is None else int(str(now_bp)) - int(str(before_bp))
        ),
        turnaround_days=None,
    )
