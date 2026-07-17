"""Moulding agreement: cohort agreement cells."""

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


def bbatch_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # brine_batch dates


def bimmersion_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # brine_immersion dates


def btest_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # brine_test dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def bbatch_cells(
    bbatch_all: list[Record], bbatch_start: date, bbatch_end: date
) -> dict[str, object]:
    bbatch_period = [
        r for r in bbatch_all if _in(bbatch_day(r, "made_on"), bbatch_start, bbatch_end)
    ]
    bbatch_live = [r for r in bbatch_period if r["status"] in ("active",)]
    bbatch_closed = [r for r in bbatch_period if r["status"] in ("spent", "archived")]
    bbatch_groups = grouped_by(bbatch_period, "status")
    bbatch_cells: dict[str, dict[str, object]] = {}
    for bbatch_name in sorted(bbatch_groups):
        bbatch_own = bbatch_groups[bbatch_name]
        bbatch_share = ratio_bp_or_none(len(bbatch_own), len(bbatch_period))
        bbatch_mean = (
            total_of(bbatch_own, "concentration_bp") // len(bbatch_own) if bbatch_own else None
        )
        bbatch_live_n = sum(1 for r in bbatch_own if r["status"] in ("active",))
        bbatch_cells[bbatch_name] = {
            "bbatch_count": len(bbatch_own), "bbatch_share_bp": bbatch_share,
            "bbatch_concentration_bp_total": total_of(bbatch_own, "concentration_bp"),
            "bbatch_volume_ml_total": total_of(bbatch_own, "volume_ml"),
            "bbatch_by_status": count_by(bbatch_own, "status"),
            "bbatch_codes": sorted(str(r["code"]) for r in bbatch_own),
            "bbatch_concentration_bp_mean": bbatch_mean, "bbatch_live": bbatch_live_n,
        }  # fmt: skip
    bbatch_concentration_bp_total = total_of(bbatch_period, "concentration_bp")
    bbatch_volume_ml_total = total_of(bbatch_period, "volume_ml")
    bbatch_reuse_count_total = total_of(bbatch_period, "reuse_count")
    bbatch_max_reuses_total = total_of(bbatch_period, "max_reuses")
    bbatch_ranked = sorted(
        bbatch_period, key=lambda r: (-int_field(r, "concentration_bp"), str(r["code"]))
    )
    bbatch_days = sorted(d for r in bbatch_period if (d := bbatch_day(r, "made_on")))
    bbatch_weekend = sum(1 for d in bbatch_days if d.weekday() >= 5)
    bbatch_lags = [
        int_field(r, "volume_ml") - int_field(r, "concentration_bp") for r in bbatch_period
    ]
    bbatch_matrix = {
        f"{g}|{st}": n
        for g in sorted(bbatch_groups)
        for st, n in sorted(count_by(bbatch_groups[g], "status").items())
    }
    bbatch_p_dist = distribution(int_field(r, "concentration_bp") for r in bbatch_period)
    bbatch_sec_dist = distribution(int_field(r, "volume_ml") for r in bbatch_period)
    bbatch_top = top_of(
        {k: len(v) for k, v in bbatch_groups.items()}, len(bbatch_period), "bbatch_rows"
    )
    bbatch_zero = sorted(
        str(r["code"]) for r in bbatch_period if not int_field(r, "concentration_bp")
    )
    bbatch_per_bp = ratio_bp_or_none(bbatch_volume_ml_total, bbatch_concentration_bp_total)
    bbatch_lag_dist = distribution(bbatch_lags)
    bbatch_span = (bbatch_days[-1] - bbatch_days[0]).days if len(bbatch_days) > 1 else None
    return {
        "bbatch_period_count": len(bbatch_period), "bbatch_all_count": len(bbatch_all),
        "bbatch_by_status": count_by(bbatch_period, "status"),
        "bbatch_live_count": len(bbatch_live), "bbatch_closed_count": len(bbatch_closed),
        "bbatch_live_bp": ratio_bp_or_none(len(bbatch_live), len(bbatch_period)),
        "bbatch_concentration_bp_total": bbatch_concentration_bp_total,
        "bbatch_volume_ml_total": bbatch_volume_ml_total,
        "bbatch_reuse_count_total": bbatch_reuse_count_total,
        "bbatch_max_reuses_total": bbatch_max_reuses_total,
        "bbatch_concentration_bp_distribution": bbatch_p_dist,
        "bbatch_volume_ml_distribution": bbatch_sec_dist,
        "bbatch_lag_distribution": bbatch_lag_dist, "bbatch_weekend_count": bbatch_weekend,
        "bbatch_distinct_status": len(bbatch_groups), "bbatch_top_status": bbatch_top,
        "bbatch_largest": str(bbatch_ranked[0]["code"]) if bbatch_ranked else None,
        "bbatch_smallest": str(bbatch_ranked[-1]["code"]) if bbatch_ranked else None,
        "bbatch_zero_concentration_bp": bbatch_zero,
        "bbatch_earliest": bbatch_days[0].isoformat() if bbatch_days else None,
        "bbatch_latest": bbatch_days[-1].isoformat() if bbatch_days else None,
        "bbatch_span_days": bbatch_span,
        "bbatch_volume_ml_per_concentration_bp_bp": bbatch_per_bp,
        "bbatch_live_codes": sorted(str(r["code"]) for r in bbatch_live),
        "bbatch_closed_codes": sorted(str(r["code"]) for r in bbatch_closed),
        "bbatch_status_matrix": bbatch_matrix, "by_status": bbatch_cells,
    }  # fmt: skip


