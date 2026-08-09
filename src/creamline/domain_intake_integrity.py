"""Intake integrity: milk loads, dock tests, and rejection notices agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_intake_agreement import dslot_cells, pschedule_cells, supplier_cells
from creamline.domain_intake_sections import itest_cells, mintake_cells, rnotice_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_INTAKE_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "milk_intake": "period by received_on, grouped by supplier, sums of "
    "volume_ml, temperature_mdeg, fat_bp, protein_bp",
    "intake_test": "period by tested_on, grouped by test_type, sums of result_value",
    "rejection_notice": "period by notified_on, grouped by disposition, sums of version",
    "supplier": "period by whole register, grouped by region, sums of "
    "herd_size, distance_km, payment_terms_days",
    "delivery_slot": "period by whole register, grouped by weekday, sums of capacity_ml",
    "price_schedule": "period by effective_from, grouped by supplier, sums of "
    "base_price_cents_per_litre, fat_premium_bp, protein_premium_bp",
    "intake_test_agreement": "intake_test grouped by intake against every milk_intake; "
    "childless parents named",
    "rejection_notice_agreement": "rejection_notice grouped by intake against every "
    "milk_intake; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "tanker_fuel_ml, dock_labour_minutes, sample_cost_cents, "
    "seal_cost_cents None; no record carries them",
}

_INTAKE_GAPS = {
    "tanker_fuel_ml": None, "dock_labour_minutes": None, "sample_cost_cents": None,
    "seal_cost_cents": None,
}  # fmt: skip


def _intake_headline(rows: dict[str, list[Record]], period: str) -> dict[str, int]:
    milk_intake = rows["milk_intake"]
    intake_test = rows["intake_test"]
    rejection_notice = rows["rejection_notice"]
    supplier = rows["supplier"]
    delivery_slot = rows["delivery_slot"]
    price_schedule = rows["price_schedule"]
    return {
        "milk_intake_count": len(in_period(milk_intake, "received_on", period)),
        "milk_intake_volume_ml": sum(
            int_field(r, "volume_ml") for r in in_period(milk_intake, "received_on", period)
        ),
        "intake_test_count": len(in_period(intake_test, "tested_on", period)),
        "intake_test_result_value": sum(
            int_field(r, "result_value") for r in in_period(intake_test, "tested_on", period)
        ),
        "rejection_notice_count": len(in_period(rejection_notice, "notified_on", period)),
        "rejection_notice_version": sum(
            int_field(r, "version") for r in in_period(rejection_notice, "notified_on", period)
        ),
        "supplier_count": len(supplier),
        "supplier_herd_size": total_of(supplier, "herd_size"),
        "delivery_slot_count": len(delivery_slot),
        "delivery_slot_capacity_ml": total_of(delivery_slot, "capacity_ml"),
        "price_schedule_count": len(in_period(price_schedule, "effective_from", period)),
        "price_schedule_base_price_cents_per_litre": sum(
            int_field(r, "base_price_cents_per_litre")
            for r in in_period(price_schedule, "effective_from", period)
        ),
    }


def _intake_test_agreement(
    milk_intake: list[Record], intake_test: list[Record]
) -> dict[str, object]:
    intake_test_by_parent = grouped_by(intake_test, "intake")
    milk_intake_codes = sorted(str(r["code"]) for r in milk_intake)
    intake_test_with = sorted(c for c in milk_intake_codes if c in intake_test_by_parent)
    intake_test_without = sorted(c for c in milk_intake_codes if c not in intake_test_by_parent)
    intake_test_cover = ratio_bp_or_none(len(intake_test_with), len(milk_intake_codes))
    intake_test_amt_by = {
        c: total_of(intake_test_by_parent.get(c, []), "result_value") for c in milk_intake_codes
    }
    intake_test_n_by = {c: len(intake_test_by_parent.get(c, [])) for c in milk_intake_codes}
    intake_test_amt_total = total_of(intake_test, "result_value")
    return {
        "milk_intake_count": len(milk_intake), "intake_test_count": len(intake_test),
        "milk_intake_with_intake_test": intake_test_with,
        "milk_intake_without_intake_test": intake_test_without,
        "milk_intake_cover_bp": intake_test_cover,
        "intake_test_result_value_total": intake_test_amt_total,
        "intake_test_per_milk_intake": intake_test_n_by,
        "intake_test_result_value_per_milk_intake": intake_test_amt_by,
    }  # fmt: skip


def _rejection_notice_agreement(
    milk_intake: list[Record], rejection_notice: list[Record]
) -> dict[str, object]:
    rejection_notice_by_parent = grouped_by(rejection_notice, "intake")
    milk_intake_codes = sorted(str(r["code"]) for r in milk_intake)
    rejection_notice_with = sorted(c for c in milk_intake_codes if c in rejection_notice_by_parent)
    rejection_notice_without = sorted(
        c for c in milk_intake_codes if c not in rejection_notice_by_parent
    )
    rejection_notice_cover = ratio_bp_or_none(len(rejection_notice_with), len(milk_intake_codes))
    rejection_notice_amt_by = {
        c: total_of(rejection_notice_by_parent.get(c, []), "version") for c in milk_intake_codes
    }
    rejection_notice_n_by = {
        c: len(rejection_notice_by_parent.get(c, [])) for c in milk_intake_codes
    }
    rejection_notice_amt_total = total_of(rejection_notice, "version")
    return {
        "milk_intake_count": len(milk_intake), "rejection_notice_count": len(rejection_notice),
        "milk_intake_with_rejection_notice": rejection_notice_with,
        "milk_intake_without_rejection_notice": rejection_notice_without,
        "milk_intake_cover_bp": rejection_notice_cover,
        "rejection_notice_version_total": rejection_notice_amt_total,
        "rejection_notice_per_milk_intake": rejection_notice_n_by,
        "rejection_notice_version_per_milk_intake": rejection_notice_amt_by,
    }  # fmt: skip


def intake_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Intake integrity: milk loads, dock tests, and rejection notices agreed."""
    intake_start, intake_end = period_bounds(period)
    milk_intake = store.all_records("milk_intake")
    intake_test = store.all_records("intake_test")
    rejection_notice = store.all_records("rejection_notice")
    supplier = store.all_records("supplier")
    delivery_slot = store.all_records("delivery_slot")
    price_schedule = store.all_records("price_schedule")
    intake_cohorts = {
        "milk_intake": milk_intake, "intake_test": intake_test,
        "rejection_notice": rejection_notice, "supplier": supplier,
        "delivery_slot": delivery_slot, "price_schedule": price_schedule,
    }  # fmt: skip
    intake_headline_now = _intake_headline(intake_cohorts, period)
    intake_previous = _intake_headline(intake_cohorts, previous_period(period))
    milk_intake_section = mintake_cells(milk_intake, intake_start, intake_end)
    intake_test_section = itest_cells(intake_test, intake_start, intake_end)
    rejection_notice_section = rnotice_cells(rejection_notice, intake_start, intake_end)
    supplier_section = supplier_cells(supplier, intake_start, intake_end)
    delivery_slot_section = dslot_cells(delivery_slot, intake_start, intake_end)
    price_schedule_section = pschedule_cells(price_schedule, intake_start, intake_end)
    intake_sections: dict[str, object] = {
        "milk_intake": milk_intake_section,
        "intake_test": intake_test_section,
        "rejection_notice": rejection_notice_section,
        "supplier": supplier_section,
        "delivery_slot": delivery_slot_section,
        "price_schedule": price_schedule_section,
        "intake_test_agreement": _intake_test_agreement(milk_intake, intake_test),
        "rejection_notice_agreement": _rejection_notice_agreement(milk_intake, rejection_notice),
        "cycle": {
            "milk_intake_period_count": milk_intake_section["mintake_period_count"],
            "intake_test_period_count": intake_test_section["itest_period_count"],
            "rejection_notice_period_count": rejection_notice_section["rnotice_period_count"],
            "supplier_period_count": supplier_section["supplier_period_count"],
            "delivery_slot_period_count": delivery_slot_section["dslot_period_count"],
            "price_schedule_period_count": price_schedule_section["pschedule_period_count"],
        },
        "previous": previous_section(
            period,
            intake_previous,
            milk_intake_count_delta=intake_headline_now["milk_intake_count"]
            - intake_previous["milk_intake_count"],
        ),
    }
    return analytics_report(period, _INTAKE_BASIS, intake_sections, gaps=dict(_INTAKE_GAPS))
