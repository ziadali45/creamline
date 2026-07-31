"""Recipes agreement: cohort agreement cells."""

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


def rtrial_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # recipe_trial dates


def mparameter_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # make_parameter dates


def rcosting_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # recipe_costing dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def rtrial_cells(
    rtrial_all: list[Record], rtrial_start: date, rtrial_end: date
) -> dict[str, object]:
    rtrial_period = [
        r for r in rtrial_all if _in(rtrial_day(r, "trial_on"), rtrial_start, rtrial_end)
    ]
    rtrial_live = [r for r in rtrial_period if r["status"] in ("recorded",)]
    rtrial_closed = [r for r in rtrial_period if r["status"] in ("verified", "void")]
    rtrial_groups = grouped_by(rtrial_period, "outcome")
    rtrial_cells: dict[str, dict[str, object]] = {}
    for rtrial_name in sorted(rtrial_groups):
        rtrial_own = rtrial_groups[rtrial_name]
        rtrial_share = ratio_bp_or_none(len(rtrial_own), len(rtrial_period))
        rtrial_mean = total_of(rtrial_own, "milk_ml") // len(rtrial_own) if rtrial_own else None
        rtrial_live_n = sum(1 for r in rtrial_own if r["status"] in ("recorded",))
        rtrial_p_own_total = total_of(rtrial_own, "milk_ml")
        rtrial_sec_own_total = total_of(rtrial_own, "actual_yield_bp")
        rtrial_cells[rtrial_name] = {
            "rtrial_count": len(rtrial_own), "rtrial_share_bp": rtrial_share,
            "rtrial_milk_ml_total": rtrial_p_own_total,
            "rtrial_actual_yield_bp_total": rtrial_sec_own_total,
            "rtrial_by_status": count_by(rtrial_own, "status"),
            "rtrial_codes": sorted(str(r["code"]) for r in rtrial_own),
            "rtrial_milk_ml_mean": rtrial_mean, "rtrial_live": rtrial_live_n,
        }  # fmt: skip
    rtrial_tot0 = total_of(rtrial_period, "milk_ml")
    rtrial_tot1 = total_of(rtrial_period, "actual_yield_bp")
    rtrial_tot2 = total_of(rtrial_period, "sensory_score")
    rtrial_ranked = sorted(rtrial_period, key=lambda r: (-int_field(r, "milk_ml"), str(r["code"])))
    rtrial_days = sorted(d for r in rtrial_period if (d := rtrial_day(r, "trial_on")))
    rtrial_weekend = sum(1 for d in rtrial_days if d.weekday() >= 5)
    rtrial_lags = [int_field(r, "actual_yield_bp") - int_field(r, "milk_ml") for r in rtrial_period]
    rtrial_matrix = {
        f"{g}|{st}": n
        for g in sorted(rtrial_groups)
        for st, n in sorted(count_by(rtrial_groups[g], "status").items())
    }
    rtrial_p_dist = distribution(int_field(r, "milk_ml") for r in rtrial_period)
    rtrial_sec_dist = distribution(int_field(r, "actual_yield_bp") for r in rtrial_period)
    rtrial_top = top_of(
        {k: len(v) for k, v in rtrial_groups.items()}, len(rtrial_period), "rtrial_rows"
    )
    rtrial_zero = sorted(str(r["code"]) for r in rtrial_period if not int_field(r, "milk_ml"))
    rtrial_missing = sorted(str(r["code"]) for r in rtrial_period if not r.get("notes"))
    rtrial_with_n = sum(1 for r in rtrial_period if r.get("notes"))
    rtrial_with_bp = ratio_bp_or_none(rtrial_with_n, len(rtrial_period))
    rtrial_per_bp = ratio_bp_or_none(rtrial_tot1, rtrial_tot0)
    rtrial_lag_dist = distribution(rtrial_lags)
    rtrial_span = (rtrial_days[-1] - rtrial_days[0]).days if len(rtrial_days) > 1 else None
    rtrial_live_bp = ratio_bp_or_none(len(rtrial_live), len(rtrial_period))
    rtrial_largest = str(rtrial_ranked[0]["code"]) if rtrial_ranked else None
    rtrial_smallest = str(rtrial_ranked[-1]["code"]) if rtrial_ranked else None
    rtrial_earliest = rtrial_days[0].isoformat() if rtrial_days else None
    rtrial_latest = rtrial_days[-1].isoformat() if rtrial_days else None
    return {
        "rtrial_period_count": len(rtrial_period), "rtrial_all_count": len(rtrial_all),
        "rtrial_by_status": count_by(rtrial_period, "status"),
        "rtrial_live_count": len(rtrial_live), "rtrial_closed_count": len(rtrial_closed),
        "rtrial_live_bp": rtrial_live_bp, "rtrial_milk_ml_total": rtrial_tot0,
        "rtrial_actual_yield_bp_total": rtrial_tot1, "rtrial_sensory_score_total": rtrial_tot2,
        "rtrial_milk_ml_distribution": rtrial_p_dist,
        "rtrial_actual_yield_bp_distribution": rtrial_sec_dist,
        "rtrial_lag_distribution": rtrial_lag_dist, "rtrial_weekend_count": rtrial_weekend,
        "rtrial_distinct_outcome": len(rtrial_groups), "rtrial_top_outcome": rtrial_top,
        "rtrial_largest": rtrial_largest, "rtrial_smallest": rtrial_smallest,
        "rtrial_zero_milk_ml": rtrial_zero, "rtrial_missing_notes": rtrial_missing,
        "rtrial_with_notes_bp": rtrial_with_bp, "rtrial_earliest": rtrial_earliest,
        "rtrial_latest": rtrial_latest, "rtrial_span_days": rtrial_span,
        "rtrial_actual_yield_bp_per_milk_ml_bp": rtrial_per_bp,
        "rtrial_live_codes": sorted(str(r["code"]) for r in rtrial_live),
        "rtrial_closed_codes": sorted(str(r["code"]) for r in rtrial_closed),
        "rtrial_status_matrix": rtrial_matrix, "by_outcome": rtrial_cells,
    }  # fmt: skip


