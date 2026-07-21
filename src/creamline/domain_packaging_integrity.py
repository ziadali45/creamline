"""Packaging integrity: runs, labels, lots, pallets, and reprints agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_packaging_agreement import flot_cells, lreprint_cells, pallet_cells
from creamline.domain_packaging_sections import lbatch_cells, prun_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_PACKAGING_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "packaging_run": "period by packed_on, grouped by product_name, sums of "
    "units, unit_weight_grams, shelf_life_days",
    "label_batch": "period by printed_on, grouped by run, sums of label_count",
    "finished_lot": "period by packed_on, grouped by channel, sums of units, "
    "unit_weight_grams, unit_price_cents",
    "pallet": "period by whole register, grouped by location, sums of units",
    "label_reprint": "period by reprinted_on, grouped by reason, sums of units",
    "finished_lot_agreement": "finished_lot grouped by run against every packaging_run; "
    "childless parents named",
    "label_reprint_agreement": "label_reprint grouped by label_batch against every "
    "label_batch; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "film_waste_grams, line_energy_kwh, operator_minutes, "
    "label_cost_cents None; no record carries them",
}

_PACKAGING_GAPS = {
    "film_waste_grams": None, "line_energy_kwh": None, "operator_minutes": None,
    "label_cost_cents": None,
}  # fmt: skip


def _packaging_headline(
    packaging_run: list[Record],
    label_batch: list[Record],
    finished_lot: list[Record],
    pallet: list[Record],
    label_reprint: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "packaging_run_count": len(in_period(packaging_run, "packed_on", period)),
        "packaging_run_units": sum(
            int_field(r, "units") for r in in_period(packaging_run, "packed_on", period)
        ),
        "label_batch_count": len(in_period(label_batch, "printed_on", period)),
        "label_batch_label_count": sum(
            int_field(r, "label_count") for r in in_period(label_batch, "printed_on", period)
        ),
        "finished_lot_count": len(in_period(finished_lot, "packed_on", period)),
        "finished_lot_units": sum(
            int_field(r, "units") for r in in_period(finished_lot, "packed_on", period)
        ),
        "pallet_count": len(pallet),
        "pallet_units": total_of(pallet, "units"),
        "label_reprint_count": len(in_period(label_reprint, "reprinted_on", period)),
        "label_reprint_units": sum(
            int_field(r, "units") for r in in_period(label_reprint, "reprinted_on", period)
        ),
    }


def _finished_lot_agreement(
    packaging_run: list[Record], finished_lot: list[Record]
) -> dict[str, object]:
    finished_lot_by_parent = grouped_by(finished_lot, "run")
    packaging_run_codes = sorted(str(r["code"]) for r in packaging_run)
    finished_lot_with = sorted(c for c in packaging_run_codes if c in finished_lot_by_parent)
    finished_lot_without = sorted(c for c in packaging_run_codes if c not in finished_lot_by_parent)
    finished_lot_cover = ratio_bp_or_none(len(finished_lot_with), len(packaging_run_codes))
    finished_lot_amt_by = {
        c: total_of(finished_lot_by_parent.get(c, []), "units") for c in packaging_run_codes
    }
    finished_lot_n_by = {c: len(finished_lot_by_parent.get(c, [])) for c in packaging_run_codes}
    return {
        "packaging_run_count": len(packaging_run), "finished_lot_count": len(finished_lot),
        "packaging_run_with_finished_lot": finished_lot_with,
        "packaging_run_without_finished_lot": finished_lot_without,
        "packaging_run_cover_bp": finished_lot_cover,
        "finished_lot_units_total": total_of(finished_lot, "units"),
        "finished_lot_per_packaging_run": finished_lot_n_by,
        "finished_lot_units_per_packaging_run": finished_lot_amt_by,
    }  # fmt: skip


def _label_reprint_agreement(
    label_batch: list[Record], label_reprint: list[Record]
) -> dict[str, object]:
    label_reprint_by_parent = grouped_by(label_reprint, "label_batch")
    label_batch_codes = sorted(str(r["code"]) for r in label_batch)
    label_reprint_with = sorted(c for c in label_batch_codes if c in label_reprint_by_parent)
    label_reprint_without = sorted(c for c in label_batch_codes if c not in label_reprint_by_parent)
    label_reprint_cover = ratio_bp_or_none(len(label_reprint_with), len(label_batch_codes))
    label_reprint_amt_by = {
        c: total_of(label_reprint_by_parent.get(c, []), "units") for c in label_batch_codes
    }
    label_reprint_n_by = {c: len(label_reprint_by_parent.get(c, [])) for c in label_batch_codes}
    return {
        "label_batch_count": len(label_batch), "label_reprint_count": len(label_reprint),
        "label_batch_with_label_reprint": label_reprint_with,
        "label_batch_without_label_reprint": label_reprint_without,
        "label_batch_cover_bp": label_reprint_cover,
        "label_reprint_units_total": total_of(label_reprint, "units"),
        "label_reprint_per_label_batch": label_reprint_n_by,
        "label_reprint_units_per_label_batch": label_reprint_amt_by,
    }  # fmt: skip


def packaging_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Packaging integrity: runs, labels, lots, pallets, and reprints agreed."""
    packaging_start, packaging_end = period_bounds(period)
    packaging_run = store.all_records("packaging_run")
    label_batch = store.all_records("label_batch")
    finished_lot = store.all_records("finished_lot")
    pallet = store.all_records("pallet")
    label_reprint = store.all_records("label_reprint")
    packaging_headline_now = _packaging_headline(
        packaging_run, label_batch, finished_lot, pallet, label_reprint, period
    )
    packaging_previous = _packaging_headline(
        packaging_run, label_batch, finished_lot, pallet, label_reprint, previous_period(period)
    )
    packaging_run_section = prun_cells(packaging_run, packaging_start, packaging_end)
    label_batch_section = lbatch_cells(label_batch, packaging_start, packaging_end)
    finished_lot_section = flot_cells(finished_lot, packaging_start, packaging_end)
    pallet_section = pallet_cells(pallet, packaging_start, packaging_end)
    label_reprint_section = lreprint_cells(label_reprint, packaging_start, packaging_end)
    packaging_sections: dict[str, object] = {
        "packaging_run": packaging_run_section,
        "label_batch": label_batch_section,
        "finished_lot": finished_lot_section,
        "pallet": pallet_section,
        "label_reprint": label_reprint_section,
        "finished_lot_agreement": _finished_lot_agreement(packaging_run, finished_lot),
        "label_reprint_agreement": _label_reprint_agreement(label_batch, label_reprint),
        "cycle": {
            "packaging_run_period_count": packaging_run_section["prun_period_count"],
            "label_batch_period_count": label_batch_section["lbatch_period_count"],
            "finished_lot_period_count": finished_lot_section["flot_period_count"],
            "pallet_period_count": pallet_section["pallet_period_count"],
            "label_reprint_period_count": label_reprint_section["lreprint_period_count"],
        },
        "previous": previous_section(
            period,
            packaging_previous,
            packaging_run_count_delta=packaging_headline_now["packaging_run_count"]
            - packaging_previous["packaging_run_count"],
        ),
    }
    return analytics_report(
        period, _PACKAGING_BASIS, packaging_sections, gaps=dict(_PACKAGING_GAPS)
    )
