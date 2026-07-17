"""Vat integrity: batches, make steps, curd loss, whey, and turnarounds agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_vat_agreement import vturnaround_cells, wqualitysample_cells
from creamline.domain_vat_sections import clossrecord_cells, mstep_cells, vbatch_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_VAT_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "vat_batch": "period by started_on, grouped by vat, sums of "
    "milk_volume_ml, milk_fat_bp, expected_yield_bp",
    "make_step": "period by whole register, grouped by sheet, sums of "
    "sequence, planned_minutes, actual_minutes",
    "curd_loss_record": "period by recorded_on, grouped by stage, sums of "
    "lost_grams, recovered_grams",
    "whey_quality_sample": "period by sampled_on, grouped by disposition, sums of "
    "fat_bp, protein_bp",
    "vat_turnaround": "period by drained_on, grouped by vat, sums of downtime_minutes",
    "curd_loss_record_agreement": "curd_loss_record grouped by batch against every "
    "vat_batch; childless parents named",
    "whey_quality_sample_agreement": "whey_quality_sample grouped by batch against every "
    "vat_batch; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "vat_energy_kwh, operator_minutes, cleaning_water_ml, "
    "milk_density_milli None; no record carries them",
}

_VAT_GAPS = {
    "vat_energy_kwh": None, "operator_minutes": None, "cleaning_water_ml": None,
    "milk_density_milli": None,
}  # fmt: skip


def _vat_headline(
    vat_batch: list[Record],
    make_step: list[Record],
    curd_loss_record: list[Record],
    whey_quality_sample: list[Record],
    vat_turnaround: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "vat_batch_count": len(in_period(vat_batch, "started_on", period)),
        "vat_batch_milk_volume_ml": sum(
            int_field(r, "milk_volume_ml") for r in in_period(vat_batch, "started_on", period)
        ),
        "make_step_count": len(make_step),
        "make_step_sequence": total_of(make_step, "sequence"),
        "curd_loss_record_count": len(in_period(curd_loss_record, "recorded_on", period)),
        "curd_loss_record_lost_grams": sum(
            int_field(r, "lost_grams") for r in in_period(curd_loss_record, "recorded_on", period)
        ),
        "whey_quality_sample_count": len(in_period(whey_quality_sample, "sampled_on", period)),
        "whey_quality_sample_fat_bp": sum(
            int_field(r, "fat_bp") for r in in_period(whey_quality_sample, "sampled_on", period)
        ),
        "vat_turnaround_count": len(in_period(vat_turnaround, "drained_on", period)),
        "vat_turnaround_downtime_minutes": sum(
            int_field(r, "downtime_minutes")
            for r in in_period(vat_turnaround, "drained_on", period)
        ),
    }


def _curd_loss_record_agreement(
    vat_batch: list[Record], curd_loss_record: list[Record]
) -> dict[str, object]:
    curd_loss_record_by_parent = grouped_by(curd_loss_record, "batch")
    vat_batch_codes = sorted(str(r["code"]) for r in vat_batch)
    curd_loss_record_with = sorted(c for c in vat_batch_codes if c in curd_loss_record_by_parent)
    curd_loss_record_without = sorted(
        c for c in vat_batch_codes if c not in curd_loss_record_by_parent
    )
    curd_loss_record_cover = ratio_bp_or_none(len(curd_loss_record_with), len(vat_batch_codes))
    curd_loss_record_amt_by = {
        c: total_of(curd_loss_record_by_parent.get(c, []), "lost_grams") for c in vat_batch_codes
    }
    curd_loss_record_n_by = {c: len(curd_loss_record_by_parent.get(c, [])) for c in vat_batch_codes}
    return {
        "vat_batch_count": len(vat_batch), "curd_loss_record_count": len(curd_loss_record),
        "vat_batch_with_curd_loss_record": curd_loss_record_with,
        "vat_batch_without_curd_loss_record": curd_loss_record_without,
        "vat_batch_cover_bp": curd_loss_record_cover,
        "curd_loss_record_lost_grams_total": total_of(curd_loss_record, "lost_grams"),
        "curd_loss_record_per_vat_batch": curd_loss_record_n_by,
        "curd_loss_record_lost_grams_per_vat_batch": curd_loss_record_amt_by,
    }  # fmt: skip


def _whey_quality_sample_agreement(
    vat_batch: list[Record], whey_quality_sample: list[Record]
) -> dict[str, object]:
    whey_quality_sample_by_parent = grouped_by(whey_quality_sample, "batch")
    vat_batch_codes = sorted(str(r["code"]) for r in vat_batch)
    whey_quality_sample_with = sorted(
        c for c in vat_batch_codes if c in whey_quality_sample_by_parent
    )
    whey_quality_sample_without = sorted(
        c for c in vat_batch_codes if c not in whey_quality_sample_by_parent
    )
    whey_quality_sample_cover = ratio_bp_or_none(
        len(whey_quality_sample_with), len(vat_batch_codes)
    )
    whey_quality_sample_amt_by = {
        c: total_of(whey_quality_sample_by_parent.get(c, []), "fat_bp") for c in vat_batch_codes
    }
    whey_quality_sample_n_by = {
        c: len(whey_quality_sample_by_parent.get(c, [])) for c in vat_batch_codes
    }
    return {
        "vat_batch_count": len(vat_batch), "whey_quality_sample_count": len(whey_quality_sample),
        "vat_batch_with_whey_quality_sample": whey_quality_sample_with,
        "vat_batch_without_whey_quality_sample": whey_quality_sample_without,
        "vat_batch_cover_bp": whey_quality_sample_cover,
        "whey_quality_sample_fat_bp_total": total_of(whey_quality_sample, "fat_bp"),
        "whey_quality_sample_per_vat_batch": whey_quality_sample_n_by,
        "whey_quality_sample_fat_bp_per_vat_batch": whey_quality_sample_amt_by,
    }  # fmt: skip


def vat_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Vat integrity: batches, make steps, curd loss, whey, and turnarounds agreed."""
    vat_start, vat_end = period_bounds(period)
    vat_batch = store.all_records("vat_batch")
    make_step = store.all_records("make_step")
    curd_loss_record = store.all_records("curd_loss_record")
    whey_quality_sample = store.all_records("whey_quality_sample")
    vat_turnaround = store.all_records("vat_turnaround")
    vat_headline_now = _vat_headline(
        vat_batch, make_step, curd_loss_record, whey_quality_sample, vat_turnaround, period
    )
    vat_previous = _vat_headline(
        vat_batch,
        make_step,
        curd_loss_record,
        whey_quality_sample,
        vat_turnaround,
        previous_period(period),
    )
    vat_batch_section = vbatch_cells(vat_batch, vat_start, vat_end)
    make_step_section = mstep_cells(make_step, vat_start, vat_end)
    curd_loss_record_section = clossrecord_cells(curd_loss_record, vat_start, vat_end)
    whey_quality_sample_section = wqualitysample_cells(whey_quality_sample, vat_start, vat_end)
    vat_turnaround_section = vturnaround_cells(vat_turnaround, vat_start, vat_end)
    vat_sections: dict[str, object] = {
        "vat_batch": vat_batch_section,
        "make_step": make_step_section,
        "curd_loss_record": curd_loss_record_section,
        "whey_quality_sample": whey_quality_sample_section,
        "vat_turnaround": vat_turnaround_section,
        "curd_loss_record_agreement": _curd_loss_record_agreement(vat_batch, curd_loss_record),
        "whey_quality_sample_agreement": _whey_quality_sample_agreement(
            vat_batch, whey_quality_sample
        ),
        "cycle": {
            "vat_batch_period_count": vat_batch_section["vbatch_period_count"],
            "make_step_period_count": make_step_section["mstep_period_count"],
            "curd_loss_record_period_count": curd_loss_record_section["clossrecord_period_count"],
            "whey_quality_sample_period_count": whey_quality_sample_section[
                "wqualitysample_period_count"
            ],
            "vat_turnaround_period_count": vat_turnaround_section["vturnaround_period_count"],
        },
        "previous": previous_section(
            period,
            vat_previous,
            vat_batch_count_delta=vat_headline_now["vat_batch_count"]
            - vat_previous["vat_batch_count"],
        ),
    }
    return analytics_report(period, _VAT_BASIS, vat_sections, gaps=dict(_VAT_GAPS))