def mparameter_cells(
    mparameter_all: list[Record], mparameter_start: date, mparameter_end: date
) -> dict[str, object]:
    mparameter_period = list(mparameter_all)  # no cohort date recorded
    mparameter_live = [r for r in mparameter_period if r["status"] in ("recorded",)]
    mparameter_closed = [r for r in mparameter_period if r["status"] in ("void",)]
    mparameter_groups = grouped_by(mparameter_period, "parameter")
    mparameter_cells: dict[str, dict[str, object]] = {}
    for mparameter_name in sorted(mparameter_groups):
        mparameter_own = mparameter_groups[mparameter_name]
        mparameter_share = ratio_bp_or_none(len(mparameter_own), len(mparameter_period))
        mparameter_mean = (
            total_of(mparameter_own, "target_value") // len(mparameter_own)
            if mparameter_own
            else None
        )
        mparameter_live_n = sum(1 for r in mparameter_own if r["status"] in ("recorded",))
        mparameter_p_own_total = total_of(mparameter_own, "target_value")
        mparameter_sec_own_total = total_of(mparameter_own, "minimum_value")
        mparameter_cells[mparameter_name] = {
            "mparameter_count": len(mparameter_own), "mparameter_share_bp": mparameter_share,
            "mparameter_target_value_total": mparameter_p_own_total,
            "mparameter_minimum_value_total": mparameter_sec_own_total,
            "mparameter_by_status": count_by(mparameter_own, "status"),
            "mparameter_codes": sorted(str(r["code"]) for r in mparameter_own),
            "mparameter_target_value_mean": mparameter_mean, "mparameter_live": mparameter_live_n,
        }  # fmt: skip
    mparameter_tot0 = total_of(mparameter_period, "target_value")
    mparameter_tot1 = total_of(mparameter_period, "minimum_value")
    mparameter_tot2 = total_of(mparameter_period, "maximum_value")
    mparameter_ranked = sorted(
        mparameter_period, key=lambda r: (-int_field(r, "target_value"), str(r["code"]))
    )
    mparameter_days: list[date] = []
    mparameter_weekend = 0
    mparameter_lags = [
        int_field(r, "minimum_value") - int_field(r, "target_value") for r in mparameter_period
    ]
    mparameter_matrix = {
        f"{g}|{st}": n
        for g in sorted(mparameter_groups)
        for st, n in sorted(count_by(mparameter_groups[g], "status").items())
    }
    mparameter_p_dist = distribution(int_field(r, "target_value") for r in mparameter_period)
    mparameter_sec_dist = distribution(int_field(r, "minimum_value") for r in mparameter_period)
    mparameter_top = top_of(
        {k: len(v) for k, v in mparameter_groups.items()}, len(mparameter_period), "mparameter_rows"
    )
    mparameter_zero = sorted(
        str(r["code"]) for r in mparameter_period if not int_field(r, "target_value")
    )
    mparameter_per_bp = ratio_bp_or_none(mparameter_tot1, mparameter_tot0)
    mparameter_lag_dist = distribution(mparameter_lags)
    mparameter_span = (
        (mparameter_days[-1] - mparameter_days[0]).days if len(mparameter_days) > 1 else None
    )
    mparameter_live_bp = ratio_bp_or_none(len(mparameter_live), len(mparameter_period))
    mparameter_largest = str(mparameter_ranked[0]["code"]) if mparameter_ranked else None
    mparameter_smallest = str(mparameter_ranked[-1]["code"]) if mparameter_ranked else None
    mparameter_earliest = mparameter_days[0].isoformat() if mparameter_days else None
    mparameter_latest = mparameter_days[-1].isoformat() if mparameter_days else None
    return {
        "mparameter_period_count": len(mparameter_period),
        "mparameter_all_count": len(mparameter_all),
        "mparameter_by_status": count_by(mparameter_period, "status"),
        "mparameter_live_count": len(mparameter_live),
        "mparameter_closed_count": len(mparameter_closed),
        "mparameter_live_bp": mparameter_live_bp,
        "mparameter_target_value_total": mparameter_tot0,
        "mparameter_minimum_value_total": mparameter_tot1,
        "mparameter_maximum_value_total": mparameter_tot2,
        "mparameter_target_value_distribution": mparameter_p_dist,
        "mparameter_minimum_value_distribution": mparameter_sec_dist,
        "mparameter_lag_distribution": mparameter_lag_dist,
        "mparameter_weekend_count": mparameter_weekend,
        "mparameter_distinct_parameter": len(mparameter_groups),
        "mparameter_top_parameter": mparameter_top, "mparameter_largest": mparameter_largest,
        "mparameter_smallest": mparameter_smallest,
        "mparameter_zero_target_value": mparameter_zero,
        "mparameter_earliest": mparameter_earliest, "mparameter_latest": mparameter_latest,
        "mparameter_span_days": mparameter_span,
        "mparameter_minimum_value_per_target_value_bp": mparameter_per_bp,
        "mparameter_live_codes": sorted(str(r["code"]) for r in mparameter_live),
        "mparameter_closed_codes": sorted(str(r["code"]) for r in mparameter_closed),
        "mparameter_status_matrix": mparameter_matrix, "by_parameter": mparameter_cells,
    }  # fmt: skip