def bimmersion_cells(
    bimmersion_all: list[Record], bimmersion_start: date, bimmersion_end: date
) -> dict[str, object]:
    bimmersion_period = [
        r
        for r in bimmersion_all
        if _in(bimmersion_day(r, "immersed_on"), bimmersion_start, bimmersion_end)
    ]
    bimmersion_live = [r for r in bimmersion_period if r["status"] in ("immersed",)]
    bimmersion_closed = [r for r in bimmersion_period if r["status"] in ("removed", "void")]
    bimmersion_groups = grouped_by(bimmersion_period, "brine")
    bimmersion_cells: dict[str, dict[str, object]] = {}
    for bimmersion_name in sorted(bimmersion_groups):
        bimmersion_own = bimmersion_groups[bimmersion_name]
        bimmersion_share = ratio_bp_or_none(len(bimmersion_own), len(bimmersion_period))
        bimmersion_mean = (
            total_of(bimmersion_own, "wheel_count") // len(bimmersion_own)
            if bimmersion_own
            else None
        )
        bimmersion_live_n = sum(1 for r in bimmersion_own if r["status"] in ("immersed",))
        bimmersion_cells[bimmersion_name] = {
            "bimmersion_count": len(bimmersion_own), "bimmersion_share_bp": bimmersion_share,
            "bimmersion_wheel_count_total": total_of(bimmersion_own, "wheel_count"),
            "bimmersion_planned_hours_total": total_of(bimmersion_own, "planned_hours"),
            "bimmersion_by_status": count_by(bimmersion_own, "status"),
            "bimmersion_codes": sorted(str(r["code"]) for r in bimmersion_own),
            "bimmersion_wheel_count_mean": bimmersion_mean, "bimmersion_live": bimmersion_live_n,
        }  # fmt: skip
    bimmersion_wheel_count_total = total_of(bimmersion_period, "wheel_count")
    bimmersion_planned_hours_total = total_of(bimmersion_period, "planned_hours")
    bimmersion_ranked = sorted(
        bimmersion_period, key=lambda r: (-int_field(r, "wheel_count"), str(r["code"]))
    )
    bimmersion_days = sorted(
        d for r in bimmersion_period if (d := bimmersion_day(r, "immersed_on"))
    )
    bimmersion_weekend = sum(1 for d in bimmersion_days if d.weekday() >= 5)
    bimmersion_lags = [
        (a - b).days
        for r in bimmersion_period
        if (a := bimmersion_day(r, "removed_on")) and (b := bimmersion_day(r, "immersed_on"))
    ]
    bimmersion_matrix = {
        f"{g}|{st}": n
        for g in sorted(bimmersion_groups)
        for st, n in sorted(count_by(bimmersion_groups[g], "status").items())
    }
    bimmersion_p_dist = distribution(int_field(r, "wheel_count") for r in bimmersion_period)
    bimmersion_sec_dist = distribution(int_field(r, "planned_hours") for r in bimmersion_period)
    bimmersion_top = top_of(
        {k: len(v) for k, v in bimmersion_groups.items()}, len(bimmersion_period), "bimmersion_rows"
    )
    bimmersion_zero = sorted(
        str(r["code"]) for r in bimmersion_period if not int_field(r, "wheel_count")
    )
    bimmersion_missing = sorted(
        str(r["code"]) for r in bimmersion_period if not r.get("removed_on")
    )
    bimmersion_with_n = sum(1 for r in bimmersion_period if r.get("removed_on"))
    bimmersion_with_bp = ratio_bp_or_none(bimmersion_with_n, len(bimmersion_period))
    bimmersion_per_bp = ratio_bp_or_none(
        bimmersion_planned_hours_total, bimmersion_wheel_count_total
    )
    bimmersion_lag_dist = distribution(bimmersion_lags)
    bimmersion_span = (
        (bimmersion_days[-1] - bimmersion_days[0]).days if len(bimmersion_days) > 1 else None
    )
    return {
        "bimmersion_period_count": len(bimmersion_period),
        "bimmersion_all_count": len(bimmersion_all),
        "bimmersion_by_status": count_by(bimmersion_period, "status"),
        "bimmersion_live_count": len(bimmersion_live),
        "bimmersion_closed_count": len(bimmersion_closed),
        "bimmersion_live_bp": ratio_bp_or_none(len(bimmersion_live), len(bimmersion_period)),
        "bimmersion_wheel_count_total": bimmersion_wheel_count_total,
        "bimmersion_planned_hours_total": bimmersion_planned_hours_total,
        "bimmersion_wheel_count_distribution": bimmersion_p_dist,
        "bimmersion_planned_hours_distribution": bimmersion_sec_dist,
        "bimmersion_lag_distribution": bimmersion_lag_dist,
        "bimmersion_weekend_count": bimmersion_weekend,
        "bimmersion_distinct_brine": len(bimmersion_groups),
        "bimmersion_top_brine": bimmersion_top,
        "bimmersion_largest": str(bimmersion_ranked[0]["code"]) if bimmersion_ranked else None,
        "bimmersion_smallest": str(bimmersion_ranked[-1]["code"]) if bimmersion_ranked else None,
        "bimmersion_zero_wheel_count": bimmersion_zero,
        "bimmersion_missing_removed_on": bimmersion_missing,
        "bimmersion_with_removed_on_bp": bimmersion_with_bp,
        "bimmersion_earliest": bimmersion_days[0].isoformat() if bimmersion_days else None,
        "bimmersion_latest": bimmersion_days[-1].isoformat() if bimmersion_days else None,
        "bimmersion_span_days": bimmersion_span,
        "bimmersion_planned_hours_per_wheel_count_bp": bimmersion_per_bp,
        "bimmersion_live_codes": sorted(str(r["code"]) for r in bimmersion_live),
        "bimmersion_closed_codes": sorted(str(r["code"]) for r in bimmersion_closed),
        "bimmersion_status_matrix": bimmersion_matrix, "by_brine": bimmersion_cells,
    }  # fmt: skip


