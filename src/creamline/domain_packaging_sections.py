"""Packaging sections: cohort agreement cells."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    top_of,
    total_of,
)
from creamline.units import date_of, int_field


def prun_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # packaging_run dates


def lbatch_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # label_batch dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def prun_cells(prun_all: list[Record], prun_start: date, prun_end: date) -> dict[str, object]:
    prun_period = [r for r in prun_all if _in(prun_day(r, "packed_on"), prun_start, prun_end)]
    prun_live = [r for r in prun_period if r["status"] in ("planned", "packing")]
    prun_closed = [r for r in prun_period if r["status"] in ("completed", "abandoned")]
    prun_groups = grouped_by(prun_period, "product_name")
    prun_cells: dict[str, dict[str, object]] = {}
    for prun_name in sorted(prun_groups):
        prun_own = prun_groups[prun_name]
        prun_share = ratio_bp_or_none(len(prun_own), len(prun_period))
        prun_mean = total_of(prun_own, "units") // len(prun_own) if prun_own else None
        prun_live_n = sum(1 for r in prun_own if r["status"] in ("planned", "packing"))
        prun_cells[prun_name] = {
            "prun_count": len(prun_own), "prun_share_bp": prun_share,
            "prun_units_total": total_of(prun_own, "units"),
            "prun_unit_weight_grams_total": total_of(prun_own, "unit_weight_grams"),
            "prun_by_status": count_by(prun_own, "status"),
            "prun_codes": sorted(str(r["code"]) for r in prun_own), "prun_units_mean": prun_mean,
            "prun_live": prun_live_n,
        }  # fmt: skip
    prun_units_total = total_of(prun_period, "units")
    prun_unit_weight_grams_total = total_of(prun_period, "unit_weight_grams")
    prun_shelf_life_days_total = total_of(prun_period, "shelf_life_days")
    prun_ranked = sorted(prun_period, key=lambda r: (-int_field(r, "units"), str(r["code"])))
    prun_days = sorted(d for r in prun_period if (d := prun_day(r, "packed_on")))
    prun_weekend = sum(1 for d in prun_days if d.weekday() >= 5)
    prun_lags = [int_field(r, "unit_weight_grams") - int_field(r, "units") for r in prun_period]
    prun_matrix = {
        f"{g}|{st}": n
        for g in sorted(prun_groups)
        for st, n in sorted(count_by(prun_groups[g], "status").items())
    }
    prun_p_dist = distribution(int_field(r, "units") for r in prun_period)
    prun_sec_dist = distribution(int_field(r, "unit_weight_grams") for r in prun_period)
    prun_top = top_of({k: len(v) for k, v in prun_groups.items()}, len(prun_period), "prun_rows")
    prun_zero = sorted(str(r["code"]) for r in prun_period if not int_field(r, "units"))
    prun_per_bp = ratio_bp_or_none(prun_unit_weight_grams_total, prun_units_total)
    prun_lag_dist = distribution(prun_lags)
    prun_span = (prun_days[-1] - prun_days[0]).days if len(prun_days) > 1 else None
    prun_live_bp = ratio_bp_or_none(len(prun_live), len(prun_period))
    prun_largest = str(prun_ranked[0]["code"]) if prun_ranked else None
    prun_smallest = str(prun_ranked[-1]["code"]) if prun_ranked else None
    prun_earliest = prun_days[0].isoformat() if prun_days else None
    prun_latest = prun_days[-1].isoformat() if prun_days else None
    return {
        "prun_period_count": len(prun_period), "prun_all_count": len(prun_all),
        "prun_by_status": count_by(prun_period, "status"), "prun_live_count": len(prun_live),
        "prun_closed_count": len(prun_closed), "prun_live_bp": prun_live_bp,
        "prun_units_total": prun_units_total,
        "prun_unit_weight_grams_total": prun_unit_weight_grams_total,
        "prun_shelf_life_days_total": prun_shelf_life_days_total,
        "prun_units_distribution": prun_p_dist,
        "prun_unit_weight_grams_distribution": prun_sec_dist,
        "prun_lag_distribution": prun_lag_dist, "prun_weekend_count": prun_weekend,
        "prun_distinct_product_name": len(prun_groups), "prun_top_product_name": prun_top,
        "prun_largest": prun_largest, "prun_smallest": prun_smallest,
        "prun_zero_units": prun_zero, "prun_earliest": prun_earliest, "prun_latest": prun_latest,
        "prun_span_days": prun_span, "prun_unit_weight_grams_per_units_bp": prun_per_bp,
        "prun_live_codes": sorted(str(r["code"]) for r in prun_live),
        "prun_closed_codes": sorted(str(r["code"]) for r in prun_closed),
        "prun_status_matrix": prun_matrix, "by_product_name": prun_cells,
    }  # fmt: skip


def lbatch_cells(
    lbatch_all: list[Record], lbatch_start: date, lbatch_end: date
) -> dict[str, object]:
    lbatch_period = [
        r for r in lbatch_all if _in(lbatch_day(r, "printed_on"), lbatch_start, lbatch_end)
    ]
    lbatch_live = [r for r in lbatch_period if r["status"] in ("printed",)]
    lbatch_closed = [r for r in lbatch_period if r["status"] in ("applied", "void")]
    lbatch_groups = grouped_by(lbatch_period, "run")
    lbatch_cells: dict[str, dict[str, object]] = {}
    for lbatch_name in sorted(lbatch_groups):
        lbatch_own = lbatch_groups[lbatch_name]
        lbatch_share = ratio_bp_or_none(len(lbatch_own), len(lbatch_period))
        lbatch_mean = total_of(lbatch_own, "label_count") // len(lbatch_own) if lbatch_own else None
        lbatch_live_n = sum(1 for r in lbatch_own if r["status"] in ("printed",))
        lbatch_cells[lbatch_name] = {
            "lbatch_count": len(lbatch_own), "lbatch_share_bp": lbatch_share,
            "lbatch_label_count_total": total_of(lbatch_own, "label_count"),
            "lbatch_own_count": len(lbatch_own),
            "lbatch_by_status": count_by(lbatch_own, "status"),
            "lbatch_codes": sorted(str(r["code"]) for r in lbatch_own),
            "lbatch_label_count_mean": lbatch_mean, "lbatch_live": lbatch_live_n,
        }  # fmt: skip
    lbatch_label_count_total = total_of(lbatch_period, "label_count")
    lbatch_ranked = sorted(
        lbatch_period, key=lambda r: (-int_field(r, "label_count"), str(r["code"]))
    )
    lbatch_days = sorted(d for r in lbatch_period if (d := lbatch_day(r, "printed_on")))
    lbatch_weekend = sum(1 for d in lbatch_days if d.weekday() >= 5)
    lbatch_lags = [int_field(r, "label_count") - int_field(r, "label_count") for r in lbatch_period]
    lbatch_matrix = {
        f"{g}|{st}": n
        for g in sorted(lbatch_groups)
        for st, n in sorted(count_by(lbatch_groups[g], "status").items())
    }
    lbatch_p_dist = distribution(int_field(r, "label_count") for r in lbatch_period)
    lbatch_top = top_of(
        {k: len(v) for k, v in lbatch_groups.items()}, len(lbatch_period), "lbatch_rows"
    )
    lbatch_zero = sorted(str(r["code"]) for r in lbatch_period if not int_field(r, "label_count"))
    lbatch_missing = sorted(str(r["code"]) for r in lbatch_period if not r.get("template"))
    lbatch_with_n = sum(1 for r in lbatch_period if r.get("template"))
    lbatch_with_bp = ratio_bp_or_none(lbatch_with_n, len(lbatch_period))
    lbatch_lag_dist = distribution(lbatch_lags)
    lbatch_span = (lbatch_days[-1] - lbatch_days[0]).days if len(lbatch_days) > 1 else None
    lbatch_live_bp = ratio_bp_or_none(len(lbatch_live), len(lbatch_period))
    lbatch_largest = str(lbatch_ranked[0]["code"]) if lbatch_ranked else None
    lbatch_smallest = str(lbatch_ranked[-1]["code"]) if lbatch_ranked else None
    lbatch_earliest = lbatch_days[0].isoformat() if lbatch_days else None
    lbatch_latest = lbatch_days[-1].isoformat() if lbatch_days else None
    return {
        "lbatch_period_count": len(lbatch_period), "lbatch_all_count": len(lbatch_all),
        "lbatch_by_status": count_by(lbatch_period, "status"),
        "lbatch_live_count": len(lbatch_live), "lbatch_closed_count": len(lbatch_closed),
        "lbatch_live_bp": lbatch_live_bp, "lbatch_label_count_total": lbatch_label_count_total,
        "lbatch_label_count_distribution": lbatch_p_dist,
        "lbatch_lag_distribution": lbatch_lag_dist, "lbatch_weekend_count": lbatch_weekend,
        "lbatch_distinct_run": len(lbatch_groups), "lbatch_top_run": lbatch_top,
        "lbatch_largest": lbatch_largest, "lbatch_smallest": lbatch_smallest,
        "lbatch_zero_label_count": lbatch_zero, "lbatch_missing_template": lbatch_missing,
        "lbatch_with_template_bp": lbatch_with_bp, "lbatch_earliest": lbatch_earliest,
        "lbatch_latest": lbatch_latest, "lbatch_span_days": lbatch_span,
        "lbatch_live_codes": sorted(str(r["code"]) for r in lbatch_live),
        "lbatch_closed_codes": sorted(str(r["code"]) for r in lbatch_closed),
        "lbatch_status_matrix": lbatch_matrix, "by_run": lbatch_cells,
    }  # fmt: skip
