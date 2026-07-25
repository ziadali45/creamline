"""Dairy integrity: cream, churns, yoghurt, separators, and whey contracts agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_dairy_agreement import srun_cells, wcontract_cells, ybatch_cells
from creamline.domain_dairy_sections import bchurn_cells, cbatch_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_DAIRY_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "cream_batch": "period by separated_on, grouped by silo, sums of input_ml, cream_ml, skim_ml",
    "butter_churn": "period by churned_on, grouped by cream_batch, sums of "
    "butter_grams, buttermilk_ml, salt_bp",
    "yoghurt_batch": "period by cultured_on, grouped by silo, sums of milk_ml, incubation_minutes",
    "separator_run": "period by run_on, grouped by silo, sums of input_ml, "
    "cream_ml, skim_ml, sludge_ml",
    "whey_contract": "period by starts_on, grouped by buyer, sums of "
    "price_cents_per_1000l, min_monthly_ml",
    "butter_churn_agreement": "butter_churn grouped by cream_batch against every "
    "cream_batch; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "cream_energy_kwh, operator_minutes, culture_cost_cents, "
    "packaging_waste_grams None; no record carries them",
}

_DAIRY_GAPS = {
    "cream_energy_kwh": None, "operator_minutes": None, "culture_cost_cents": None,
    "packaging_waste_grams": None,
}  # fmt: skip


def _dairy_headline(
    cream_batch: list[Record],
    butter_churn: list[Record],
    yoghurt_batch: list[Record],
    separator_run: list[Record],
    whey_contract: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "cream_batch_count": len(in_period(cream_batch, "separated_on", period)),
        "cream_batch_input_ml": sum(
            int_field(r, "input_ml") for r in in_period(cream_batch, "separated_on", period)
        ),
        "butter_churn_count": len(in_period(butter_churn, "churned_on", period)),
        "butter_churn_butter_grams": sum(
            int_field(r, "butter_grams") for r in in_period(butter_churn, "churned_on", period)
        ),
        "yoghurt_batch_count": len(in_period(yoghurt_batch, "cultured_on", period)),
        "yoghurt_batch_milk_ml": sum(
            int_field(r, "milk_ml") for r in in_period(yoghurt_batch, "cultured_on", period)
        ),
        "separator_run_count": len(in_period(separator_run, "run_on", period)),
        "separator_run_input_ml": sum(
            int_field(r, "input_ml") for r in in_period(separator_run, "run_on", period)
        ),
        "whey_contract_count": len(in_period(whey_contract, "starts_on", period)),
        "whey_contract_price_cents_per_1000l": sum(
            int_field(r, "price_cents_per_1000l")
            for r in in_period(whey_contract, "starts_on", period)
        ),
    }


def _butter_churn_agreement(
    cream_batch: list[Record], butter_churn: list[Record]
) -> dict[str, object]:
    butter_churn_by_parent = grouped_by(butter_churn, "cream_batch")
    cream_batch_codes = sorted(str(r["code"]) for r in cream_batch)
    butter_churn_with = sorted(c for c in cream_batch_codes if c in butter_churn_by_parent)
    butter_churn_without = sorted(c for c in cream_batch_codes if c not in butter_churn_by_parent)
    butter_churn_cover = ratio_bp_or_none(len(butter_churn_with), len(cream_batch_codes))
    butter_churn_amt_by = {
        c: total_of(butter_churn_by_parent.get(c, []), "butter_grams") for c in cream_batch_codes
    }
    butter_churn_n_by = {c: len(butter_churn_by_parent.get(c, [])) for c in cream_batch_codes}
    return {
        "cream_batch_count": len(cream_batch), "butter_churn_count": len(butter_churn),
        "cream_batch_with_butter_churn": butter_churn_with,
        "cream_batch_without_butter_churn": butter_churn_without,
        "cream_batch_cover_bp": butter_churn_cover,
        "butter_churn_butter_grams_total": total_of(butter_churn, "butter_grams"),
        "butter_churn_per_cream_batch": butter_churn_n_by,
        "butter_churn_butter_grams_per_cream_batch": butter_churn_amt_by,
    }  # fmt: skip


def dairy_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Dairy integrity: cream, churns, yoghurt, separators, and whey contracts agreed."""
    dairy_start, dairy_end = period_bounds(period)
    cream_batch = store.all_records("cream_batch")
    butter_churn = store.all_records("butter_churn")
    yoghurt_batch = store.all_records("yoghurt_batch")
    separator_run = store.all_records("separator_run")
    whey_contract = store.all_records("whey_contract")
    dairy_headline_now = _dairy_headline(
        cream_batch, butter_churn, yoghurt_batch, separator_run, whey_contract, period
    )
    dairy_previous = _dairy_headline(
        cream_batch,
        butter_churn,
        yoghurt_batch,
        separator_run,
        whey_contract,
        previous_period(period),
    )
    cream_batch_section = cbatch_cells(cream_batch, dairy_start, dairy_end)
    butter_churn_section = bchurn_cells(butter_churn, dairy_start, dairy_end)
    yoghurt_batch_section = ybatch_cells(yoghurt_batch, dairy_start, dairy_end)
    separator_run_section = srun_cells(separator_run, dairy_start, dairy_end)
    whey_contract_section = wcontract_cells(whey_contract, dairy_start, dairy_end)
    dairy_sections: dict[str, object] = {
        "cream_batch": cream_batch_section,
        "butter_churn": butter_churn_section,
        "yoghurt_batch": yoghurt_batch_section,
        "separator_run": separator_run_section,
        "whey_contract": whey_contract_section,
        "butter_churn_agreement": _butter_churn_agreement(cream_batch, butter_churn),
        "cycle": {
            "cream_batch_period_count": cream_batch_section["cbatch_period_count"],
            "butter_churn_period_count": butter_churn_section["bchurn_period_count"],
            "yoghurt_batch_period_count": yoghurt_batch_section["ybatch_period_count"],
            "separator_run_period_count": separator_run_section["srun_period_count"],
            "whey_contract_period_count": whey_contract_section["wcontract_period_count"],
        },
        "previous": previous_section(
            period,
            dairy_previous,
            cream_batch_count_delta=dairy_headline_now["cream_batch_count"]
            - dairy_previous["cream_batch_count"],
        ),
    }
    return analytics_report(period, _DAIRY_BASIS, dairy_sections, gaps=dict(_DAIRY_GAPS))
