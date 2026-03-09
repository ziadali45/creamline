"""Make-process period analytics: sheets, steps, timing, sequence.

Yield variance already judges what a completed batch produced; this
report judges how the make itself ran. The cohort is vat batches
started in the period (abandoned batches beside, never inside),
joined in memory to their make sheets and the sheets' steps: three
batched scans, no per-row store calls. Planned against actual
minutes is figured on done steps; skipped and pending steps are
counted beside. Sequence completeness is read against the canonical
step names a sheet should carry, so a sheet that never recorded its
brine step is named rather than averaged away. The previous period
is the same cohort rule one month earlier.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_make_cells import (
    done_steps,
    maker_cells,
    step_cells,
    style_cells,
    timing_counts,
    vat_cells,
    weekday_cells,
)
from creamline.report_envelope import analytics_report
from creamline.specs_vats import MAKE_STEPS
from creamline.store_api import Store
from creamline.summaries import (
    count_where,
    distribution,
    grouped_by,
    in_period,
    pick,
    ratio_bp_or_none,
    repeat_names,
    sorted_codes,
    sorted_counts,
)
from creamline.units import delta_bp, int_field, per_of, previous_period

_MAKE_BASIS = {
    "cohort": "vat_batch started_on in period; abandoned beside, sheets/steps joined by code",
    "timing": "planned against actual minutes on done steps; skipped and pending counted beside",
    "sequence": "step names against the canonical sequence; missing/repeated named per sheet",
    "readings": "temperature and pH means cover steps that recorded them, coverage stated beside",
    "gaps": "step timestamps, operator, target temperature/pH, verification date unrecorded",
}
_MAKE_GAPS = dict.fromkeys(
    (
        "step_started_at",
        "step_operator",
        "target_temperature_mdeg",
        "target_ph_milli",
        "sheet_verified_on",
    )
)


def _cohort(
    store: Store, period: str
) -> tuple[list[Record], list[Record], list[Record], list[Record]]:
    """Batches started in period, abandoned beside, with sheets/steps.

    Returns (kept batches, abandoned batches, sheets, joined steps).
    A sheet whose batch is outside the cohort never enters; a step
    whose sheet is outside never enters either.
    """
    dated = in_period(store.all_records("vat_batch"), "started_on", period)
    kept = [row for row in dated if row["status"] != "abandoned"]
    abandoned = [row for row in dated if row["status"] == "abandoned"]
    batch_by_code = {str(row["code"]): row for row in kept}
    sheets = [row for row in store.all_records("make_sheet") if str(row["batch"]) in batch_by_code]
    sheet_by_code = {str(row["code"]): row for row in sheets}
    joined: list[Record] = []
    for step in store.all_records("make_step"):
        sheet = sheet_by_code.get(str(step["sheet"]))
        if sheet is None:
            continue
        batch = batch_by_code[str(sheet["batch"])]
        joined.append(
            {
                **step,
                "batch": batch["code"],
                "maker": sheet["maker"],
                "style": batch["cheese_style"],
                "vat": batch["vat"],
                "started_on": batch["started_on"],
            }
        )
    return kept, abandoned, sheets, joined


def _headline(
    kept: list[Record], abandoned: list[Record], sheets: list[Record], joined: list[Record]
) -> dict[str, object]:
    done_count = count_where(joined, "status", "done")
    timing = timing_counts(joined)
    sheet_batches = {str(row["batch"]) for row in sheets}
    step_sheets = {str(row["sheet"]) for row in joined}
    verified = count_where(sheets, "status", "verified")
    return {
        "batches": len(kept),
        "abandoned_batches": len(abandoned),
        "batches_by_status": sorted_counts(kept, "status"),
        "sheets": len(sheets),
        "sheets_by_status": sorted_counts(sheets, "status"),
        "sheets_verified": verified,
        "verified_share_bp": ratio_bp_or_none(verified, len(sheets)),
        "steps": len(joined),
        "steps_done": done_count,
        "steps_skipped": count_where(joined, "status", "skipped"),
        "steps_pending": count_where(joined, "status", "pending"),
        "done_share_bp": ratio_bp_or_none(done_count, len(joined)),
        **timing,
        "mean_steps_per_sheet_x100": per_of(len(joined), len(sheets), 100),
        "mean_actual_minutes": per_of(int(str(timing["actual_minutes"])), done_count),
        "batches_without_sheet": sorted_codes(
            kept, lambda row: str(row["code"]) not in sheet_batches
        ),
        "sheets_without_steps": sorted_codes(
            sheets, lambda row: str(row["code"]) not in step_sheets
        ),
        "makers": len({str(row["maker"]) for row in sheets}),
        "styles": len({str(row["cheese_style"]) for row in kept}),
        "vats_used": len({str(row["vat"]) for row in kept}),
    }


def _sequence(sheets: list[Record], joined: list[Record]) -> dict[str, object]:
    """Canonical-sequence completeness, named per sheet where short."""
    by_sheet = grouped_by(joined, "sheet")
    missing_by_step: dict[str, int] = {name: 0 for name in MAKE_STEPS}
    incomplete: list[str] = []
    repeated: list[str] = []
    out_of_order: list[str] = []
    sequence_gaps: list[str] = []
    complete = 0
    for sheet in sheets:
        steps = sorted(
            by_sheet.get(str(sheet["code"]), []), key=lambda row: int_field(row, "sequence")
        )
        names = [str(row["step_name"]) for row in steps]
        missing = [name for name in MAKE_STEPS if name not in names]
        for name in missing:
            missing_by_step[name] += 1
        if missing:
            incomplete.append(str(sheet["code"]))
        else:
            complete += 1
        if len(set(names)) != len(names):
            repeated.append(str(sheet["code"]))
        canonical = [MAKE_STEPS.index(name) for name in names if name in MAKE_STEPS]
        if canonical != sorted(canonical):
            out_of_order.append(str(sheet["code"]))
        positions = [int_field(row, "sequence") for row in steps]
        if positions != list(range(1, len(positions) + 1)):
            sequence_gaps.append(str(sheet["code"]))
    return {
        "canonical_steps": list(MAKE_STEPS),
        "sheets_complete": complete,
        "complete_share_bp": ratio_bp_or_none(complete, len(sheets)),
        "sheets_incomplete": sorted(incomplete),
        "missing_by_step": missing_by_step,
        "sheets_repeated_step": sorted(repeated),
        "sheets_out_of_order": sorted(out_of_order),
        "sheets_sequence_gap": sorted(sequence_gaps),
        "steps_per_sheet": distribution(
            len(by_sheet.get(str(sheet["code"]), [])) for sheet in sheets
        ),
    }


def _timing_detail(joined: list[Record]) -> dict[str, object]:
    """Per-step variance: overruns named, exact and unplanned apart."""
    done = done_steps(joined)
    variances = [
        int_field(row, "actual_minutes") - int_field(row, "planned_minutes") for row in done
    ]
    overrun = [
        row for row in done if int_field(row, "actual_minutes") > int_field(row, "planned_minutes")
    ]
    ranked = sorted(
        overrun,
        key=lambda row: (
            -(int_field(row, "actual_minutes") - int_field(row, "planned_minutes")),
            str(row["code"]),
        ),
    )
    return {
        "variance_minutes": distribution(variances),
        "steps_overrun": len(overrun),
        "steps_exact_plan": sum(1 for value in variances if value == 0),
        "steps_underrun": sum(1 for value in variances if value < 0),
        "largest_overruns": [
            {
                "step": row["code"],
                "sheet": row["sheet"],
                "step_name": row["step_name"],
                "overrun_minutes": int_field(row, "actual_minutes")
                - int_field(row, "planned_minutes"),
            }
            for row in ranked[:5]
        ],
        "done_without_plan": sorted_codes(done, lambda row: int_field(row, "planned_minutes") == 0),
        "done_without_actual": sorted_codes(
            done, lambda row: int_field(row, "actual_minutes") == 0
        ),
        "skipped_step_names": sorted_counts(
            [row for row in joined if row["status"] == "skipped"], "step_name"
        ),
        "pending_step_names": sorted_counts(
            [row for row in joined if row["status"] == "pending"], "step_name"
        ),
        "repeat_makers": repeat_names(
            {maker: len(group) for maker, group in grouped_by(joined, "maker").items()}
        ),
    }


def _readings(joined: list[Record]) -> dict[str, object]:
    """Temperature/pH coverage and spread over cohort steps."""
    temperatures = [
        int_field(row, "temperature_mdeg")
        for row in joined
        if row.get("temperature_mdeg") is not None
    ]
    ph_values = [int_field(row, "ph_milli") for row in joined if row.get("ph_milli") is not None]
    return {
        "temperature_recorded": len(temperatures),
        "temperature_coverage_bp": ratio_bp_or_none(len(temperatures), len(joined)),
        "temperature_mdeg": distribution(temperatures),
        "ph_recorded": len(ph_values),
        "ph_coverage_bp": ratio_bp_or_none(len(ph_values), len(joined)),
        "ph_milli": distribution(ph_values),
        "steps_without_readings": sorted_codes(
            joined,
            lambda row: row.get("temperature_mdeg") is None and row.get("ph_milli") is None,
        ),
    }


def _previous(store: Store, period: str, headline: dict[str, object]) -> dict[str, object]:
    """Same cohort one month earlier: counts and timing deltas."""
    prior = previous_period(period)
    prior_headline = _headline(*_cohort(store, prior))
    actual = int(str(prior_headline["actual_minutes"]))
    return {
        "period": prior,
        **pick(
            prior_headline,
            "batches",
            "sheets",
            "steps",
            "done_share_bp",
            "overrun_bp",
            "actual_minutes",
        ),
        "batches_delta": int(str(headline["batches"])) - int(str(prior_headline["batches"])),
        "steps_delta": int(str(headline["steps"])) - int(str(prior_headline["steps"])),
        "actual_delta_bp": delta_bp(int(str(headline["actual_minutes"])), actual),
    }


def make_process_report(store: Store, period: str) -> dict[str, object]:
    """Make sheets and steps for batches started in a YYYY-MM period."""
    kept, abandoned, sheets, joined = _cohort(store, period)
    headline = _headline(kept, abandoned, sheets, joined)
    make_sections: dict[str, object] = {
        "headline": headline,
        "by_step": step_cells(joined, len(sheets)),
        "by_maker": maker_cells(joined, sheets),
        "by_style": style_cells(joined),
        "by_vat": vat_cells(joined),
        "by_weekday": weekday_cells(joined),
        "sequence": _sequence(sheets, joined),
        "timing": _timing_detail(joined),
        "readings": _readings(joined),
        "previous_period": _previous(store, period, headline),
    }
    return analytics_report(period, _MAKE_BASIS, make_sections, gaps=_MAKE_GAPS)