def rcosting_cells(
    rcosting_all: list[Record], rcosting_start: date, rcosting_end: date
) -> dict[str, object]:
    rcosting_period = [
        r for r in rcosting_all if _in(rcosting_day(r, "costed_on"), rcosting_start, rcosting_end)
    ]
    rcosting_live = [r for r in rcosting_period if r["status"] in ("draft", "published")]
    rcosting_closed = [r for r in rcosting_period if r["status"] in ("superseded",)]
    rcosting_groups = grouped_by(rcosting_period, "recipe")
    rcosting_cells: dict[str, dict[str, object]] = {}
    for rcosting_name in sorted(rcosting_groups):
        rcosting_own = rcosting_groups[rcosting_name]
        rcosting_share = ratio_bp_or_none(len(rcosting_own), len(rcosting_period))
        rcosting_mean = (
            total_of(rcosting_own, "milk_cost_cents_per_100l") // len(rcosting_own)
            if rcosting_own
            else None
        )
        rcosting_live_n = sum(1 for r in rcosting_own if r["status"] in ("draft", "published"))
        rcosting_p_own_total = total_of(rcosting_own, "milk_cost_cents_per_100l")
        rcosting_sec_own_total = total_of(rcosting_own, "ingredient_cost_cents_per_100l")
        rcosting_cells[rcosting_name] = {
            "rcosting_count": len(rcosting_own), "rcosting_share_bp": rcosting_share,
            "rcosting_milk_cost_cents_per_100l_total": rcosting_p_own_total,
            "rcosting_ingredient_cost_cents_per_100l_total": rcosting_sec_own_total,
            "rcosting_by_status": count_by(rcosting_own, "status"),
            "rcosting_codes": sorted(str(r["code"]) for r in rcosting_own),
            "rcosting_milk_cost_cents_per_100l_mean": rcosting_mean,
            "rcosting_live": rcosting_live_n,
        }  # fmt: skip
    rcosting_tot0 = total_of(rcosting_period, "milk_cost_cents_per_100l")
    rcosting_tot1 = total_of(rcosting_period, "ingredient_cost_cents_per_100l")
    rcosting_tot2 = total_of(rcosting_period, "labour_cost_cents_per_100l")
    rcosting_ranked = sorted(
        rcosting_period, key=lambda r: (-int_field(r, "milk_cost_cents_per_100l"), str(r["code"]))
    )
    rcosting_days = sorted(d for r in rcosting_period if (d := rcosting_day(r, "costed_on")))
    rcosting_weekend = sum(1 for d in rcosting_days if d.weekday() >= 5)
    rcosting_lags = [
        int_field(r, "ingredient_cost_cents_per_100l") - int_field(r, "milk_cost_cents_per_100l")
        for r in rcosting_period
    ]
    rcosting_matrix = {
        f"{g}|{st}": n
        for g in sorted(rcosting_groups)
        for st, n in sorted(count_by(rcosting_groups[g], "status").items())
    }
    rcosting_p_dist = distribution(
        int_field(r, "milk_cost_cents_per_100l") for r in rcosting_period
    )
    rcosting_sec_dist = distribution(
        int_field(r, "ingredient_cost_cents_per_100l") for r in rcosting_period
    )
    rcosting_top = top_of(
        {k: len(v) for k, v in rcosting_groups.items()}, len(rcosting_period), "rcosting_rows"
    )
    rcosting_zero = sorted(
        str(r["code"]) for r in rcosting_period if not int_field(r, "milk_cost_cents_per_100l")
    )
    rcosting_per_bp = ratio_bp_or_none(rcosting_tot1, rcosting_tot0)
    rcosting_lag_dist = distribution(rcosting_lags)
    rcosting_span = (rcosting_days[-1] - rcosting_days[0]).days if len(rcosting_days) > 1 else None
    rcosting_live_bp = ratio_bp_or_none(len(rcosting_live), len(rcosting_period))
    rcosting_largest = str(rcosting_ranked[0]["code"]) if rcosting_ranked else None
    rcosting_smallest = str(rcosting_ranked[-1]["code"]) if rcosting_ranked else None
    rcosting_earliest = rcosting_days[0].isoformat() if rcosting_days else None
    rcosting_latest = rcosting_days[-1].isoformat() if rcosting_days else None
    return {
        "rcosting_period_count": len(rcosting_period), "rcosting_all_count": len(rcosting_all),
        "rcosting_by_status": count_by(rcosting_period, "status"),
        "rcosting_live_count": len(rcosting_live), "rcosting_closed_count": len(rcosting_closed),
        "rcosting_live_bp": rcosting_live_bp,
        "rcosting_milk_cost_cents_per_100l_total": rcosting_tot0,
        "rcosting_ingredient_cost_cents_per_100l_total": rcosting_tot1,
        "rcosting_labour_cost_cents_per_100l_total": rcosting_tot2,
        "rcosting_milk_cost_cents_per_100l_distribution": rcosting_p_dist,
        "rcosting_ingredient_cost_cents_per_100l_distribution": rcosting_sec_dist,
        "rcosting_lag_distribution": rcosting_lag_dist,
        "rcosting_weekend_count": rcosting_weekend,
        "rcosting_distinct_recipe": len(rcosting_groups), "rcosting_top_recipe": rcosting_top,
        "rcosting_largest": rcosting_largest, "rcosting_smallest": rcosting_smallest,
        "rcosting_zero_milk_cost_cents_per_100l": rcosting_zero,
        "rcosting_earliest": rcosting_earliest, "rcosting_latest": rcosting_latest,
        "rcosting_span_days": rcosting_span,
        "rcosting_ingredient_cost_cents_per_100l_per_milk_cost_cents_per_100l_bp": rcosting_per_bp,
        "rcosting_live_codes": sorted(str(r["code"]) for r in rcosting_live),
        "rcosting_closed_codes": sorted(str(r["code"]) for r in rcosting_closed),
        "rcosting_status_matrix": rcosting_matrix, "by_recipe": rcosting_cells,
    }  # fmt: skip
