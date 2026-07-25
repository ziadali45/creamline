"""Dairy sections: cohort agreement cells."""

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


def cbatch_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # cream_batch dates


def bchurn_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # butter_churn dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def cbatch_cells(
    cbatch_all: list[Record], cbatch_start: date, cbatch_end: date
) -> dict[str, object]:
    cbatch_period = [
        r for r in cbatch_all if _in(cbatch_day(r, "separated_on"), cbatch_start, cbatch_end)
    ]
    cbatch_live = [r for r in cbatch_period if r["status"] in ("separated",)]
    cbatch_closed = [r for r in cbatch_period if r["status"] in ("churned", "used", "discarded")]
    cbatch_groups = grouped_by(cbatch_period, "silo")
    cbatch_cells: dict[str, dict[str, object]] = {}
    for cbatch_name in sorted(cbatch_groups):
        cbatch_own = cbatch_groups[cbatch_name]
        cbatch_share = ratio_bp_or_none(len(cbatch_own), len(cbatch_period))
        cbatch_mean = total_of(cbatch_own, "input_ml") // len(cbatch_own) if cbatch_own else None
        cbatch_live_n = sum(1 for r in cbatch_own if r["status"] in ("separated",))
        cbatch_p_own_total = total_of(cbatch_own, "input_ml")
        cbatch_sec_own_total = total_of(cbatch_own, "cream_ml")
        cbatch_cells[cbatch_name] = {
            "cbatch_count": len(cbatch_own), "cbatch_share_bp": cbatch_share,
            "cbatch_input_ml_total": cbatch_p_own_total,
            "cbatch_cream_ml_total": cbatch_sec_own_total,
            "cbatch_by_status": count_by(cbatch_own, "status"),
            "cbatch_codes": sorted(str(r["code"]) for r in cbatch_own),
            "cbatch_input_ml_mean": cbatch_mean, "cbatch_live": cbatch_live_n,
        }  # fmt: skip
    cbatch_input_ml_total = total_of(cbatch_period, "input_ml")
    cbatch_cream_ml_total = total_of(cbatch_period, "cream_ml")
    cbatch_skim_ml_total = total_of(cbatch_period, "skim_ml")
    cbatch_ranked = sorted(cbatch_period, key=lambda r: (-int_field(r, "input_ml"), str(r["code"])))
    cbatch_days = sorted(d for r in cbatch_period if (d := cbatch_day(r, "separated_on")))
    cbatch_weekend = sum(1 for d in cbatch_days if d.weekday() >= 5)
    cbatch_lags = [int_field(r, "cream_ml") - int_field(r, "input_ml") for r in cbatch_period]
    cbatch_matrix = {
        f"{g}|{st}": n
        for g in sorted(cbatch_groups)
        for st, n in sorted(count_by(cbatch_groups[g], "status").items())
    }
    cbatch_p_dist = distribution(int_field(r, "input_ml") for r in cbatch_period)
    cbatch_sec_dist = distribution(int_field(r, "cream_ml") for r in cbatch_period)
    cbatch_top = top_of(
        {k: len(v) for k, v in cbatch_groups.items()}, len(cbatch_period), "cbatch_rows"
    )
    cbatch_zero = sorted(str(r["code"]) for r in cbatch_period if not int_field(r, "input_ml"))
    cbatch_missing = sorted(str(r["code"]) for r in cbatch_period if not r.get("fat_bp"))
    cbatch_with_n = sum(1 for r in cbatch_period if r.get("fat_bp"))
    cbatch_with_bp = ratio_bp_or_none(cbatch_with_n, len(cbatch_period))
    cbatch_per_bp = ratio_bp_or_none(cbatch_cream_ml_total, cbatch_input_ml_total)
    cbatch_lag_dist = distribution(cbatch_lags)
    cbatch_span = (cbatch_days[-1] - cbatch_days[0]).days if len(cbatch_days) > 1 else None
    cbatch_live_bp = ratio_bp_or_none(len(cbatch_live), len(cbatch_period))
    cbatch_largest = str(cbatch_ranked[0]["code"]) if cbatch_ranked else None
    cbatch_smallest = str(cbatch_ranked[-1]["code"]) if cbatch_ranked else None
    cbatch_earliest = cbatch_days[0].isoformat() if cbatch_days else None
    cbatch_latest = cbatch_days[-1].isoformat() if cbatch_days else None
    return {
        "cbatch_period_count": len(cbatch_period), "cbatch_all_count": len(cbatch_all),
        "cbatch_by_status": count_by(cbatch_period, "status"),
        "cbatch_live_count": len(cbatch_live), "cbatch_closed_count": len(cbatch_closed),
        "cbatch_live_bp": cbatch_live_bp, "cbatch_input_ml_total": cbatch_input_ml_total,
        "cbatch_cream_ml_total": cbatch_cream_ml_total,
        "cbatch_skim_ml_total": cbatch_skim_ml_total,
        "cbatch_input_ml_distribution": cbatch_p_dist,
        "cbatch_cream_ml_distribution": cbatch_sec_dist,
        "cbatch_lag_distribution": cbatch_lag_dist, "cbatch_weekend_count": cbatch_weekend,
        "cbatch_distinct_silo": len(cbatch_groups), "cbatch_top_silo": cbatch_top,
        "cbatch_largest": cbatch_largest, "cbatch_smallest": cbatch_smallest,
        "cbatch_zero_input_ml": cbatch_zero, "cbatch_missing_fat_bp": cbatch_missing,
        "cbatch_with_fat_bp_bp": cbatch_with_bp, "cbatch_earliest": cbatch_earliest,
        "cbatch_latest": cbatch_latest, "cbatch_span_days": cbatch_span,
        "cbatch_cream_ml_per_input_ml_bp": cbatch_per_bp,
        "cbatch_live_codes": sorted(str(r["code"]) for r in cbatch_live),
        "cbatch_closed_codes": sorted(str(r["code"]) for r in cbatch_closed),
        "cbatch_status_matrix": cbatch_matrix, "by_silo": cbatch_cells,
    }  # fmt: skip


