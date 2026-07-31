"""Recipes sections: cohort agreement cells."""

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


def crecipe_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # cheese_recipe dates


def ringredient_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # recipe_ingredient dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def crecipe_cells(
    crecipe_all: list[Record], crecipe_start: date, crecipe_end: date
) -> dict[str, object]:
    crecipe_period = list(crecipe_all)  # no cohort date recorded
    crecipe_live = [r for r in crecipe_period if r["status"] in ("draft", "active")]
    crecipe_closed = [r for r in crecipe_period if r["status"] in ("retired",)]
    crecipe_groups = grouped_by(crecipe_period, "style")
    crecipe_cells: dict[str, dict[str, object]] = {}
    for crecipe_name in sorted(crecipe_groups):
        crecipe_own = crecipe_groups[crecipe_name]
        crecipe_share = ratio_bp_or_none(len(crecipe_own), len(crecipe_period))
        crecipe_mean = (
            total_of(crecipe_own, "target_yield_bp") // len(crecipe_own) if crecipe_own else None
        )
        crecipe_live_n = sum(1 for r in crecipe_own if r["status"] in ("draft", "active"))
        crecipe_p_own_total = total_of(crecipe_own, "target_yield_bp")
        crecipe_sec_own_total = total_of(crecipe_own, "min_age_days")
        crecipe_cells[crecipe_name] = {
            "crecipe_count": len(crecipe_own), "crecipe_share_bp": crecipe_share,
            "crecipe_target_yield_bp_total": crecipe_p_own_total,
            "crecipe_min_age_days_total": crecipe_sec_own_total,
            "crecipe_by_status": count_by(crecipe_own, "status"),
            "crecipe_codes": sorted(str(r["code"]) for r in crecipe_own),
            "crecipe_target_yield_bp_mean": crecipe_mean, "crecipe_live": crecipe_live_n,
        }  # fmt: skip
    crecipe_tot0 = total_of(crecipe_period, "target_yield_bp")
    crecipe_tot1 = total_of(crecipe_period, "min_age_days")
    crecipe_ranked = sorted(
        crecipe_period, key=lambda r: (-int_field(r, "target_yield_bp"), str(r["code"]))
    )
    crecipe_days: list[date] = []
    crecipe_weekend = 0
    crecipe_lags = [
        int_field(r, "min_age_days") - int_field(r, "target_yield_bp") for r in crecipe_period
    ]
    crecipe_matrix = {
        f"{g}|{st}": n
        for g in sorted(crecipe_groups)
        for st, n in sorted(count_by(crecipe_groups[g], "status").items())
    }
    crecipe_p_dist = distribution(int_field(r, "target_yield_bp") for r in crecipe_period)
    crecipe_sec_dist = distribution(int_field(r, "min_age_days") for r in crecipe_period)
    crecipe_top = top_of(
        {k: len(v) for k, v in crecipe_groups.items()}, len(crecipe_period), "crecipe_rows"
    )
    crecipe_zero = sorted(
        str(r["code"]) for r in crecipe_period if not int_field(r, "target_yield_bp")
    )
    crecipe_per_bp = ratio_bp_or_none(crecipe_tot1, crecipe_tot0)
    crecipe_lag_dist = distribution(crecipe_lags)
    crecipe_span = (crecipe_days[-1] - crecipe_days[0]).days if len(crecipe_days) > 1 else None
    crecipe_live_bp = ratio_bp_or_none(len(crecipe_live), len(crecipe_period))
    crecipe_largest = str(crecipe_ranked[0]["code"]) if crecipe_ranked else None
    crecipe_smallest = str(crecipe_ranked[-1]["code"]) if crecipe_ranked else None
    crecipe_earliest = crecipe_days[0].isoformat() if crecipe_days else None
    crecipe_latest = crecipe_days[-1].isoformat() if crecipe_days else None
    return {
        "crecipe_period_count": len(crecipe_period), "crecipe_all_count": len(crecipe_all),
        "crecipe_by_status": count_by(crecipe_period, "status"),
        "crecipe_live_count": len(crecipe_live), "crecipe_closed_count": len(crecipe_closed),
        "crecipe_live_bp": crecipe_live_bp, "crecipe_target_yield_bp_total": crecipe_tot0,
        "crecipe_min_age_days_total": crecipe_tot1,
        "crecipe_target_yield_bp_distribution": crecipe_p_dist,
        "crecipe_min_age_days_distribution": crecipe_sec_dist,
        "crecipe_lag_distribution": crecipe_lag_dist, "crecipe_weekend_count": crecipe_weekend,
        "crecipe_distinct_style": len(crecipe_groups), "crecipe_top_style": crecipe_top,
        "crecipe_largest": crecipe_largest, "crecipe_smallest": crecipe_smallest,
        "crecipe_zero_target_yield_bp": crecipe_zero, "crecipe_earliest": crecipe_earliest,
        "crecipe_latest": crecipe_latest, "crecipe_span_days": crecipe_span,
        "crecipe_min_age_days_per_target_yield_bp_bp": crecipe_per_bp,
        "crecipe_live_codes": sorted(str(r["code"]) for r in crecipe_live),
        "crecipe_closed_codes": sorted(str(r["code"]) for r in crecipe_closed),
        "crecipe_status_matrix": crecipe_matrix, "by_style": crecipe_cells,
    }  # fmt: skip