def btest_cells(btest_all: list[Record], btest_start: date, btest_end: date) -> dict[str, object]:
    btest_period = [r for r in btest_all if _in(btest_day(r, "tested_on"), btest_start, btest_end)]
    btest_live = [r for r in btest_period if r["status"] in ("recorded",)]
    btest_closed = [r for r in btest_period if r["status"] in ("void",)]
    btest_groups = grouped_by(btest_period, "brine")
    btest_cells: dict[str, dict[str, object]] = {}
    for btest_name in sorted(btest_groups):
        btest_own = btest_groups[btest_name]
        btest_share = ratio_bp_or_none(len(btest_own), len(btest_period))
        btest_mean = (
            total_of(btest_own, "concentration_bp") // len(btest_own) if btest_own else None
        )
        btest_live_n = sum(1 for r in btest_own if r["status"] in ("recorded",))
        btest_cells[btest_name] = {
            "btest_count": len(btest_own), "btest_share_bp": btest_share,
            "btest_concentration_bp_total": total_of(btest_own, "concentration_bp"),
            "btest_salt_added_grams_total": total_of(btest_own, "salt_added_grams"),
            "btest_by_status": count_by(btest_own, "status"),
            "btest_codes": sorted(str(r["code"]) for r in btest_own),
            "btest_concentration_bp_mean": btest_mean, "btest_live": btest_live_n,
        }  # fmt: skip
    btest_concentration_bp_total = total_of(btest_period, "concentration_bp")
    btest_salt_added_grams_total = total_of(btest_period, "salt_added_grams")
    btest_ranked = sorted(
        btest_period, key=lambda r: (-int_field(r, "concentration_bp"), str(r["code"]))
    )
    btest_days = sorted(d for r in btest_period if (d := btest_day(r, "tested_on")))
    btest_weekend = sum(1 for d in btest_days if d.weekday() >= 5)
    btest_lags = [
        int_field(r, "salt_added_grams") - int_field(r, "concentration_bp") for r in btest_period
    ]
    btest_matrix = {
        f"{g}|{st}": n
        for g in sorted(btest_groups)
        for st, n in sorted(count_by(btest_groups[g], "status").items())
    }
    btest_p_dist = distribution(int_field(r, "concentration_bp") for r in btest_period)
    btest_sec_dist = distribution(int_field(r, "salt_added_grams") for r in btest_period)
    btest_top = top_of(
        {k: len(v) for k, v in btest_groups.items()}, len(btest_period), "btest_rows"
    )
    btest_zero = sorted(
        str(r["code"]) for r in btest_period if not int_field(r, "concentration_bp")
    )
    btest_missing = sorted(str(r["code"]) for r in btest_period if not r.get("ph_centi"))
    btest_with_n = sum(1 for r in btest_period if r.get("ph_centi"))
    btest_with_bp = ratio_bp_or_none(btest_with_n, len(btest_period))
    btest_per_bp = ratio_bp_or_none(btest_salt_added_grams_total, btest_concentration_bp_total)
    btest_lag_dist = distribution(btest_lags)
    btest_span = (btest_days[-1] - btest_days[0]).days if len(btest_days) > 1 else None
    return {
        "btest_period_count": len(btest_period), "btest_all_count": len(btest_all),
        "btest_by_status": count_by(btest_period, "status"), "btest_live_count": len(btest_live),
        "btest_closed_count": len(btest_closed),
        "btest_live_bp": ratio_bp_or_none(len(btest_live), len(btest_period)),
        "btest_concentration_bp_total": btest_concentration_bp_total,
        "btest_salt_added_grams_total": btest_salt_added_grams_total,
        "btest_concentration_bp_distribution": btest_p_dist,
        "btest_salt_added_grams_distribution": btest_sec_dist,
        "btest_lag_distribution": btest_lag_dist, "btest_weekend_count": btest_weekend,
        "btest_distinct_brine": len(btest_groups), "btest_top_brine": btest_top,
        "btest_largest": str(btest_ranked[0]["code"]) if btest_ranked else None,
        "btest_smallest": str(btest_ranked[-1]["code"]) if btest_ranked else None,
        "btest_zero_concentration_bp": btest_zero, "btest_missing_ph_centi": btest_missing,
        "btest_with_ph_centi_bp": btest_with_bp,
        "btest_earliest": btest_days[0].isoformat() if btest_days else None,
        "btest_latest": btest_days[-1].isoformat() if btest_days else None,
        "btest_span_days": btest_span,
        "btest_salt_added_grams_per_concentration_bp_bp": btest_per_bp,
        "btest_live_codes": sorted(str(r["code"]) for r in btest_live),
        "btest_closed_codes": sorted(str(r["code"]) for r in btest_closed),
        "btest_status_matrix": btest_matrix, "by_brine": btest_cells,
    }  # fmt: skip