def bchurn_cells(
    bchurn_all: list[Record], bchurn_start: date, bchurn_end: date
) -> dict[str, object]:
    bchurn_period = [
        r for r in bchurn_all if _in(bchurn_day(r, "churned_on"), bchurn_start, bchurn_end)
    ]
    bchurn_live = [r for r in bchurn_period if r["status"] in ("churned",)]
    bchurn_closed = [r for r in bchurn_period if r["status"] in ("packed", "discarded")]
    bchurn_groups = grouped_by(bchurn_period, "cream_batch")
    bchurn_cells: dict[str, dict[str, object]] = {}
    for bchurn_name in sorted(bchurn_groups):
        bchurn_own = bchurn_groups[bchurn_name]
        bchurn_share = ratio_bp_or_none(len(bchurn_own), len(bchurn_period))
        bchurn_mean = (
            total_of(bchurn_own, "butter_grams") // len(bchurn_own) if bchurn_own else None
        )
        bchurn_live_n = sum(1 for r in bchurn_own if r["status"] in ("churned",))
        bchurn_p_own_total = total_of(bchurn_own, "butter_grams")
        bchurn_sec_own_total = total_of(bchurn_own, "buttermilk_ml")
        bchurn_cells[bchurn_name] = {
            "bchurn_count": len(bchurn_own), "bchurn_share_bp": bchurn_share,
            "bchurn_butter_grams_total": bchurn_p_own_total,
            "bchurn_buttermilk_ml_total": bchurn_sec_own_total,
            "bchurn_by_status": count_by(bchurn_own, "status"),
            "bchurn_codes": sorted(str(r["code"]) for r in bchurn_own),
            "bchurn_butter_grams_mean": bchurn_mean, "bchurn_live": bchurn_live_n,
        }  # fmt: skip
    bchurn_butter_grams_total = total_of(bchurn_period, "butter_grams")
    bchurn_buttermilk_ml_total = total_of(bchurn_period, "buttermilk_ml")
    bchurn_salt_bp_total = total_of(bchurn_period, "salt_bp")
    bchurn_ranked = sorted(
        bchurn_period, key=lambda r: (-int_field(r, "butter_grams"), str(r["code"]))
    )
    bchurn_days = sorted(d for r in bchurn_period if (d := bchurn_day(r, "churned_on")))
    bchurn_weekend = sum(1 for d in bchurn_days if d.weekday() >= 5)
    bchurn_lags = [
        int_field(r, "buttermilk_ml") - int_field(r, "butter_grams") for r in bchurn_period
    ]
    bchurn_matrix = {
        f"{g}|{st}": n
        for g in sorted(bchurn_groups)
        for st, n in sorted(count_by(bchurn_groups[g], "status").items())
    }
    bchurn_p_dist = distribution(int_field(r, "butter_grams") for r in bchurn_period)
    bchurn_sec_dist = distribution(int_field(r, "buttermilk_ml") for r in bchurn_period)
    bchurn_top = top_of(
        {k: len(v) for k, v in bchurn_groups.items()}, len(bchurn_period), "bchurn_rows"
    )
    bchurn_zero = sorted(str(r["code"]) for r in bchurn_period if not int_field(r, "butter_grams"))
    bchurn_per_bp = ratio_bp_or_none(bchurn_buttermilk_ml_total, bchurn_butter_grams_total)
    bchurn_lag_dist = distribution(bchurn_lags)
    bchurn_span = (bchurn_days[-1] - bchurn_days[0]).days if len(bchurn_days) > 1 else None
    bchurn_live_bp = ratio_bp_or_none(len(bchurn_live), len(bchurn_period))
    bchurn_largest = str(bchurn_ranked[0]["code"]) if bchurn_ranked else None
    bchurn_smallest = str(bchurn_ranked[-1]["code"]) if bchurn_ranked else None
    bchurn_earliest = bchurn_days[0].isoformat() if bchurn_days else None
    bchurn_latest = bchurn_days[-1].isoformat() if bchurn_days else None
    return {
        "bchurn_period_count": len(bchurn_period), "bchurn_all_count": len(bchurn_all),
        "bchurn_by_status": count_by(bchurn_period, "status"),
        "bchurn_live_count": len(bchurn_live), "bchurn_closed_count": len(bchurn_closed),
        "bchurn_live_bp": bchurn_live_bp, "bchurn_butter_grams_total": bchurn_butter_grams_total,
        "bchurn_buttermilk_ml_total": bchurn_buttermilk_ml_total,
        "bchurn_salt_bp_total": bchurn_salt_bp_total,
        "bchurn_butter_grams_distribution": bchurn_p_dist,
        "bchurn_buttermilk_ml_distribution": bchurn_sec_dist,
        "bchurn_lag_distribution": bchurn_lag_dist, "bchurn_weekend_count": bchurn_weekend,
        "bchurn_distinct_cream_batch": len(bchurn_groups), "bchurn_top_cream_batch": bchurn_top,
        "bchurn_largest": bchurn_largest, "bchurn_smallest": bchurn_smallest,
        "bchurn_zero_butter_grams": bchurn_zero, "bchurn_earliest": bchurn_earliest,
        "bchurn_latest": bchurn_latest, "bchurn_span_days": bchurn_span,
        "bchurn_buttermilk_ml_per_butter_grams_bp": bchurn_per_bp,
        "bchurn_live_codes": sorted(str(r["code"]) for r in bchurn_live),
        "bchurn_closed_codes": sorted(str(r["code"]) for r in bchurn_closed),
        "bchurn_status_matrix": bchurn_matrix, "by_cream_batch": bchurn_cells,
    }  # fmt: skip
