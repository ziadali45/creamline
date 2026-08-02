"""Storage integrity: silos, transfers, pasteurisation, cultures, and rennet agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_storage_agreement import prun_cells, rlot_cells, sculture_cells
from creamline.domain_storage_sections import silo_cells, stransfer_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_STORAGE_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "silo": "period by whole register, grouped by contents, sums of capacity_ml, current_ml",
    "silo_transfer": "period by transferred_on, grouped by from_silo, sums of volume_ml",
    "pasteurisation_run": "period by run_on, grouped by method, sums of "
    "temperature_mdeg, hold_seconds, volume_ml",
    "starter_culture": "period by received_on, grouped by supplier_name, sums of doses",
    "rennet_lot": "period by received_on, grouped by source, sums of strength_imcu, remaining_ml",
    "pasteurisation_run_agreement": "pasteurisation_run grouped by silo against every silo; "
    "childless parents named",
    "silo_transfer_agreement": "silo_transfer grouped by from_silo against every silo; "
    "childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "silo_energy_kwh, cleaning_water_ml, culture_viability_bp, "
    "rennet_activity_loss_bp None; no record carries them",
}

_STORAGE_GAPS = {
    "silo_energy_kwh": None, "cleaning_water_ml": None, "culture_viability_bp": None,
    "rennet_activity_loss_bp": None,
}  # fmt: skip


def _storage_headline(
    silo: list[Record],
    silo_transfer: list[Record],
    pasteurisation_run: list[Record],
    starter_culture: list[Record],
    rennet_lot: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "silo_count": len(silo),
        "silo_capacity_ml": total_of(silo, "capacity_ml"),
        "silo_transfer_count": len(in_period(silo_transfer, "transferred_on", period)),
        "silo_transfer_volume_ml": sum(
            int_field(r, "volume_ml") for r in in_period(silo_transfer, "transferred_on", period)
        ),
        "pasteurisation_run_count": len(in_period(pasteurisation_run, "run_on", period)),
        "pasteurisation_run_temperature_mdeg": sum(
            int_field(r, "temperature_mdeg")
            for r in in_period(pasteurisation_run, "run_on", period)
        ),
        "starter_culture_count": len(in_period(starter_culture, "received_on", period)),
        "starter_culture_doses": sum(
            int_field(r, "doses") for r in in_period(starter_culture, "received_on", period)
        ),
        "rennet_lot_count": len(in_period(rennet_lot, "received_on", period)),
        "rennet_lot_strength_imcu": sum(
            int_field(r, "strength_imcu") for r in in_period(rennet_lot, "received_on", period)
        ),
    }


def _pasteurisation_run_agreement(
    silo: list[Record], pasteurisation_run: list[Record]
) -> dict[str, object]:
    pasteurisation_run_by_parent = grouped_by(pasteurisation_run, "silo")
    silo_codes = sorted(str(r["code"]) for r in silo)
    pasteurisation_run_with = sorted(c for c in silo_codes if c in pasteurisation_run_by_parent)
    pasteurisation_run_without = sorted(
        c for c in silo_codes if c not in pasteurisation_run_by_parent
    )
    pasteurisation_run_cover = ratio_bp_or_none(len(pasteurisation_run_with), len(silo_codes))
    pasteurisation_run_amt_by = {
        c: total_of(pasteurisation_run_by_parent.get(c, []), "volume_ml") for c in silo_codes
    }
    pasteurisation_run_n_by = {c: len(pasteurisation_run_by_parent.get(c, [])) for c in silo_codes}
    pasteurisation_run_amt_total = total_of(pasteurisation_run, "volume_ml")
    return {
        "silo_count": len(silo), "pasteurisation_run_count": len(pasteurisation_run),
        "silo_with_pasteurisation_run": pasteurisation_run_with,
        "silo_without_pasteurisation_run": pasteurisation_run_without,
        "silo_cover_bp": pasteurisation_run_cover,
        "pasteurisation_run_volume_ml_total": pasteurisation_run_amt_total,
        "pasteurisation_run_per_silo": pasteurisation_run_n_by,
        "pasteurisation_run_volume_ml_per_silo": pasteurisation_run_amt_by,
    }  # fmt: skip


def _silo_transfer_agreement(silo: list[Record], silo_transfer: list[Record]) -> dict[str, object]:
    silo_transfer_by_parent = grouped_by(silo_transfer, "from_silo")
    silo_codes = sorted(str(r["code"]) for r in silo)
    silo_transfer_with = sorted(c for c in silo_codes if c in silo_transfer_by_parent)
    silo_transfer_without = sorted(c for c in silo_codes if c not in silo_transfer_by_parent)
    silo_transfer_cover = ratio_bp_or_none(len(silo_transfer_with), len(silo_codes))
    silo_transfer_amt_by = {
        c: total_of(silo_transfer_by_parent.get(c, []), "volume_ml") for c in silo_codes
    }
    silo_transfer_n_by = {c: len(silo_transfer_by_parent.get(c, [])) for c in silo_codes}
    silo_transfer_amt_total = total_of(silo_transfer, "volume_ml")
    return {
        "silo_count": len(silo), "silo_transfer_count": len(silo_transfer),
        "silo_with_silo_transfer": silo_transfer_with,
        "silo_without_silo_transfer": silo_transfer_without,
        "silo_cover_bp": silo_transfer_cover,
        "silo_transfer_volume_ml_total": silo_transfer_amt_total,
        "silo_transfer_per_silo": silo_transfer_n_by,
        "silo_transfer_volume_ml_per_silo": silo_transfer_amt_by,
    }  # fmt: skip


def storage_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Storage integrity: silos, transfers, pasteurisation, cultures, and rennet agreed."""
    storage_start, storage_end = period_bounds(period)
    silo = store.all_records("silo")
    silo_transfer = store.all_records("silo_transfer")
    pasteurisation_run = store.all_records("pasteurisation_run")
    starter_culture = store.all_records("starter_culture")
    rennet_lot = store.all_records("rennet_lot")
    storage_headline_now = _storage_headline(
        silo, silo_transfer, pasteurisation_run, starter_culture, rennet_lot, period
    )
    storage_previous = _storage_headline(
        silo,
        silo_transfer,
        pasteurisation_run,
        starter_culture,
        rennet_lot,
        previous_period(period),
    )
    silo_section = silo_cells(silo, storage_start, storage_end)
    silo_transfer_section = stransfer_cells(silo_transfer, storage_start, storage_end)
    pasteurisation_run_section = prun_cells(pasteurisation_run, storage_start, storage_end)
    starter_culture_section = sculture_cells(starter_culture, storage_start, storage_end)
    rennet_lot_section = rlot_cells(rennet_lot, storage_start, storage_end)
    storage_sections: dict[str, object] = {
        "silo": silo_section,
        "silo_transfer": silo_transfer_section,
        "pasteurisation_run": pasteurisation_run_section,
        "starter_culture": starter_culture_section,
        "rennet_lot": rennet_lot_section,
        "pasteurisation_run_agreement": _pasteurisation_run_agreement(silo, pasteurisation_run),
        "silo_transfer_agreement": _silo_transfer_agreement(silo, silo_transfer),
        "cycle": {
            "silo_period_count": silo_section["silo_period_count"],
            "silo_transfer_period_count": silo_transfer_section["stransfer_period_count"],
            "pasteurisation_run_period_count": pasteurisation_run_section["prun_period_count"],
            "starter_culture_period_count": starter_culture_section["sculture_period_count"],
            "rennet_lot_period_count": rennet_lot_section["rlot_period_count"],
        },
        "previous": previous_section(
            period,
            storage_previous,
            silo_count_delta=storage_headline_now["silo_count"] - storage_previous["silo_count"],
        ),
    }
    return analytics_report(period, _STORAGE_BASIS, storage_sections, gaps=dict(_STORAGE_GAPS))