def ringredient_cells(
    ringredient_all: list[Record], ringredient_start: date, ringredient_end: date
) -> dict[str, object]:
    ringredient_period = list(ringredient_all)  # no cohort date recorded
    ringredient_live = [r for r in ringredient_period if r["status"] in ("recorded",)]
    ringredient_closed = [r for r in ringredient_period if r["status"] in ("void",)]
    ringredient_groups = grouped_by(ringredient_period, "ingredient")
    ringredient_cells: dict[str, dict[str, object]] = {}
    for ringredient_name in sorted(ringredient_groups):
        ringredient_own = ringredient_groups[ringredient_name]
        ringredient_share = ratio_bp_or_none(len(ringredient_own), len(ringredient_period))
        ringredient_mean = (
            total_of(ringredient_own, "grams_per_100l") // len(ringredient_own)
            if ringredient_own
            else None
        )
        ringredient_live_n = sum(1 for r in ringredient_own if r["status"] in ("recorded",))
        ringredient_p_own_total = total_of(ringredient_own, "grams_per_100l")
        ringredient_cells[ringredient_name] = {
            "ringredient_count": len(ringredient_own), "ringredient_share_bp": ringredient_share,
            "ringredient_grams_per_100l_total": ringredient_p_own_total,
            "ringredient_own_count": len(ringredient_own),
            "ringredient_by_status": count_by(ringredient_own, "status"),
            "ringredient_codes": sorted(str(r["code"]) for r in ringredient_own),
            "ringredient_grams_per_100l_mean": ringredient_mean,
            "ringredient_live": ringredient_live_n,
        }  # fmt: skip
    ringredient_tot0 = total_of(ringredient_period, "grams_per_100l")
    ringredient_ranked = sorted(
        ringredient_period, key=lambda r: (-int_field(r, "grams_per_100l"), str(r["code"]))
    )
    ringredient_days: list[date] = []
    ringredient_weekend = 0
    ringredient_lags = [
        int_field(r, "grams_per_100l") - int_field(r, "grams_per_100l") for r in ringredient_period
    ]
    ringredient_matrix = {
        f"{g}|{st}": n
        for g in sorted(ringredient_groups)
        for st, n in sorted(count_by(ringredient_groups[g], "status").items())
    }
    ringredient_p_dist = distribution(int_field(r, "grams_per_100l") for r in ringredient_period)
    ringredient_top = top_of(
        {k: len(v) for k, v in ringredient_groups.items()},
        len(ringredient_period),
        "ringredient_rows",
    )
    ringredient_zero = sorted(
        str(r["code"]) for r in ringredient_period if not int_field(r, "grams_per_100l")
    )
    ringredient_lag_dist = distribution(ringredient_lags)
    ringredient_span = (
        (ringredient_days[-1] - ringredient_days[0]).days if len(ringredient_days) > 1 else None
    )
    ringredient_live_bp = ratio_bp_or_none(len(ringredient_live), len(ringredient_period))
    ringredient_largest = str(ringredient_ranked[0]["code"]) if ringredient_ranked else None
    ringredient_smallest = str(ringredient_ranked[-1]["code"]) if ringredient_ranked else None
    ringredient_earliest = ringredient_days[0].isoformat() if ringredient_days else None
    ringredient_latest = ringredient_days[-1].isoformat() if ringredient_days else None
    return {
        "ringredient_period_count": len(ringredient_period),
        "ringredient_all_count": len(ringredient_all),
        "ringredient_by_status": count_by(ringredient_period, "status"),
        "ringredient_live_count": len(ringredient_live),
        "ringredient_closed_count": len(ringredient_closed),
        "ringredient_live_bp": ringredient_live_bp,
        "ringredient_grams_per_100l_total": ringredient_tot0,
        "ringredient_grams_per_100l_distribution": ringredient_p_dist,
        "ringredient_lag_distribution": ringredient_lag_dist,
        "ringredient_weekend_count": ringredient_weekend,
        "ringredient_distinct_ingredient": len(ringredient_groups),
        "ringredient_top_ingredient": ringredient_top, "ringredient_largest": ringredient_largest,
        "ringredient_smallest": ringredient_smallest,
        "ringredient_zero_grams_per_100l": ringredient_zero,
        "ringredient_earliest": ringredient_earliest, "ringredient_latest": ringredient_latest,
        "ringredient_span_days": ringredient_span,
        "ringredient_live_codes": sorted(str(r["code"]) for r in ringredient_live),
        "ringredient_closed_codes": sorted(str(r["code"]) for r in ringredient_closed),
        "ringredient_status_matrix": ringredient_matrix, "by_ingredient": ringredient_cells,
    }  # fmt: skip
