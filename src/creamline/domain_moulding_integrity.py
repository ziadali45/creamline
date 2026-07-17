"""Moulding integrity: runs, press cycles, brine, and immersions agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_moulding_agreement import bbatch_cells, bimmersion_cells, btest_cells
from creamline.domain_moulding_sections import mrun_cells, pcycle_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_MOULDING_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "moulding_run": "period by moulded_on, grouped by batch, sums of "
    "mould_count, wheel_weight_grams, total_grams",
    "press_cycle": "period by whole register, grouped by run, sums of "
    "sequence, pressure_kpa, minutes, actual_minutes",
    "brine_batch": "period by made_on, grouped by status, sums of "
    "concentration_bp, volume_ml, reuse_count, max_reuses",
    "brine_immersion": "period by immersed_on, grouped by brine, sums of "
    "wheel_count, planned_hours",
    "brine_test": "period by tested_on, grouped by brine, sums of "
    "concentration_bp, salt_added_grams",
    "press_cycle_agreement": "press_cycle grouped by run against every moulding_run; "
    "childless parents named",
    "brine_immersion_agreement": "brine_immersion grouped by brine against every "
    "brine_batch; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "wheel_moisture_bp, press_energy_kwh, "
    "brine_disposal_cents, operator_minutes None; no record carries them",
}

_MOULDING_GAPS = {
    "wheel_moisture_bp": None, "press_energy_kwh": None, "brine_disposal_cents": None,
    "operator_minutes": None,
}  # fmt: skip


def _moulding_headline(
    moulding_run: list[Record],
    press_cycle: list[Record],
    brine_batch: list[Record],
    brine_immersion: list[Record],
    brine_test: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "moulding_run_count": len(in_period(moulding_run, "moulded_on", period)),
        "moulding_run_mould_count": sum(
            int_field(r, "mould_count") for r in in_period(moulding_run, "moulded_on", period)
        ),
        "press_cycle_count": len(press_cycle),
        "press_cycle_sequence": total_of(press_cycle, "sequence"),
        "brine_batch_count": len(in_period(brine_batch, "made_on", period)),
        "brine_batch_concentration_bp": sum(
            int_field(r, "concentration_bp") for r in in_period(brine_batch, "made_on", period)
        ),
        "brine_immersion_count": len(in_period(brine_immersion, "immersed_on", period)),
        "brine_immersion_wheel_count": sum(
            int_field(r, "wheel_count") for r in in_period(brine_immersion, "immersed_on", period)
        ),
        "brine_test_count": len(in_period(brine_test, "tested_on", period)),
        "brine_test_concentration_bp": sum(
            int_field(r, "concentration_bp") for r in in_period(brine_test, "tested_on", period)
        ),
    }


def _press_cycle_agreement(
    moulding_run: list[Record], press_cycle: list[Record]
) -> dict[str, object]:
    press_cycle_by_parent = grouped_by(press_cycle, "run")
    moulding_run_codes = sorted(str(r["code"]) for r in moulding_run)
    press_cycle_with = sorted(c for c in moulding_run_codes if c in press_cycle_by_parent)
    press_cycle_without = sorted(c for c in moulding_run_codes if c not in press_cycle_by_parent)
    press_cycle_cover = ratio_bp_or_none(len(press_cycle_with), len(moulding_run_codes))
    press_cycle_amt_by = {
        c: total_of(press_cycle_by_parent.get(c, []), "minutes") for c in moulding_run_codes
    }
    press_cycle_n_by = {c: len(press_cycle_by_parent.get(c, [])) for c in moulding_run_codes}
    return {
        "moulding_run_count": len(moulding_run), "press_cycle_count": len(press_cycle),
        "moulding_run_with_press_cycle": press_cycle_with,
        "moulding_run_without_press_cycle": press_cycle_without,
        "moulding_run_cover_bp": press_cycle_cover,
        "press_cycle_minutes_total": total_of(press_cycle, "minutes"),
        "press_cycle_per_moulding_run": press_cycle_n_by,
        "press_cycle_minutes_per_moulding_run": press_cycle_amt_by,
    }  # fmt: skip


def _brine_immersion_agreement(
    brine_batch: list[Record], brine_immersion: list[Record]
) -> dict[str, object]:
    brine_immersion_by_parent = grouped_by(brine_immersion, "brine")
    brine_batch_codes = sorted(str(r["code"]) for r in brine_batch)
    brine_immersion_with = sorted(c for c in brine_batch_codes if c in brine_immersion_by_parent)
    brine_immersion_without = sorted(
        c for c in brine_batch_codes if c not in brine_immersion_by_parent
    )
    brine_immersion_cover = ratio_bp_or_none(len(brine_immersion_with), len(brine_batch_codes))
    brine_immersion_amt_by = {
        c: total_of(brine_immersion_by_parent.get(c, []), "wheel_count") for c in brine_batch_codes
    }
    brine_immersion_n_by = {c: len(brine_immersion_by_parent.get(c, [])) for c in brine_batch_codes}
    return {
        "brine_batch_count": len(brine_batch), "brine_immersion_count": len(brine_immersion),
        "brine_batch_with_brine_immersion": brine_immersion_with,
        "brine_batch_without_brine_immersion": brine_immersion_without,
        "brine_batch_cover_bp": brine_immersion_cover,
        "brine_immersion_wheel_count_total": total_of(brine_immersion, "wheel_count"),
        "brine_immersion_per_brine_batch": brine_immersion_n_by,
        "brine_immersion_wheel_count_per_brine_batch": brine_immersion_amt_by,
    }  # fmt: skip


def moulding_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Moulding integrity: runs, press cycles, brine, and immersions agreed."""
    moulding_start, moulding_end = period_bounds(period)
    moulding_run = store.all_records("moulding_run")
    press_cycle = store.all_records("press_cycle")
    brine_batch = store.all_records("brine_batch")
    brine_immersion = store.all_records("brine_immersion")
    brine_test = store.all_records("brine_test")
    moulding_headline_now = _moulding_headline(
        moulding_run, press_cycle, brine_batch, brine_immersion, brine_test, period
    )
    moulding_previous = _moulding_headline(
        moulding_run, press_cycle, brine_batch, brine_immersion, brine_test, previous_period(period)
    )
    moulding_run_section = mrun_cells(moulding_run, moulding_start, moulding_end)
    press_cycle_section = pcycle_cells(press_cycle, moulding_start, moulding_end)
    brine_batch_section = bbatch_cells(brine_batch, moulding_start, moulding_end)
    brine_immersion_section = bimmersion_cells(brine_immersion, moulding_start, moulding_end)
    brine_test_section = btest_cells(brine_test, moulding_start, moulding_end)
    moulding_sections: dict[str, object] = {
        "moulding_run": moulding_run_section,
        "press_cycle": press_cycle_section,
        "brine_batch": brine_batch_section,
        "brine_immersion": brine_immersion_section,
        "brine_test": brine_test_section,
        "press_cycle_agreement": _press_cycle_agreement(moulding_run, press_cycle),
        "brine_immersion_agreement": _brine_immersion_agreement(brine_batch, brine_immersion),
        "cycle": {
            "moulding_run_period_count": moulding_run_section["mrun_period_count"],
            "press_cycle_period_count": press_cycle_section["pcycle_period_count"],
            "brine_batch_period_count": brine_batch_section["bbatch_period_count"],
            "brine_immersion_period_count": brine_immersion_section["bimmersion_period_count"],
            "brine_test_period_count": brine_test_section["btest_period_count"],
        },
        "previous": previous_section(
            period,
            moulding_previous,
            moulding_run_count_delta=moulding_headline_now["moulding_run_count"]
            - moulding_previous["moulding_run_count"],
        ),
    }
    return analytics_report(period, _MOULDING_BASIS, moulding_sections, gaps=dict(_MOULDING_GAPS))
